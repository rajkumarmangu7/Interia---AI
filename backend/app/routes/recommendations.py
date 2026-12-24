"""Groq LLM interior design recommendation REST routes."""

from fastapi import APIRouter, Depends, status
from pymongo.database import Database

from app.database.mongodb import get_database
from app.schemas.auth_schema import UserResponse
from app.schemas.recommendation_schema import RecommendationRequest, RecommendationResponse
from app.services.auth_service import get_current_user
from app.services.design_service import get_owned_uploaded_image
from app.services.groq_llm_service import groq_llm_service

router = APIRouter(prefix="/design", tags=["Design Recommendations"])


@router.post(
    "/recommendations",
    response_model=RecommendationResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate structured interior design recommendations via Groq LLM",
)
def generate_design_recommendations(
    payload: RecommendationRequest,
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> RecommendationResponse:
    """Generate structured recommendations covering colors, furniture, lighting, layout, and budget."""
    if payload.image_id:
        get_owned_uploaded_image(db, payload.image_id, current_user.id)

    recommendations, model_name = groq_llm_service.generate_recommendations(payload)
    return RecommendationResponse(
        model=model_name,
        room_type=payload.room_type,
        design_style=payload.design_style,
        recommendations=recommendations,
    )
