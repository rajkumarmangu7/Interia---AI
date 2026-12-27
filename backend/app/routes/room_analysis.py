"""Groq Vision room analysis REST routes."""

from fastapi import APIRouter, Depends, status
from pymongo.database import Database

from app.database.mongodb import get_database, get_uploads_collection
from app.schemas.analysis_schema import (
    RoomAnalysisRequest,
    RoomAnalysisResponse,
    evaluate_architectural_completeness,
)
from app.schemas.auth_schema import UserResponse
from app.services.auth_service import get_current_user
from app.services.design_service import get_owned_uploaded_image
from app.services.groq_vision_service import groq_vision_service
from app.utils.file_handler import build_media_url, resolve_stored_file

router = APIRouter(prefix="/analysis", tags=["Room Analysis"])


@router.post(
    "/room",
    response_model=RoomAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Analyze an uploaded room image with Groq Vision",
)
def analyze_room(
    payload: RoomAnalysisRequest,
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> RoomAnalysisResponse:
    """Run structured interior vision analysis on a user-owned uploaded room image."""
    image_doc = get_owned_uploaded_image(db, payload.image_id, current_user.id)
    image_path = resolve_stored_file(image_doc["relative_path"])

    analysis, model_name = groq_vision_service.analyze_room_image(
        image_path=image_path,
        mime_type=image_doc.get("mime_type", "image/jpeg"),
        additional_context=payload.additional_context,
    )
    # Persist detected room identity & structural analysis on the uploaded_images doc
    # so recommendations and image generation always know the actual room without re-calling Vision.
    try:
        get_uploads_collection(db).update_one(
            {"_id": image_doc["_id"], "user_id": current_user.id},
            {
                "$set": {
                    "detected_room_type": analysis.room_type_canonical,
                    "room_type_confidence": analysis.room_type_confidence,
                    "needs_room_confirmation": analysis.needs_room_confirmation,
                    "room_analysis": analysis.model_dump(exclude_none=True),
                }
            },
        )
    except Exception:
        pass
    return RoomAnalysisResponse(
        image_id=payload.image_id,
        image_url=build_media_url(image_doc["relative_path"]),
        model=model_name,
        analysis=analysis,
        architecture_check=evaluate_architectural_completeness(analysis),
    )
