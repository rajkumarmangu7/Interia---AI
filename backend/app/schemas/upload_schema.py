"""Pydantic schemas for room image uploads."""

from datetime import datetime

from pydantic import BaseModel


class UploadedImageResponse(BaseModel):
    """Metadata returned after uploading a room image."""

    image_id: str
    original_filename: str
    stored_filename: str
    relative_path: str
    image_url: str
    mime_type: str
    size_bytes: int
    width: int
    height: int
    created_at: datetime
