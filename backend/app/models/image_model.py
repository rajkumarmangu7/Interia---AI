"""MongoDB document builder for uploaded room images."""

from datetime import datetime, timezone
from typing import Any, Dict


def build_uploaded_image_document(
    user_id: str,
    original_filename: str,
    stored_filename: str,
    relative_path: str,
    mime_type: str,
    size_bytes: int,
    width: int,
    height: int,
) -> Dict[str, Any]:
    """Create a MongoDB document representing an uploaded room image."""
    now = datetime.now(timezone.utc)
    return {
        "user_id": user_id,
        "original_filename": original_filename,
        "stored_filename": stored_filename,
        "relative_path": relative_path,
        "mime_type": mime_type,
        "size_bytes": size_bytes,
        "width": width,
        "height": height,
        "created_at": now,
    }
