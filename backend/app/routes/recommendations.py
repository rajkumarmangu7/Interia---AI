"""Groq LLM interior design recommendation and deterministic INR budget estimation routes."""

from fastapi import APIRouter, Depends, status
from pymongo.database import Database

from app.database.mongodb import get_database
from app.schemas.auth_schema import UserResponse
from app.schemas.budget_schema import BudgetEstimateRequest, BudgetEvaluationResult
from app.schemas.recommendation_schema import RecommendationRequest, RecommendationResponse
from app.services.auth_service import get_current_user
from app.services.cost_estimation_service import estimate_renovation_budget
from app.services.design_service import get_owned_uploaded_image
from app.services.gemini_pricing_service import gemini_pricing_service
from app.services.groq_llm_service import groq_llm_service

router = APIRouter(prefix="/design", tags=["Design Recommendations"])


@router.post(
    "/estimate-budget",
    response_model=BudgetEvaluationResult,
    status_code=status.HTTP_200_OK,
    summary="Calculate approximate INR renovation cost breakdown and validate budget compliance",
)
def estimate_design_budget(
    payload: BudgetEstimateRequest,
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> BudgetEvaluationResult:
    """Deterministically estimate room renovation cost in INR from manual dimensions, city & budget."""
    researched = None
    live_status = "not_requested"
    live_msg = None
    can_retry = False

    if payload.use_researched_prices and payload.location_city:
        researched, live_status, live_msg, can_retry = (
            gemini_pricing_service.resolve_city_prices_automatically(
                db=db,
                city=payload.location_city,
                room_type=payload.room_type,
                user_id=current_user.id,
                auto_research=payload.auto_research_prices,
                force_retry=payload.force_retry_research,
            )
        )
    elif not payload.location_city:
        live_msg = "Enter a project city to enable automatic published-price lookup."

    return estimate_renovation_budget(
        room_type=payload.room_type,
        dimensions=payload.dimensions,
        budget_inr=payload.budget_inr,
        include_flooring_replacement=payload.include_flooring_replacement,
        include_wardrobe_or_storage=payload.include_wardrobe_or_storage,
        furniture_preferences=payload.furniture_preferences,
        additional_instructions=payload.additional_instructions,
        use_remaining_budget=payload.use_remaining_budget,
        location_city=payload.location_city,
        researched_prices=researched,
        live_verification_status=live_status,
        live_verification_message=live_msg,
        can_retry_verification=can_retry,
    )


@router.post(
    "/recommendations",
    response_model=RecommendationResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate structured budget-based interior design recommendations via Groq LLM",
)
def generate_design_recommendations(
    payload: RecommendationRequest,
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> RecommendationResponse:
    """Generate structured recommendations conditioned on manual room dimensions & INR budget."""
    if payload.image_id:
        get_owned_uploaded_image(db, payload.image_id, current_user.id)

    recommendations, model_name, budget_evaluation, resolved_budget_inr = (
        groq_llm_service.generate_recommendations(
            payload,
            db=db,
            user_id=current_user.id,
        )
    )
    return RecommendationResponse(
        model=model_name,
        room_type=payload.room_type,
        design_style=payload.design_style,
        room_area_sqft=payload.dimensions.floor_area_sqft if payload.dimensions else None,
        budget_inr=resolved_budget_inr,
        budget_evaluation=budget_evaluation,
        recommendations=recommendations,
    )
