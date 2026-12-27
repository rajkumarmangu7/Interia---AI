"""Image-to-image room redesign generation REST routes."""

import hashlib
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from pymongo.database import Database

from app.database.mongodb import get_database, get_generated_image_cache_collection
from app.schemas.analysis_schema import (
    ROOM_CONFIRMATION_CONFIDENCE_THRESHOLD,
    RoomAnalysisResult,
    classify_canonical_room_type,
)
from app.schemas.auth_schema import UserResponse
from app.schemas.image_generation_schema import (
    ImageGenerationRequest,
    ImageGenerationResponse,
    ImageGenerationStatusResponse,
)
from app.services.auth_service import get_current_user
from app.services.cost_estimation_service import (
    determine_budget_tier,
    estimate_renovation_budget,
)
from app.services.design_service import get_owned_uploaded_image
from app.services.image_generation_service import (
    compute_output_dimensions,
    get_image_dimensions,
    image_generation_service,
)
from app.services.preservation_map_service import (
    build_preservation_map,
    validate_protected_region_alignment,
)
from app.services.product_catalog_service import get_verified_products_by_category
from app.services.structure_check_service import (
    check_furniture_preservation_with_vision,
    check_structural_preservation,
)
from app.utils.exceptions import InteriaException
from app.utils.file_handler import build_media_url, resolve_stored_file
from app.utils.logger import get_logger

logger = get_logger(__name__)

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

    # Resolve authoritative room identity from Vision analysis (request OR cached on uploaded_images doc).
    # NEVER trust a conflicting manual frontend room_type over a confident Vision detection,
    # and NEVER silently default to bedroom or kitchen when uncertain.
    effective_analysis = payload.room_analysis
    if effective_analysis is None and isinstance(image_doc.get("room_analysis"), dict):
        try:
            effective_analysis = RoomAnalysisResult.model_validate(image_doc["room_analysis"])
        except Exception:
            effective_analysis = None

    detected_room_type: str = "unknown"
    room_type_confidence = None
    needs_room_confirmation = False
    effective_room_type = (payload.room_type or "").strip() or "unknown"

    if effective_analysis is not None:
        canon = effective_analysis.room_type_canonical
        if canon in ("unknown", "other"):
            canon, _ = classify_canonical_room_type(effective_analysis.room_type_estimate)
        detected_room_type = canon
        room_type_confidence = effective_analysis.room_type_confidence
        needs_room_confirmation = bool(
            canon in ("unknown", "other")
            or (room_type_confidence is not None and room_type_confidence < ROOM_CONFIRMATION_CONFIDENCE_THRESHOLD)
        )
        if canon not in ("unknown", "other") and (
            room_type_confidence is None or room_type_confidence >= ROOM_CONFIRMATION_CONFIDENCE_THRESHOLD
        ):
            if effective_room_type.lower() != canon:
                logger.info(
                    "Authoritative room detection overrode manual room_type='%s' -> '%s' (conf=%s).",
                    effective_room_type,
                    canon,
                    room_type_confidence,
                )
            effective_room_type = canon
    else:
        canon_manual, recognized_manual = classify_canonical_room_type(effective_room_type)
        if recognized_manual:
            effective_room_type = canon_manual
            detected_room_type = canon_manual
        else:
            effective_room_type = "unknown"
            needs_room_confirmation = True

    # Strict Phase 1 budget validation gate: NEVER silently generate for an over-budget plan!
    validated_eval = payload.budget_evaluation
    if payload.budget_inr is not None and payload.dimensions is not None:
        catalog_products = get_verified_products_by_category(db)
        validated_eval = estimate_renovation_budget(
            room_type=effective_room_type,
            dimensions=payload.dimensions,
            budget_inr=payload.budget_inr,
            researched_prices=catalog_products or None,
        )
    if validated_eval is not None and not validated_eval.is_budget_compliant:
        shortfall = round(validated_eval.total_estimated_cost_inr - validated_eval.user_budget_inr, 2)
        raise InteriaException(
            message=(
                f"Budget insufficient for image generation: minimum estimated cost "
                f"(Rs. {validated_eval.total_estimated_cost_inr:,.0f}) exceeds your budget "
                f"(Rs. {validated_eval.user_budget_inr:,.0f}) by Rs. {shortfall:,.0f}. "
                "Increase your budget or reduce renovation scope before generating a redesign."
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            error_code="INSUFFICIENT_BUDGET",
            details={
                "user_budget_inr": validated_eval.user_budget_inr,
                "estimated_total_inr": validated_eval.total_estimated_cost_inr,
                "shortfall_inr": shortfall,
                "budget_validation_status": validated_eval.budget_validation_status,
                "revision_notes": validated_eval.revision_notes,
            },
        )

    effective_payload = payload.model_copy(
        update={
            "room_type": effective_room_type,
            "room_analysis": effective_analysis,
            "budget_evaluation": validated_eval,
        }
    )

    budget_tier = None
    if validated_eval is not None:
        budget_tier = validated_eval.budget_tier
    elif payload.budget_inr is not None:
        area = payload.dimensions.floor_area_sqft if payload.dimensions else 120.0
        budget_tier = determine_budget_tier(payload.budget_inr, area, room_type=effective_room_type)

    # Deterministic result caching: clicking Redesign again with identical inputs returns
    # the EXACT same saved image instead of regenerating from fresh random noise.
    dims_sig = (
        {
            "l": round(float(payload.dimensions.length), 2),
            "w": round(float(payload.dimensions.width), 2),
            "h": round(float(payload.dimensions.height), 2),
            "u": payload.dimensions.unit,
        }
        if payload.dimensions is not None
        else None
    )
    cache_material = {
        "user_id": current_user.id,
        "image_id": payload.image_id,
        "room_type": effective_room_type.strip().lower(),
        "design_style": payload.design_style.strip().lower(),
        "budget_inr": round(float(payload.budget_inr), 2) if payload.budget_inr is not None else None,
        "budget_tier": budget_tier,
        "dimensions": dims_sig,
        "preferred_colours": sorted(c.strip().lower() for c in payload.preferred_colours if c and c.strip()),
        "allowed_removals": sorted(a.strip().lower() for a in payload.allowed_removals if a and a.strip()),
        "custom_prompt": (payload.custom_prompt or "").strip().lower(),
        "negative_prompt": (payload.negative_prompt or "").strip().lower(),
        "strength": round(float(payload.strength), 2),
    }
    cache_key = hashlib.sha256(
        json.dumps(cache_material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    cache_coll = get_generated_image_cache_collection(db)
    if not payload.force_regenerate:
        try:
            cached = cache_coll.find_one({"cache_key": cache_key, "user_id": current_user.id})
            if cached and isinstance(cached.get("response"), dict):
                cached_rel = cached["response"].get("relative_path")
                if cached_rel and resolve_stored_file(cached_rel).is_file():
                    logger.info(
                        "Returning cached redesign image (cache_key=%s... image_id=%s).",
                        cache_key[:10],
                        payload.image_id,
                    )
                    return ImageGenerationResponse.model_validate(
                        {**cached["response"], "cache_hit": True}
                    )
        except Exception:
            # Missing file (e.g. after ephemeral disk restart) -> regenerate cleanly
            pass

    src_w, src_h = get_image_dimensions(source_path)
    out_w, out_h = compute_output_dimensions(src_w, src_h, max_dim=1024, min_dim=256)
    provider, prompt_used, stored_filename, relative_path = await image_generation_service.generate_redesign(
        source_image_path=source_path,
        mime_type=image_doc.get("mime_type", "image/jpeg"),
        payload=effective_payload,
    )
    preservation_map = build_preservation_map(effective_analysis, allowed_removals=payload.allowed_removals)
    structure_check = None
    furniture_check = None
    alignment_validation = None
    try:
        generated_path = resolve_stored_file(relative_path)
        structure_check = check_structural_preservation(source_path, generated_path)
        if preservation_map is not None:
            alignment_validation = validate_protected_region_alignment(
                source_image_path=source_path,
                generated_image_bytes=generated_path.read_bytes(),
                pmap=preservation_map,
            )
        gen_mime = "image/jpeg" if relative_path.lower().endswith((".jpg", ".jpeg")) else "image/png"
        furniture_check = check_furniture_preservation_with_vision(
            source_analysis=effective_analysis,
            generated_image_path=generated_path,
            mime_type=gen_mime,
            allowed_removals=payload.allowed_removals,
        )
    except Exception:
        pass

    result_response = ImageGenerationResponse(
        source_image_id=payload.image_id,
        provider=provider,
        prompt_used=prompt_used,
        generated_filename=stored_filename,
        relative_path=relative_path,
        generated_image_url=build_media_url(relative_path),
        source_width=src_w,
        source_height=src_h,
        output_width=out_w,
        output_height=out_h,
        budget_inr=payload.budget_inr,
        budget_tier=budget_tier,
        detected_room_type=detected_room_type,
        room_type_confidence=room_type_confidence,
        needs_room_confirmation=needs_room_confirmation,
        cache_hit=False,
        structure_check=structure_check,
        furniture_check=furniture_check,
        preservation_map=preservation_map,
        alignment_validation=alignment_validation,
    )
    try:
        now = datetime.now(timezone.utc)
        cache_coll.update_one(
            {"cache_key": cache_key},
            {
                "$set": {
                    "cache_key": cache_key,
                    "user_id": current_user.id,
                    "image_id": payload.image_id,
                    "response": result_response.model_dump(mode="json"),
                    "updated_at": now,
                },
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )
    except Exception as exc:
        logger.warning("Could not persist redesign cache entry: %s", type(exc).__name__)
    return result_response
