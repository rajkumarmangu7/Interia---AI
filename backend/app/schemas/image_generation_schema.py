"""Pydantic schemas for image-to-image redesign generation."""

from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.budget_schema import BudgetEvaluationResult, RoomDimensions
from app.schemas.recommendation_schema import DesignRecommendationsResult


class ImageGenerationRequest(BaseModel):
    """Request to generate a budget-based redesigned room image via Cloudflare Workers AI."""

    image_id: str = Field(..., min_length=1)
    design_style: str = Field(..., min_length=2, max_length=80)
    room_type: str = Field(default="room", min_length=2, max_length=80)
    dimensions: Optional[RoomDimensions] = Field(
        default=None,
        description="Manually entered room dimensions (never auto-estimated from images).",
    )
    budget_inr: Optional[float] = Field(
        default=None,
        gt=0,
        le=50_000_000,
        description="Renovation budget in INR so generated visuals reflect budget-appropriate finishes.",
    )
    budget_evaluation: Optional[BudgetEvaluationResult] = None
    preferred_colours: List[str] = Field(default_factory=list, max_length=15)
    recommendations: Optional[DesignRecommendationsResult] = None
    custom_prompt: Optional[str] = Field(default=None, max_length=1000)
    strength: float = Field(
        default=0.65,
        ge=0.1,
        le=0.95,
        description="Control/transformation strength (0.1 preserves original closely, 0.95 transforms heavily).",
    )
    negative_prompt: Optional[str] = Field(
        default="blurry, distorted, warped walls, low quality, cartoon, watermark, text",
        max_length=500,
    )


class ImageGenerationResponse(BaseModel):
    """Response containing the generated redesigned room image metadata."""

    source_image_id: str
    provider: str
    prompt_used: str
    generated_filename: str
    relative_path: str
    generated_image_url: str
    budget_inr: Optional[float] = None
    budget_tier: Optional[str] = None
    cost_disclaimer: str = (
        "Generated visuals illustrate style and mood only and cannot guarantee actual renovation costs. "
        "Validate costs via POST /api/design/estimate-budget."
    )


class ImageGenerationStatusResponse(BaseModel):
    """Readiness status for the configured image-to-image provider."""

    provider: str
    configured: bool
    required_env_vars: List[str]
    message: str
