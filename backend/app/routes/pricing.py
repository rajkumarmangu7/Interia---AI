"""JWT-protected REST routes for Gemini Google Search-grounded renovation price research."""

from fastapi import APIRouter, Depends, Query, status
from pymongo.database import Database

from app.database.mongodb import get_database
from app.schemas.auth_schema import UserResponse
from app.schemas.pricing_schema import (
    PriceResearchRequest,
    PriceResearchResponse,
    PriceResearchStatusResponse,
    StoredCityPricingResponse,
)
from app.services.auth_service import get_current_user
from app.services.gemini_pricing_service import gemini_pricing_service

router = APIRouter(prefix="/pricing", tags=["Pricing Research"])


@router.get(
    "/status",
    response_model=PriceResearchStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Check Gemini price research configuration status",
)
def check_pricing_research_status(
    current_user: UserResponse = Depends(get_current_user),
) -> PriceResearchStatusResponse:
    """Report whether GEMINI_API_KEY is configured without exposing any secret value."""
    _ = current_user
    return gemini_pricing_service.get_status()


@router.post(
    "/research",
    response_model=PriceResearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Research current Indian renovation prices for a city via Gemini + Google Search grounding",
)
def research_city_prices(
    payload: PriceResearchRequest,
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> PriceResearchResponse:
    """Run grounded Gemini price research and store records in MongoDB Atlas."""
    return gemini_pricing_service.research_prices(
        request=payload,
        user_id=current_user.id,
        db=db,
    )


@router.get(
    "/records",
    response_model=StoredCityPricingResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve persisted pricing research records for a city from MongoDB Atlas",
)
def get_stored_city_prices(
    city: str = Query(..., min_length=2, max_length=80),
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> StoredCityPricingResponse:
    """Return previously researched records for the specified city without calling Gemini."""
    _ = current_user
    records = gemini_pricing_service.get_city_records(db=db, city=city)
    return StoredCityPricingResponse(
        city=city.strip(),
        total_records=len(records),
        records=records,
    )
