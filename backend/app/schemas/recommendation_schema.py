"""Pydantic schemas for Groq LLM interior design recommendations."""

from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.analysis_schema import RoomAnalysisResult


class RoomDimensions(BaseModel):
    """Optional room dimensions."""

    length: Optional[float] = Field(default=None, gt=0, le=500)
    width: Optional[float] = Field(default=None, gt=0, le=500)
    height: Optional[float] = Field(default=None, gt=0, le=100)
    unit: str = Field(default="ft", pattern="^(ft|m)$")


class RecommendationRequest(BaseModel):
    """Input for generating structured interior design recommendations."""

    image_id: Optional[str] = Field(
        default=None,
        description="Optional uploaded image ID associated with the room.",
    )
    room_analysis: Optional[RoomAnalysisResult] = Field(
        default=None,
        description="Structured room analysis from Groq Vision.",
    )
    room_type: str = Field(..., min_length=2, max_length=80)
    dimensions: Optional[RoomDimensions] = None
    design_style: str = Field(..., min_length=2, max_length=80)
    preferred_colours: List[str] = Field(default_factory=list, max_length=15)
    furniture_preferences: List[str] = Field(default_factory=list, max_length=20)
    budget: str = Field(..., min_length=1, max_length=100)
    additional_instructions: Optional[str] = Field(default=None, max_length=1000)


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
    """API response wrapping Groq LLM recommendations."""

    model: str
    room_type: str
    design_style: str
    recommendations: DesignRecommendationsResult
