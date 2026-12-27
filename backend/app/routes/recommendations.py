"""Groq LLM interior design recommendation and deterministic INR budget estimation routes."""

from fastapi import APIRouter, Depends, status
from pymongo.database import Database

from app.database.mongodb import get_database
from app.schemas.analysis_schema import (
    ROOM_CONFIRMATION_CONFIDENCE_THRESHOLD,
    RoomAnalysisResult,
    classify_canonical_room_type,
)
from app.schemas.auth_schema import UserResponse
from app.schemas.budget_schema import BudgetEstimateRequest, BudgetEvaluationResult
from app.schemas.recommendation_schema import RecommendationRequest, RecommendationResponse
from app.services.auth_service import get_current_user
from app.services.cost_estimation_service import estimate_renovation_budget
from app.services.design_service import get_owned_uploaded_image
from app.services.gemini_pricing_service import gemini_pricing_service
from app.services.groq_llm_service import groq_llm_service
from app.services.product_catalog_service import get_verified_products_by_category
from app.utils.logger import get_logger

logger = get_logger(__name__)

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
        # Prefer structured MongoDB `products` catalog records (verified_only=True) when populated
        catalog_products = get_verified_products_by_category(db)
        if catalog_products:
            researched = catalog_products
            if not live_msg:
                total_prod = sum(len(v) for v in catalog_products.values())
                live_status = "cached_grounded"
                live_msg = (
                    f"Using {total_prod} verified product(s) from the MongoDB products catalog "
                    f"for {payload.location_city}. Unmatched items remain indicative estimates."
                )
    elif not payload.location_city:
        catalog_products = get_verified_products_by_category(db)
        if catalog_products:
            researched = catalog_products
            total_prod = sum(len(v) for v in catalog_products.values())
            live_status = "cached_grounded"
            live_msg = (
                f"Using {total_prod} verified India online catalog product(s) from MongoDB `products` "
                "(MRP incl. GST). Enter a project city for city-specific lookup."
            )
        else:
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
    effective_payload = payload
    if payload.image_id:
        image_doc = get_owned_uploaded_image(db, payload.image_id, current_user.id)
        effective_analysis = payload.room_analysis
        if effective_analysis is None and isinstance(image_doc.get("room_analysis"), dict):
            try:
                effective_analysis = RoomAnalysisResult.model_validate(image_doc["room_analysis"])
            except Exception:
                effective_analysis = None
        if effective_analysis is not None:
            canon = effective_analysis.room_type_canonical
            if canon in ("unknown", "other"):
                canon, _ = classify_canonical_room_type(effective_analysis.room_type_estimate)
            conf = float(effective_analysis.room_type_confidence or 0.0)
            updates = {}
            if payload.room_analysis is None:
                updates["room_analysis"] = effective_analysis
            if canon not in ("unknown", "other") and conf >= ROOM_CONFIRMATION_CONFIDENCE_THRESHOLD:
                if (payload.room_type or "").strip().lower() != canon:
                    logger.info(
                        "Overriding manual room_type='%s' with Vision-detected '%s' (conf=%.2f) for recommendations.",
                        payload.room_type,
                        canon,
                        conf,
                    )
                updates["room_type"] = canon
            if updates:
                effective_payload = payload.model_copy(update=updates)

    recommendations, model_name, budget_evaluation, resolved_budget_inr = (
        groq_llm_service.generate_recommendations(
            effective_payload,
            db=db,
            user_id=current_user.id,
        )
    )
    return RecommendationResponse(
        model=model_name,
        room_type=effective_payload.room_type,
        design_style=payload.design_style,
        room_area_sqft=payload.dimensions.floor_area_sqft if payload.dimensions else None,
        budget_inr=resolved_budget_inr,
        budget_evaluation=budget_evaluation,
        recommendations=recommendations,
    )
