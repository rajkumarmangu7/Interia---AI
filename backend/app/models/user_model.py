"""MongoDB document builder for users."""

from datetime import datetime, timezone
from typing import Any, Dict


def build_user_document(full_name: str, email: str, password_hash: str) -> Dict[str, Any]:
    """Create a MongoDB user document. Never stores plaintext passwords."""
    now = datetime.now(timezone.utc)
    return {
        "full_name": full_name.strip(),
        "email": email.strip().lower(),
        "password_hash": password_hash,
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }


def serialize_user(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Convert a MongoDB user document to a public API dictionary."""
    return {
        "id": str(doc["_id"]),
        "full_name": doc["full_name"],
        "email": doc["email"],
        "is_active": doc.get("is_active", True),
        "created_at": doc["created_at"],
        "updated_at": doc.get("updated_at", doc["created_at"]),
    }
