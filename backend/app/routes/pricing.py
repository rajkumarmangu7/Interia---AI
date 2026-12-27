"""JWT-protected REST routes for Gemini Google Search-grounded renovation price research."""

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from pymongo.database import Database

from app.database.mongodb import get_database
from app.models.product_model import ProductRecord
from app.schemas.auth_schema import UserResponse
from app.schemas.pricing_schema import (
    PriceResearchRequest,
    PriceResearchResponse,
    PriceResearchStatusResponse,
    StoredCityPricingResponse,
)
from app.services.auth_service import get_current_user
from app.services.gemini_pricing_service import gemini_pricing_service
from app.services.product_catalog_service import (
    list_catalog_products,
    sync_products_from_pricing_research,
)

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


@router.get(
    "/products",
    response_model=List[ProductRecord],
    status_code=status.HTTP_200_OK,
    summary="List structured interior products from the MongoDB products catalog",
)
def get_catalog_products(
    category: Optional[str] = Query(default=None),
    item_subtype: Optional[str] = Query(default=None),
    budget_tier: Optional[str] = Query(default=None),
    max_price_inr: Optional[float] = Query(default=None, gt=0),
    verified_only: bool = Query(default=False),
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> List[ProductRecord]:
    """Return structured product records from the dedicated MongoDB `products` collection."""
    _ = current_user
    return list_catalog_products(
        db=db,
        category=category,
        item_subtype=item_subtype,
        budget_tier=budget_tier,
        max_price_inr=max_price_inr,
        verified_only=verified_only,
    )


@router.post(
    "/products/sync",
    status_code=status.HTTP_200_OK,
    summary="Idempotently sync verified pricing_research records into the products catalog",
)
def sync_catalog_products(
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> dict:
    """Sync verified listings from `pricing_research` into `products` (no data deleted)."""
    _ = current_user
    return sync_products_from_pricing_research(db)
