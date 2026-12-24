"""Authentication and user account business logic."""

from datetime import datetime, timezone
from typing import Any, Dict, Tuple

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database.mongodb import (
    get_database,
    get_revoked_tokens_collection,
    get_users_collection,
)
from app.models.user_model import build_user_document, serialize_user
from app.schemas.auth_schema import (
    AuthTokenResponse,
    LogoutResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.schemas.user_schema import UserUpdateRequest
from app.utils.exceptions import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    UnauthorizedError,
)
from app.utils.logger import get_logger
from app.utils.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

logger = get_logger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)


def _to_object_id(value: str, label: str = "ID") -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError) as exc:
        raise BadRequestError(f"Invalid {label} format.", error_code="INVALID_ID") from exc


def register_user(db: Database, payload: UserRegisterRequest) -> AuthTokenResponse:
    """Register a new user account with bcrypt password hashing and return a JWT."""
    users = get_users_collection(db)
    normalized_email = payload.email.strip().lower()

    if users.find_one({"email": normalized_email}):
        raise ConflictError(
            "An account with this email address already exists.",
            error_code="EMAIL_ALREADY_REGISTERED",
        )

    password_hash = hash_password(payload.password)
    user_doc = build_user_document(
        full_name=payload.full_name,
        email=normalized_email,
        password_hash=password_hash,
    )

    try:
        result = users.insert_one(user_doc)
    except DuplicateKeyError as exc:
        raise ConflictError(
            "An account with this email address already exists.",
            error_code="EMAIL_ALREADY_REGISTERED",
        ) from exc

    user_doc["_id"] = result.inserted_id
    user_data = UserResponse(**serialize_user(user_doc))
    token_info = create_access_token(subject=user_data.id, email=user_data.email)

    logger.info("Registered new user id=%s email=%s", user_data.id, user_data.email)
    return AuthTokenResponse(
        access_token=token_info["access_token"],
        token_type=token_info["token_type"],
        expires_in=token_info["expires_in"],
        expires_at=token_info["expires_at"],
        user=user_data,
    )


def login_user(db: Database, payload: UserLoginRequest) -> AuthTokenResponse:
    """Authenticate a user by email/password and issue a JWT access token."""
    users = get_users_collection(db)
    normalized_email = payload.email.strip().lower()
    user_doc = users.find_one({"email": normalized_email})

    if not user_doc or not verify_password(payload.password, user_doc.get("password_hash", "")):
        raise UnauthorizedError("Invalid email or password.", error_code="INVALID_CREDENTIALS")

    if not user_doc.get("is_active", True):
        raise UnauthorizedError("This account is inactive.", error_code="ACCOUNT_INACTIVE")

    user_data = UserResponse(**serialize_user(user_doc))
    token_info = create_access_token(subject=user_data.id, email=user_data.email)

    logger.info("User logged in id=%s", user_data.id)
    return AuthTokenResponse(
        access_token=token_info["access_token"],
        token_type=token_info["token_type"],
        expires_in=token_info["expires_in"],
        expires_at=token_info["expires_at"],
        user=user_data,
    )


def revoke_token(db: Database, token_payload: Dict[str, Any]) -> LogoutResponse:
    """Persist a JWT jti in revoked_tokens until expiry for logout compatibility."""
    revoked = get_revoked_tokens_collection(db)
    jti = token_payload.get("jti")
    exp_ts = token_payload.get("exp")
    if not jti or not exp_ts:
        raise UnauthorizedError("Malformed token payload.", error_code="INVALID_TOKEN")

    expires_at = datetime.fromtimestamp(exp_ts, tz=timezone.utc)
    now = datetime.now(timezone.utc)
    revoked.update_one(
        {"jti": jti},
        {
            "$setOnInsert": {
                "jti": jti,
                "user_id": token_payload.get("sub"),
                "revoked_at": now,
                "expires_at": expires_at,
            }
        },
        upsert=True,
    )
    logger.info("Revoked token jti=%s for user_id=%s", jti, token_payload.get("sub"))
    return LogoutResponse(message="Logged out successfully. Token has been revoked.", revoked_at=now)


def update_user_profile(db: Database, user_id: str, payload: UserUpdateRequest) -> UserResponse:
    """Update allowed profile fields for the authenticated user."""
    users = get_users_collection(db)
    oid = _to_object_id(user_id, label="user ID")

    update_fields: Dict[str, Any] = {}
    if payload.full_name is not None:
        update_fields["full_name"] = payload.full_name

    if not update_fields:
        doc = users.find_one({"_id": oid})
        if not doc:
            raise NotFoundError("User not found.", error_code="USER_NOT_FOUND")
        return UserResponse(**serialize_user(doc))

    update_fields["updated_at"] = datetime.now(timezone.utc)
    updated = users.find_one_and_update(
        {"_id": oid},
        {"$set": update_fields},
        return_document=ReturnDocument.AFTER,
    )
    if not updated:
        raise NotFoundError("User not found.", error_code="USER_NOT_FOUND")
    return UserResponse(**serialize_user(updated))


def _authenticate_credentials(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Database = Depends(get_database),
) -> Tuple[UserResponse, Dict[str, Any]]:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError(
            "Missing or invalid Authorization header. Expected 'Bearer <token>'.",
            error_code="MISSING_TOKEN",
        )

    payload = decode_access_token(credentials.credentials)
    jti = payload.get("jti")
    if get_revoked_tokens_collection(db).find_one({"jti": jti}):
        raise UnauthorizedError(
            "Authentication token has been revoked. Please log in again.",
            error_code="TOKEN_REVOKED",
        )

    user_oid = _to_object_id(payload["sub"], label="user ID")
    user_doc = get_users_collection(db).find_one({"_id": user_oid})
    if not user_doc:
        raise UnauthorizedError("User associated with token no longer exists.", error_code="USER_NOT_FOUND")
    if not user_doc.get("is_active", True):
        raise UnauthorizedError("This account is inactive.", error_code="ACCOUNT_INACTIVE")

    return UserResponse(**serialize_user(user_doc)), payload


def get_current_user(
    auth: Tuple[UserResponse, Dict[str, Any]] = Depends(_authenticate_credentials),
) -> UserResponse:
    """FastAPI dependency returning the authenticated UserResponse."""
    return auth[0]


def get_current_token_payload(
    auth: Tuple[UserResponse, Dict[str, Any]] = Depends(_authenticate_credentials),
) -> Dict[str, Any]:
    """FastAPI dependency returning the verified JWT payload."""
    return auth[1]
