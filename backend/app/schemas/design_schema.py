"""Pydantic schemas for saved interior design projects."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class DesignCreateRequest(BaseModel):
    """Create and persist a completed (or in-progress) design project."""

    project_name: str = Field(..., min_length=2, max_length=120)
    room_details: Dict[str, Any] = Field(default_factory=dict)
    design_preferences: Dict[str, Any] = Field(default_factory=dict)
    uploaded_image_id: Optional[str] = None
    uploaded_image_path: Optional[str] = None
    room_analysis: Optional[Dict[str, Any]] = None
    recommendations: Optional[Dict[str, Any]] = None
    similar_references: List[Dict[str, Any]] = Field(default_factory=list)
    generated_image_path: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=2000)


class DesignUpdateRequest(BaseModel):
    """Update fields on an existing design project."""

    project_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    room_details: Optional[Dict[str, Any]] = None
    design_preferences: Optional[Dict[str, Any]] = None
    uploaded_image_id: Optional[str] = None
    uploaded_image_path: Optional[str] = None
    room_analysis: Optional[Dict[str, Any]] = None
    recommendations: Optional[Dict[str, Any]] = None
    similar_references: Optional[List[Dict[str, Any]]] = None
    generated_image_path: Optional[str] = None
    notes: Optional[str] = Field(default=None, max_length=2000)


class DesignResponse(BaseModel):
    """Serialized design project returned by API."""

    id: str
    user_id: str
    project_name: str
    room_details: Dict[str, Any]
    design_preferences: Dict[str, Any]
    uploaded_image_id: Optional[str] = None
    uploaded_image_path: Optional[str] = None
    uploaded_image_url: Optional[str] = None
    room_analysis: Optional[Dict[str, Any]] = None
    recommendations: Optional[Dict[str, Any]] = None
    similar_references: List[Dict[str, Any]] = Field(default_factory=list)
    generated_image_path: Optional[str] = None
    generated_image_url: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class DesignListResponse(BaseModel):
    """List response for authenticated user's design projects."""

    total: int
    items: List[DesignResponse]
