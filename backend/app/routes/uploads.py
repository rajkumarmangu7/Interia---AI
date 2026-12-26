"""Room image upload REST routes."""

from typing import List

from fastapi import APIRouter, Depends, File, Response, UploadFile, status
from pymongo import DESCENDING
from pymongo.database import Database

from app.database.mongodb import get_database, get_uploads_collection
from app.models.image_model import build_uploaded_image_document
from app.schemas.auth_schema import UserResponse
from app.schemas.upload_schema import UploadedImageResponse
from app.services.auth_service import get_current_user
from app.services.design_service import get_owned_uploaded_image
from app.utils.file_handler import (
    build_media_url,
    delete_stored_upload_file,
    save_uploaded_room_image,
    validate_and_read_image,
)

router = APIRouter(prefix="/uploads", tags=["Uploads"])


def _serialize_upload(doc: dict) -> UploadedImageResponse:
    return UploadedImageResponse(
        image_id=str(doc["_id"]),
        original_filename=doc["original_filename"],
        stored_filename=doc["stored_filename"],
        relative_path=doc["relative_path"],
        image_url=build_media_url(doc["relative_path"]),
        mime_type=doc["mime_type"],
        size_bytes=doc["size_bytes"],
        width=doc["width"],
        height=doc["height"],
        created_at=doc["created_at"],
    )


@router.post(
    "/room-image",
    response_model=UploadedImageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a room photograph",
)
async def upload_room_image(
    file: UploadFile = File(..., description="Room image file (JPG, JPEG, PNG, or WEBP)"),
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> UploadedImageResponse:
    """Validate, persist, and register metadata for a user-uploaded room image."""
    content = await file.read()
    ext, verified_mime, width, height = validate_and_read_image(file, content)
    stored_filename, relative_path, _ = save_uploaded_room_image(content, ext)

    doc = build_uploaded_image_document(
        user_id=current_user.id,
        original_filename=file.filename or stored_filename,
        stored_filename=stored_filename,
        relative_path=relative_path,
        mime_type=verified_mime,
        size_bytes=len(content),
        width=width,
        height=height,
    )
    result = get_uploads_collection(db).insert_one(doc)
    doc["_id"] = result.inserted_id
    return _serialize_upload(doc)


@router.get(
    "",
    response_model=List[UploadedImageResponse],
    status_code=status.HTTP_200_OK,
    summary="List uploaded room images for current user",
)
def list_my_uploads(
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> List[UploadedImageResponse]:
    """Return metadata for all room images uploaded by the authenticated user."""
    cursor = (
        get_uploads_collection(db)
        .find({"user_id": current_user.id})
        .sort("created_at", DESCENDING)
    )
    return [_serialize_upload(doc) for doc in cursor]


@router.get(
    "/{image_id}",
    response_model=UploadedImageResponse,
    status_code=status.HTTP_200_OK,
    summary="Get uploaded room image metadata",
)
def get_upload_metadata(
    image_id: str,
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> UploadedImageResponse:
    """Return metadata for a specific uploaded image owned by the current user."""
    doc = get_owned_uploaded_image(db, image_id, current_user.id)
    return _serialize_upload(doc)


@router.delete(
    "/{image_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an uploaded room image",
)
def delete_upload(
    image_id: str,
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> Response:
    """Delete an uploaded room image record and its stored file if owned by the current user."""
    doc = get_owned_uploaded_image(db, image_id, current_user.id)
    delete_stored_upload_file(doc.get("relative_path", ""))
    get_uploads_collection(db).delete_one({"_id": doc["_id"], "user_id": current_user.id})
    return Response(status_code=status.HTTP_204_NO_CONTENT)
