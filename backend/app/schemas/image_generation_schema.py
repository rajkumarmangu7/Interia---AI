"""Pydantic schemas for image-to-image redesign generation."""

from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.analysis_schema import (
    AlignmentValidationReport,
    ArchitecturalPreservationMap,
    RoomAnalysisResult,
)
from app.schemas.budget_schema import BudgetEvaluationResult, RoomDimensions
from app.schemas.recommendation_schema import DesignRecommendationsResult


class StructureCheckResult(BaseModel):
    """Heuristic automated structural similarity check (NOT proof of architectural identity)."""

    available: bool = False
    structure_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    structure_status: str = Field(
        default="unavailable",
        description="preserved | moderate_drift | high_drift | unavailable",
    )
    aspect_ratio_source: Optional[float] = None
    aspect_ratio_generated: Optional[float] = None
    aspect_ratio_diff_pct: Optional[float] = None
    edge_similarity_score: Optional[float] = None
    strong_edge_similarity_score: Optional[float] = None
    projection_similarity_score: Optional[float] = None
    hv_line_similarity_score: Optional[float] = None
    boundary_similarity_score: Optional[float] = None
    architecture_vision_warnings: List[str] = Field(default_factory=list)
    source_dimensions: Optional[str] = None
    generated_dimensions: Optional[str] = None
    structure_warnings: List[str] = Field(default_factory=list)
    disclaimer: str = (
        "Heuristic edge/alignment similarity score only (furniture & decor changes naturally lower it). "
        "It cannot guarantee that walls, doors, windows, or ceiling structure are unchanged."
    )


class FurnitureCheckResult(BaseModel):
    """Separate furniture count & position preservation check (distinct from architecture)."""

    available: bool = False
    method: str = Field(
        default="unavailable",
        description="vision_inventory_diff | unavailable",
    )
    status: str = Field(
        default="unavailable",
        description="preserved | drift_detected | unavailable",
    )
    source_counts: dict[str, int] = Field(default_factory=dict)
    generated_counts: dict[str, int] = Field(default_factory=dict)
    allowed_removals: List[str] = Field(default_factory=list)
    missing_items: List[str] = Field(default_factory=list)
    duplicated_or_added_items: List[str] = Field(default_factory=list)
    displaced_items: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    summary: Optional[str] = None
    disclaimer: str = (
        "Automated Vision inventory comparison is an estimate (NOT proof of exact placement). "
        "Partially occluded or restyled furniture can affect detected counts and boxes."
    )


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
    room_analysis: Optional[RoomAnalysisResult] = Field(
        default=None,
        description="Optional Groq Vision room analysis supplying visible walls, doors, windows, ceiling, viewpoint, and furniture inventory.",
    )
    allowed_removals: List[str] = Field(
        default_factory=list,
        max_length=15,
        description="Optional furniture types/IDs explicitly approved for removal by the selected budget plan.",
    )
    preferred_colours: List[str] = Field(default_factory=list, max_length=15)
    recommendations: Optional[DesignRecommendationsResult] = None
    custom_prompt: Optional[str] = Field(default=None, max_length=1000)
    strength: float = Field(
        default=0.55,
        ge=0.1,
        le=0.95,
        description=(
            "Prompt-level restyling preference only (NOT a native denoising strength parameter "
            "on Cloudflare FLUX.2 [klein] 4B; not sent as an API field)."
        ),
    )
    negative_prompt: Optional[str] = Field(
        default="blurry, distorted, warped walls, low quality, cartoon, watermark, text",
        max_length=500,
    )
    force_regenerate: bool = Field(
        default=False,
        description="When false (default), identical inputs return the exact same cached redesign image.",
    )


class ImageGenerationResponse(BaseModel):
    """Response containing the generated redesigned room image metadata."""

    source_image_id: str
    provider: str
    prompt_used: str
    generated_filename: str
    relative_path: str
    generated_image_url: str
    source_width: Optional[int] = None
    source_height: Optional[int] = None
    output_width: Optional[int] = None
    output_height: Optional[int] = None
    budget_inr: Optional[float] = None
    budget_tier: Optional[str] = None
    detected_room_type: Optional[str] = None
    room_type_confidence: Optional[float] = None
    needs_room_confirmation: bool = False
    cache_hit: bool = Field(
        default=False,
        description="True when returning the previously generated image for identical inputs.",
    )
    structure_check: Optional[StructureCheckResult] = None
    furniture_check: Optional[FurnitureCheckResult] = None
    preservation_map: Optional[ArchitecturalPreservationMap] = Field(
        default=None,
        description="Internal spatial preservation map (protected zones, mirrors/glass, built-ins, movable items). Hidden from customer UI.",
    )
    alignment_validation: Optional[AlignmentValidationReport] = Field(
        default=None,
        description="Internal strict post-generation region alignment check. Hidden from customer UI.",
    )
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
