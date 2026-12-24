"""Pydantic schemas for CLIP + FAISS similarity search."""

from typing import List, Optional

from pydantic import BaseModel, Field


class SimilaritySearchRequest(BaseModel):
    """Search for interior reference images similar to an uploaded room image."""

    image_id: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    style_filter: Optional[str] = Field(default=None, max_length=80)
    room_type_filter: Optional[str] = Field(default=None, max_length=80)


class SimilarReferenceItem(BaseModel):
    """Metadata and cosine similarity score for a matched reference image."""

    reference_id: str
    faiss_index_id: Optional[int] = None
    filename: str
    title: str
    room_category: Optional[str] = None
    style: Optional[str] = None
    room_type: Optional[str] = None
    colors: List[str] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)
    description: Optional[str] = None
    image_url: str
    relative_path: str
    similarity_score: float


class SimilaritySearchResponse(BaseModel):
    """Response from FAISS similarity search."""

    query_image_id: str
    clip_model: str
    total_indexed: int
    results: List[SimilarReferenceItem] = Field(default_factory=list)
    message: Optional[str] = None


class ReindexResponse(BaseModel):
    """Response after rebuilding the CLIP/FAISS reference index."""

    clip_model: str
    total_indexed: int
    reference_dir: str
    index_path: str
    skipped_files: List[str] = Field(default_factory=list)
