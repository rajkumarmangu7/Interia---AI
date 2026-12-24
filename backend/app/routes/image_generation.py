"""Image-to-image room redesign generation REST routes."""

from fastapi import APIRouter, Depends, status
from pymongo.database import Database

from app.database.mongodb import get_database
from app.schemas.auth_schema import UserResponse
from app.schemas.image_generation_schema import (
    ImageGenerationRequest,
    ImageGenerationResponse,
    ImageGenerationStatusResponse,
)
from app.services.auth_service import get_current_user
from app.services.cost_estimation_service import determine_budget_tier
from app.services.design_service import get_owned_uploaded_image
from app.services.image_generation_service import image_generation_service
from app.utils.file_handler import build_media_url, resolve_stored_file

router = APIRouter(prefix="/design", tags=["Image Generation"])


@router.get(
    "/generate-image/status",
    response_model=ImageGenerationStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Check image-to-image provider configuration status",
)
def check_image_generation_status(
    current_user: UserResponse = Depends(get_current_user),
) -> ImageGenerationStatusResponse:
    """Return provider name and required env vars without exposing secret values."""
    _ = current_user
    return image_generation_service.get_status()


@router.post(
    "/generate-image",
    response_model=ImageGenerationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a redesigned room image via Cloudflare Workers AI (free tier)",
)
async def generate_room_image(
    payload: ImageGenerationRequest,
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> ImageGenerationResponse:
    """Transform an uploaded room image using Cloudflare Workers AI free-tier img2img."""
    image_doc = get_owned_uploaded_image(db, payload.image_id, current_user.id)
    source_path = resolve_stored_file(image_doc["relative_path"])

    provider, prompt_used, stored_filename, relative_path = await image_generation_service.generate_redesign(
        source_image_path=source_path,
        mime_type=image_doc.get("mime_type", "image/jpeg"),
        payload=payload,
    )
    budget_tier = None
    if payload.budget_evaluation is not None:
        budget_tier = payload.budget_evaluation.budget_tier
    elif payload.budget_inr is not None:
        area = payload.dimensions.floor_area_sqft if payload.dimensions else 120.0
        budget_tier = determine_budget_tier(payload.budget_inr, area)

    return ImageGenerationResponse(
        source_image_id=payload.image_id,
        provider=provider,
        prompt_used=prompt_used,
        generated_filename=stored_filename,
        relative_path=relative_path,
        generated_image_url=build_media_url(relative_path),
        budget_inr=payload.budget_inr,
        budget_tier=budget_tier,
    )
