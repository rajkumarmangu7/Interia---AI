"""Pydantic schemas for Groq Vision room analysis."""

from typing import List, Optional

from pydantic import BaseModel, Field


class RoomAnalysisRequest(BaseModel):
    """Request to analyze a previously uploaded room image."""

    image_id: str = Field(..., min_length=1, description="ID returned by POST /api/uploads/room-image")
    additional_context: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional context about the room photo to assist vision analysis.",
    )


class DetectedElement(BaseModel):
    """An interior element observed in the room photo."""

    name: str
    description: Optional[str] = None
    color: Optional[str] = None
    material: Optional[str] = None
    condition: Optional[str] = None
    confidence: str = Field(default="uncertain", description="high | medium | low | uncertain")


class RoomAnalysisResult(BaseModel):
    """Structured room analysis produced by Groq Vision."""

    room_type_estimate: str = "uncertain"
    overall_summary: str
    furniture: List[DetectedElement] = Field(default_factory=list)
    flooring: List[DetectedElement] = Field(default_factory=list)
    walls: List[DetectedElement] = Field(default_factory=list)
    doors: List[DetectedElement] = Field(default_factory=list)
    windows: List[DetectedElement] = Field(default_factory=list)
    lighting: List[DetectedElement] = Field(default_factory=list)
    decorations: List[DetectedElement] = Field(default_factory=list)
    color_palette_observed: List[str] = Field(default_factory=list)
    space_and_layout_notes: str = ""
    improvement_areas: List[str] = Field(default_factory=list)
    uncertainties: List[str] = Field(default_factory=list)


class RoomAnalysisResponse(BaseModel):
    """API response wrapping Groq Vision analysis."""

    image_id: str
    image_url: str
    model: str
    analysis: RoomAnalysisResult
