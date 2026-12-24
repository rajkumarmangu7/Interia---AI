"""CLIP + FAISS interior image similarity search REST routes."""

from fastapi import APIRouter, Depends, status
from pymongo.database import Database

from app.database.mongodb import get_database
from app.schemas.auth_schema import UserResponse
from app.schemas.similarity_schema import (
    ReindexResponse,
    SimilaritySearchRequest,
    SimilaritySearchResponse,
)
from app.services.auth_service import get_current_user
from app.services.design_service import get_owned_uploaded_image
from app.services.faiss_service import faiss_service
from app.utils.file_handler import resolve_stored_file

router = APIRouter(prefix="/similarity", tags=["Similarity Search"])


@router.post(
    "/search",
    response_model=SimilaritySearchResponse,
    status_code=status.HTTP_200_OK,
    summary="Search similar reference interior images using CLIP + FAISS",
)
def search_similar_designs(
    payload: SimilaritySearchRequest,
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> SimilaritySearchResponse:
    """Compute CLIP embeddings for the uploaded image and retrieve closest matches from FAISS."""
    image_doc = get_owned_uploaded_image(db, payload.image_id, current_user.id)
    image_path = resolve_stored_file(image_doc["relative_path"])

    return faiss_service.search_similar(
        query_image_id=payload.image_id,
        query_image_path=image_path,
        top_k=payload.top_k,
        style_filter=payload.style_filter,
        room_type_filter=payload.room_type_filter,
    )


@router.post(
    "/reindex",
    response_model=ReindexResponse,
    status_code=status.HTTP_200_OK,
    summary="Rebuild the CLIP/FAISS reference image index",
)
def reindex_reference_images(
    current_user: UserResponse = Depends(get_current_user),
) -> ReindexResponse:
    """Scan backend/reference_images/, compute CLIP embeddings, and save the FAISS index."""
    _ = current_user  # Require authentication
    return faiss_service.build_index()
