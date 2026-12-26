"""Pydantic schemas for Groq LLM interior design recommendations."""

from typing import List, Optional

from pydantic import BaseModel, Field, model_validator

from app.schemas.analysis_schema import RoomAnalysisResult
from app.schemas.budget_schema import BudgetEvaluationResult, RoomDimensions


class RecommendationRequest(BaseModel):
    """Input for generating budget-based structured interior design recommendations."""

    image_id: Optional[str] = Field(
        default=None,
        description="Optional uploaded image ID associated with the room.",
    )
    room_analysis: Optional[RoomAnalysisResult] = Field(
        default=None,
        description="Structured room analysis from Groq Vision.",
    )
    room_type: str = Field(..., min_length=2, max_length=80)
    dimensions: Optional[RoomDimensions] = Field(
        default=None,
        description="Manually entered room dimensions (never auto-estimated from images).",
    )
    design_style: str = Field(..., min_length=2, max_length=80)
    location_city: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=80,
        description="Optional project city in India (used for grounded pricing records).",
    )
    preferred_colours: List[str] = Field(default_factory=list, max_length=15)
    furniture_preferences: List[str] = Field(default_factory=list, max_length=20)
    budget_inr: Optional[float] = Field(
        default=None,
        gt=0,
        le=50_000_000,
        description="Manual renovation budget in Indian Rupees (INR).",
    )
    budget: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Legacy text budget (e.g., '₹80,000' or '1.5 lakh'); prefer budget_inr.",
    )
    include_flooring_replacement: bool = Field(
        default=False,
        description="Whether user wants flooring replacement included in cost estimation.",
    )
    include_wardrobe_or_storage: bool = Field(
        default=True,
        description="Whether wardrobe/storage furniture should be included in cost estimation.",
    )
    use_remaining_budget: bool = Field(
        default=False,
        description="When true, reinvest remaining budget into customer-aligned upgrades without exceeding budget_inr.",
    )
    additional_instructions: Optional[str] = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_budget(self) -> "RecommendationRequest":
        if self.budget_inr is None and not (self.budget and self.budget.strip()):
            raise ValueError("Provide either 'budget_inr' (numeric INR) or 'budget' (text).")
        return self


class ColorSuggestion(BaseModel):
    """Recommended wall or accent color."""

    role: str
    color_name: str
    hex_code: Optional[str] = None
    finish: Optional[str] = None
    rationale: str = ""


class DesignRecommendationItem(BaseModel):
    """Individual recommendation entry."""

    item: str
    suggestion: str
    placement_or_details: Optional[str] = None
    estimated_budget_note: Optional[str] = None


class DesignRecommendationsResult(BaseModel):
    """Validated structured recommendations covering all required design categories."""

    design_concept_summary: str
    wall_colours: List[ColorSuggestion] = Field(default_factory=list)
    furniture: List[DesignRecommendationItem] = Field(default_factory=list)
    furniture_placement: List[str] = Field(default_factory=list)
    lighting: List[DesignRecommendationItem] = Field(default_factory=list)
    curtains: List[DesignRecommendationItem] = Field(default_factory=list)
    flooring: List[DesignRecommendationItem] = Field(default_factory=list)
    decorations: List[DesignRecommendationItem] = Field(default_factory=list)
    space_utilization: List[str] = Field(default_factory=list)
    budget_breakdown_notes: str = ""


class RecommendationResponse(BaseModel):
    """API response wrapping Groq LLM recommendations and INR budget evaluation."""

    model: str
    room_type: str
    design_style: str
    room_area_sqft: Optional[float] = None
    budget_inr: Optional[float] = None
    budget_evaluation: Optional[BudgetEvaluationResult] = None
    recommendations: DesignRecommendationsResult
