"""Authentication REST routes."""

from typing import Any, Dict

from fastapi import APIRouter, Depends, status
from pymongo.database import Database

from app.database.mongodb import get_database
from app.schemas.auth_schema import (
    AuthTokenResponse,
    LogoutResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.auth_service import (
    get_current_token_payload,
    get_current_user,
    login_user,
    register_user,
    revoke_token,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
def register(
    payload: UserRegisterRequest,
    db: Database = Depends(get_database),
) -> AuthTokenResponse:
    """Create a new user with bcrypt-hashed password and return a JWT access token."""
    return register_user(db, payload)


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate user and issue JWT",
)
def login(
    payload: UserLoginRequest,
    db: Database = Depends(get_database),
) -> AuthTokenResponse:
    """Verify email/password credentials and return a signed JWT access token."""
    return login_user(db, payload)


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current authenticated user",
)
def read_me(
    current_user: UserResponse = Depends(get_current_user),
) -> UserResponse:
    """Return profile information for the currently authenticated user."""
    return current_user


@router.post(
    "/logout",
    response_model=LogoutResponse,
    status_code=status.HTTP_200_OK,
    summary="Logout and revoke current JWT token",
)
def logout(
    token_payload: Dict[str, Any] = Depends(get_current_token_payload),
    db: Database = Depends(get_database),
) -> LogoutResponse:
    """Revoke the caller's current JWT token until its natural expiration."""
    return revoke_token(db, token_payload)
