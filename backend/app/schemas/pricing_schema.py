"""Pydantic schemas for Gemini Google Search-grounded Indian renovation price research."""

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.budget_schema import PriceVerificationStatus

ResearchCategory = Literal[
    "furniture",
    "wardrobes_and_storage",
    "paint_and_wall_treatments",
    "flooring",
    "lighting",
    "curtains_and_furnishings",
    "decor",
    "labour_and_installation",
    "transport_and_other_expenses",
]

ALL_RESEARCH_CATEGORIES: List[ResearchCategory] = [
    "furniture",
    "wardrobes_and_storage",
    "paint_and_wall_treatments",
    "flooring",
    "lighting",
    "curtains_and_furnishings",
    "decor",
    "labour_and_installation",
    "transport_and_other_expenses",
]

# Maps research categories to the cost_estimation_service category keys
RESEARCH_TO_ESTIMATOR_CATEGORY = {
    "furniture": "furniture",
    "wardrobes_and_storage": "furniture",
    "paint_and_wall_treatments": "painting_and_wall_treatments",
    "flooring": "flooring",
    "lighting": "lighting",
    "curtains_and_furnishings": "materials",
    "decor": "materials",
    "labour_and_installation": "labour",
    "transport_and_other_expenses": "other_expenses",
}


class PriceResearchRequest(BaseModel):
    """Request to run Google Search-grounded INR price research for a city."""

    city: str = Field(..., min_length=2, max_length=80, description="Project renovation city in India (e.g., Bengaluru).")
    room_type: str = Field(default="bedroom", min_length=2, max_length=80)
    categories: List[ResearchCategory] = Field(
        default_factory=lambda: list(ALL_RESEARCH_CATEGORIES),
        min_length=1,
        max_length=9,
    )
    budget_tier: Optional[Literal["ultra_budget", "economy", "mid_range", "premium"]] = None


class ResearchedPriceRecord(BaseModel):
    """Single price-research record persisted in MongoDB Atlas."""

    id: Optional[str] = None
    category: ResearchCategory
    item_subtype: Optional[str] = None
    item_name: str
    specification: str = ""
    price_inr: Optional[float] = Field(default=None, gt=0)
    unit: str = "piece"
    source_name: Optional[str] = None
    source_url: Optional[str] = None
    grounded_url_confirmed: bool = False
    location: str
    date_researched: str
    verification_status: PriceVerificationStatus = "indicative_estimate"
    research_model: Optional[str] = None
    notes: Optional[str] = None
    created_at: Optional[datetime] = None


class PriceResearchStatusResponse(BaseModel):
    """Configuration readiness for Gemini price research (never exposes API keys)."""

    provider: str = "gemini"
    configured: bool
    model: str
    grounding_enabled: bool = True
    message: str


class PriceResearchResponse(BaseModel):
    """Response summarizing grounded price research results saved to Atlas."""

    city: str
    model: str
    date_researched: str
    total_records: int
    grounded_records: int
    ungrounded_or_incomplete: int
    search_queries: List[str] = Field(default_factory=list)
    grounding_sources: List[str] = Field(default_factory=list)
    records: List[ResearchedPriceRecord] = Field(default_factory=list)
    disclaimer: str = (
        "Web-researched prices are NOT automatically verified supplier quotations. "
        "Items with confirmed Google Search grounding URLs are labeled 'Published price (unverified)' "
        "and should be confirmed directly with the supplier before purchasing. "
        "Missing or ungrounded results retain indicative planning estimates."
    )


class StoredCityPricingResponse(BaseModel):
    """Persisted pricing research records for a project city."""

    city: str
    total_records: int
    records: List[ResearchedPriceRecord] = Field(default_factory=list)
