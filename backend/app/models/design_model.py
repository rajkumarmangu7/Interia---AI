"""MongoDB document builder for interior design projects."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def build_design_document(
    user_id: str,
    project_name: str,
    room_details: Dict[str, Any],
    design_preferences: Dict[str, Any],
    uploaded_image_id: Optional[str] = None,
    uploaded_image_path: Optional[str] = None,
    room_analysis: Optional[Dict[str, Any]] = None,
    recommendations: Optional[Dict[str, Any]] = None,
    similar_references: Optional[List[Dict[str, Any]]] = None,
    generated_image_path: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a MongoDB document representing a saved design project."""
    now = datetime.now(timezone.utc)
    return {
        "user_id": user_id,
        "project_name": project_name.strip(),
        "room_details": room_details,
        "design_preferences": design_preferences,
        "uploaded_image_id": uploaded_image_id,
        "uploaded_image_path": uploaded_image_path,
        "room_analysis": room_analysis,
        "recommendations": recommendations,
        "similar_references": similar_references or [],
        "generated_image_path": generated_image_path,
        "notes": notes,
        "created_at": now,
        "updated_at": now,
    }
