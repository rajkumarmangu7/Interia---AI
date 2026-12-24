"""Design project CRUD and uploaded image ownership helpers."""

from datetime import datetime, timezone
from typing import Any, Dict, List

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import DESCENDING, ReturnDocument
from pymongo.database import Database

from app.database.mongodb import get_designs_collection, get_uploads_collection
from app.models.design_model import build_design_document
from app.schemas.design_schema import (
    DesignCreateRequest,
    DesignListResponse,
    DesignResponse,
    DesignUpdateRequest,
)
from app.utils.exceptions import BadRequestError, ForbiddenError, NotFoundError
from app.utils.file_handler import build_media_url


def _parse_object_id(value: str, label: str = "ID") -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError) as exc:
        raise BadRequestError(f"Invalid {label} format.", error_code="INVALID_ID") from exc


def get_owned_uploaded_image(db: Database, image_id: str, user_id: str) -> Dict[str, Any]:
    """Fetch an uploaded image document and enforce ownership by the authenticated user."""
    oid = _parse_object_id(image_id, label="image ID")
    doc = get_uploads_collection(db).find_one({"_id": oid})
    if not doc:
        raise NotFoundError("Uploaded image not found.", error_code="IMAGE_NOT_FOUND")
    if doc.get("user_id") != user_id:
        raise ForbiddenError("You do not have access to this image.", error_code="FORBIDDEN_IMAGE")
    return doc


def serialize_design(doc: Dict[str, Any]) -> DesignResponse:
    """Serialize a MongoDB design document with accessible media URLs."""
    uploaded_path = doc.get("uploaded_image_path")
    generated_path = doc.get("generated_image_path")
    return DesignResponse(
        id=str(doc["_id"]),
        user_id=doc["user_id"],
        project_name=doc["project_name"],
        room_details=doc.get("room_details", {}),
        design_preferences=doc.get("design_preferences", {}),
        uploaded_image_id=doc.get("uploaded_image_id"),
        uploaded_image_path=uploaded_path,
        uploaded_image_url=build_media_url(uploaded_path) if uploaded_path else None,
        room_analysis=doc.get("room_analysis"),
        recommendations=doc.get("recommendations"),
        similar_references=doc.get("similar_references", []),
        generated_image_path=generated_path,
        generated_image_url=build_media_url(generated_path) if generated_path else None,
        notes=doc.get("notes"),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


def create_design(db: Database, user_id: str, payload: DesignCreateRequest) -> DesignResponse:
    """Create and store a new interior design project owned by user_id."""
    uploaded_path = payload.uploaded_image_path
    if payload.uploaded_image_id:
        image_doc = get_owned_uploaded_image(db, payload.uploaded_image_id, user_id)
        uploaded_path = uploaded_path or image_doc.get("relative_path")

    doc = build_design_document(
        user_id=user_id,
        project_name=payload.project_name,
        room_details=payload.room_details,
        design_preferences=payload.design_preferences,
        uploaded_image_id=payload.uploaded_image_id,
        uploaded_image_path=uploaded_path,
        room_analysis=payload.room_analysis,
        recommendations=payload.recommendations,
        similar_references=payload.similar_references,
        generated_image_path=payload.generated_image_path,
        notes=payload.notes,
    )
    result = get_designs_collection(db).insert_one(doc)
    doc["_id"] = result.inserted_id
    return serialize_design(doc)


def list_user_designs(db: Database, user_id: str) -> DesignListResponse:
    """Return all design projects belonging strictly to the authenticated user."""
    cursor = get_designs_collection(db).find({"user_id": user_id}).sort("updated_at", DESCENDING)
    items: List[DesignResponse] = [serialize_design(doc) for doc in cursor]
    return DesignListResponse(total=len(items), items=items)


def get_user_design(db: Database, design_id: str, user_id: str) -> DesignResponse:
    """Fetch a single design project ensuring it belongs to user_id."""
    oid = _parse_object_id(design_id, label="design ID")
    doc = get_designs_collection(db).find_one({"_id": oid})
    if not doc:
        raise NotFoundError("Design project not found.", error_code="DESIGN_NOT_FOUND")
    if doc.get("user_id") != user_id:
        raise ForbiddenError("You do not have access to this design project.", error_code="FORBIDDEN_DESIGN")
    return serialize_design(doc)


def update_user_design(
    db: Database,
    design_id: str,
    user_id: str,
    payload: DesignUpdateRequest,
) -> DesignResponse:
    """Update allowed fields on a design project owned by user_id."""
    oid = _parse_object_id(design_id, label="design ID")
    designs = get_designs_collection(db)
    existing = designs.find_one({"_id": oid})
    if not existing:
        raise NotFoundError("Design project not found.", error_code="DESIGN_NOT_FOUND")
    if existing.get("user_id") != user_id:
        raise ForbiddenError("You do not have access to this design project.", error_code="FORBIDDEN_DESIGN")

    updates = payload.model_dump(exclude_unset=True)
    if "uploaded_image_id" in updates and updates["uploaded_image_id"]:
        image_doc = get_owned_uploaded_image(db, updates["uploaded_image_id"], user_id)
        if "uploaded_image_path" not in updates or not updates["uploaded_image_path"]:
            updates["uploaded_image_path"] = image_doc.get("relative_path")

    if "project_name" in updates and updates["project_name"] is not None:
        updates["project_name"] = updates["project_name"].strip()

    updates["updated_at"] = datetime.now(timezone.utc)
    updated = designs.find_one_and_update(
        {"_id": oid, "user_id": user_id},
        {"$set": updates},
        return_document=ReturnDocument.AFTER,
    )
    return serialize_design(updated)


def delete_user_design(db: Database, design_id: str, user_id: str) -> None:
    """Delete a design project owned by user_id."""
    oid = _parse_object_id(design_id, label="design ID")
    designs = get_designs_collection(db)
    existing = designs.find_one({"_id": oid})
    if not existing:
        raise NotFoundError("Design project not found.", error_code="DESIGN_NOT_FOUND")
    if existing.get("user_id") != user_id:
        raise ForbiddenError("You do not have access to this design project.", error_code="FORBIDDEN_DESIGN")
    designs.delete_one({"_id": oid, "user_id": user_id})
