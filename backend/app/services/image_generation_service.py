"""Free-tier cloud image-to-image AI generation service (Cloudflare Workers AI).

IMPORTANT:
- Groq is NOT used for image generation.
- Stability AI and deprecated Stable Diffusion v1.5 models have been removed.
- No paid providers or automatic fallbacks are configured.
- Uses verified Cloudflare Workers AI free-tier FLUX.2 [klein] model:
  @cf/black-forest-labs/flux-2-klein-4b (default)
- Free allowance: 10,000 Neurons/day on Workers Free plan (resets 00:00 UTC).
- Hard-stops with HTTP 429 (CLOUDFLARE_FREE_LIMIT_EXCEEDED) on quota exhaustion
  (HTTP 429 or Cloudflare error codes 4006 / 3036) with NO automatic retries.
- If credentials are missing, raises ServiceUnavailableError (HTTP 503) and
  never returns fake or placeholder images.
"""

import base64
import io
import re
from pathlib import Path
from typing import Any, List, Optional, Tuple

import httpx
from PIL import Image

from app.config.settings import get_settings
from app.schemas.image_generation_schema import (
    ImageGenerationRequest,
    ImageGenerationStatusResponse,
)
from app.services.cost_estimation_service import (
    build_budget_prompt_constraints,
    determine_budget_tier,
)
from app.utils.exceptions import ExternalServiceError, ServiceUnavailableError
from app.utils.file_handler import save_generated_image
from app.utils.logger import get_logger
from app.utils.tls import inject_system_truststore as _inject_system_truststore

logger = get_logger(__name__)

VERIFIED_CLOUDFLARE_FREE_MODEL = "@cf/black-forest-labs/flux-2-klein-4b"
SUPPORTED_CLOUDFLARE_MODELS = {VERIFIED_CLOUDFLARE_FREE_MODEL}
FREE_LIMIT_ERROR_CODES = {4006, 3036}
DEPRECATED_ERROR_CODES = {5028}
INVALID_ROUTE_ERROR_CODES = {7003}
MAX_INPUT_IMAGE_DIMENSION = 511
_ACCOUNT_ID_RE = re.compile(r"^[0-9a-fA-F]{32}$")

# Style-specific visual cues so FLUX.2 produces unmistakably distinct redesigns
# of the exact same room when the user switches styles.
STYLE_VISUAL_GUIDES = {
    "modern": (
        "clean geometric silhouettes, smooth matte neutral walls with one bold charcoal or muted-accent wall, "
        "sleek straight-lined furniture, matte black or brushed metal hardware, minimalist pendant or track lighting"
    ),
    "contemporary": (
        "soft curved furniture edges, layered warm taupe/greige/ivory tones, subtle textured fabrics, "
        "sleek modern lighting fixtures, crisp balanced styling with a focal artwork"
    ),
    "minimalist": (
        "uncluttered serene space, crisp warm white or soft alabaster walls, low-profile handleless furniture, "
        "hidden storage, plain monochrome linen/cotton textiles, restrained single focal decor piece"
    ),
    "scandinavian": (
        "bright airy chalk-white and pale grey walls, light natural oak/birch timber furniture with tapered legs, "
        "cozy pale linen and knit throws, soft woven neutral rug, gentle diffused daylight and leafy plant"
    ),
    "industrial": (
        "moody concrete-grey or limewash accent wall, dark charcoal steel frames paired with raw distressed timber, "
        "exposed matte black bulb/track fixtures, dark olive/tan/rust textiles, rugged utilitarian charm"
    ),
    "traditional indian": (
        "warm terracotta/cream/ochre Indian palette, carved dark teak or sheesham wood furniture accents, "
        "handloom block-printed cotton cushions and curtains, brass diya/pendant lamp warmth, dhurrie rug"
    ),
    "modern indian": (
        "contemporary Indian home warmth: earthy sage/terracotta/warm ivory walls, sleek teak-toned wood with "
        "woven cane accents, handloom cotton drapery and cushions, warm brass-finish lighting, potted indoor plant"
    ),
    "japandi": (
        "calm fusion of Japanese and Nordic design: warm greige/stone plaster walls, low-profile natural oak/ash "
        "furniture, slatted wood touches, muted beige/charcoal linen textiles, warm paper/dome lantern glow"
    ),
    "bohemian": (
        "relaxed layered textures, warm earthy ivory and terracotta tones, rattan/cane accents, macrame or woven "
        "wall hangings, patterned cotton cushions, cozy layered rug, abundant potted indoor plants"
    ),
    "rustic": (
        "warm textured limewash or cream plaster walls, natural reclaimed wood grain furniture, rough-woven jute "
        "and linen fabrics, matte iron accents, earthy brown/olive/sand tones, cozy warm lighting"
    ),
    "mid-century modern": (
        "clean tapered wooden legs, walnut-toned low-profile furniture, warm mustard/olive/teal accents against "
        "crisp off-white walls, retro geometric pendant or tripod floor lamp, bold framed graphic art"
    ),
    "art deco": (
        "refined symmetrical lines, deep emerald/navy/charcoal accent against warm ivory walls, subtle brushed "
        "brass trim, velvet or tailored upholstered textures, sculpted frosted-globe pendant lighting"
    ),
    "coastal": (
        "breezy sunlit white and soft sand walls, muted ocean-blue and sage cotton textiles, light bleached wood "
        "and woven cane seating, airy sheer white curtains, natural jute rug, relaxed uncluttered feel"
    ),
}

BUDGET_VISUAL_FINISH_GUIDES = {
    "ultra_budget": (
        "Ultra-Budget / Essentials Only finish: basic matte distemper or plain emulsion paint, "
        "simple flat-pack engineered wood or slim metal-frame fixtures and units, plain cotton soft textiles where appropriate, "
        "basic warm LED batten or simple bulb fixtures, keep existing floor clean, clutter removed"
    ),
    "economy": (
        "Economy / Value-Focused finish: fresh washable emulsion paint with one clean accent wall, "
        "practical laminate engineered wood finishes, simple ready-made textiles where appropriate, "
        "simple LED ceiling panel plus one affordable accent light, clean floor styling, 1-2 minimal accents"
    ),
    "mid_range": (
        "Mid-Range / Balanced finish: rich matte emulsion with refined accent wall, modular laminate finishes "
        "with warm wood grain and neat storage, layered modern textiles where appropriate, warm recessed LED downlights "
        "with one simple pendant or task light, clean flooring finish, tasteful minimal decor"
    ),
    "premium": (
        "Premium / High-Finish look: designer smooth emulsion with restrained accent feature wall, "
        "refined hardwood or tailored finishes, bespoke cabinetry or upholstery appropriate to this room type, "
        "layered warm architectural lighting with pendant and subtle cove glow, premium flooring finish, curated focal art"
    ),
}

# Strict room-identity locks so FLUX.2 NEVER turns a kitchen into a bedroom,
# a bedroom into a living room, or a living room into a kitchen/bedroom.
ROOM_TYPE_LOCK_RULES = {
    "kitchen": {
        "canonical": "kitchen",
        "keep": "strictly a working kitchen with the exact countertop layout, stove/hob position, sink, plumbing wall, chimney/hood, backsplash zone, base cabinets, and wall cabinets",
        "replace": "cabinet shutter laminates/colours, cabinet handles, backsplash tiles, wall paint, countertop surface finish, under-cabinet/ceiling lighting, and neat kitchen counter styling",
        "forbidden": "bed, mattress, pillows, bedding, bedroom, wardrobe, sofa, couch, sectional, TV lounge, living room seating, coffee table",
    },
    "bedroom": {
        "canonical": "bedroom",
        "keep": "strictly a bedroom sleeping space with the exact bed zone, wardrobe wall, door frame, windows, ceiling height, and camera perspective",
        "replace": "wall paint colours, bed frame and headboard styling, bedding/sheets/cushions, wardrobe shutter finish, curtains, bedside lighting/ceiling fixtures, rug, and minimal bedroom wall decor",
        "forbidden": "kitchen cabinets, stove, gas hob, sink, backsplash, countertop, chimney, sofa set, living room sectional, TV lounge hall, dining hall",
    },
    "living room": {
        "canonical": "living room",
        "keep": "strictly a living room lounge area with the exact seating zone, TV/media wall, door frame, windows, ceiling height, and camera perspective",
        "replace": "wall paint colours, sofa upholstery and cushions, coffee table, media console finish, curtains, rug, ceiling/floor/pendant lighting, and minimal wall decor",
        "forbidden": "bed, mattress, pillows, bedding, bedroom, wardrobe, kitchen cabinets, stove, gas hob, sink, backsplash, countertop, chimney",
    },
    "study room": {
        "canonical": "study room",
        "keep": "strictly a home study/work room with the exact desk wall, window position, door frame, ceiling height, and camera perspective",
        "replace": "wall paint colours, study desk and ergonomic chair, wall shelving/bookcase finish, task and ceiling lighting, window blinds/curtains, and tidy desk styling",
        "forbidden": "bed, mattress, bedding, bedroom, sofa set, living room lounge, kitchen cabinets, stove, gas hob, sink, countertop",
    },
    "dining room": {
        "canonical": "dining room",
        "keep": "strictly a dining room with the exact dining table zone, crockery/sideboard wall, door frame, windows, ceiling height, and camera perspective",
        "replace": "wall paint colours, dining table and chairs, sideboard/crockery unit finish, pendant/ceiling lighting, curtains, and minimal table styling",
        "forbidden": "bed, mattress, bedding, bedroom, sofa set, sectional couch, TV lounge, kitchen stove, gas hob, sink, wardrobe",
    },
    "bathroom": {
        "canonical": "bathroom",
        "keep": "strictly a bathroom with the exact vanity/sink, mirror wall, shower/wet zone, toilet position, door, window, and camera perspective",
        "replace": "wall and floor tiles, vanity cabinet finish, mirror frame, warm mirror/ceiling lighting, fittings, and neat bathroom accessories",
        "forbidden": "bed, mattress, bedroom, sofa, couch, living room, kitchen cabinets, stove, gas hob, dining table, wardrobe",
    },
}


def _resolve_room_lock(room_type: str) -> dict:
    rt = (room_type or "").strip().lower()
    if "kitchen" in rt:
        return ROOM_TYPE_LOCK_RULES["kitchen"]
    if "bed" in rt:
        return ROOM_TYPE_LOCK_RULES["bedroom"]
    if "living" in rt or "hall" in rt or "lounge" in rt:
        return ROOM_TYPE_LOCK_RULES["living room"]
    if "study" in rt or "office" in rt or "work" in rt:
        return ROOM_TYPE_LOCK_RULES["study room"]
    if "dining" in rt:
        return ROOM_TYPE_LOCK_RULES["dining room"]
    if "bath" in rt or "washroom" in rt or "toilet" in rt:
        return ROOM_TYPE_LOCK_RULES["bathroom"]
    label = rt or "room"
    return {
        "canonical": label,
        "keep": f"strictly the exact same {label} function, fixture placement, walls, doors, windows, ceiling height, and camera perspective",
        "replace": f"wall paint colours, finishes, lighting fixtures, textiles, and {label}-appropriate furnishings",
        "forbidden": "converting this space into a different room type, wrong-room furniture, unrelated appliances",
    }


def _strength_edit_instruction(strength: float, design_style: str, room_type: str) -> str:
    """Translate the transformation strength slider into a strict, room-locked FLUX.2 edit instruction."""
    lock = _resolve_room_lock(room_type)
    canon = lock["canonical"]
    if strength <= 0.35:
        return (
            f"Perform a subtle refresh of this EXACT uploaded {canon} photograph in {design_style} style: "
            f"it MUST remain {lock['keep']}. Keep existing layout and main units in place, and gently update "
            f"{lock['replace']}."
        )
    if strength <= 0.70:
        return (
            f"Redesign and restyle this EXACT uploaded {canon} photograph into a noticeably different "
            f"{design_style} {canon}: it MUST remain {lock['keep']}. Do NOT change the room type. "
            f"Keep the exact architectural shell, layout, doors, windows, and camera angle, and visibly "
            f"REPLACE {lock['replace']}."
        )
    return (
        f"Completely renovate this EXACT uploaded {canon} photograph into a bold, visibly transformed "
        f"{design_style} {canon}: it MUST remain {lock['keep']}. NEVER turn this {canon} into a different "
        f"room type. Keep the exact bare architectural shell, wall positions, ceiling height, door frame, "
        f"window openings, fixture layout, and camera perspective, and FULLY REPLACE {lock['replace']}."
    )


def build_redesign_prompt(payload: ImageGenerationRequest) -> str:
    """Compose a room-locked, budget-aware redesign prompt for Cloudflare FLUX.2 [klein].

    Enforces strict room-type preservation (e.g. a kitchen stays a kitchen, a bedroom stays
    a bedroom, a living room stays a living room) while directing visible style, finish, and
    budget-tier transformations on the exact uploaded room space.
    """
    lock = _resolve_room_lock(payload.room_type)
    canon = lock["canonical"]

    parts: List[str] = [
        _strength_edit_instruction(payload.strength, payload.design_style, payload.room_type),
    ]

    style_key = payload.design_style.strip().lower()
    style_guide = STYLE_VISUAL_GUIDES.get(style_key)
    if style_guide:
        parts.append(f"{payload.design_style} visual direction applied strictly to this {canon}: {style_guide}.")
    else:
        parts.append(
            f"{payload.design_style} visual direction applied strictly to this {canon}: distinctive "
            f"{payload.design_style} wall finishes, {canon}-appropriate silhouettes, lighting fixtures, and cohesive styling."
        )

    effective_tier: Optional[str] = None
    if payload.budget_evaluation is not None:
        effective_tier = payload.budget_evaluation.budget_tier
    elif payload.budget_inr is not None:
        area = payload.dimensions.floor_area_sqft if payload.dimensions else 120.0
        effective_tier = determine_budget_tier(payload.budget_inr, area)

    if payload.dimensions:
        parts.append(f"Room dimensions: {payload.dimensions.format_summary()}.")
    if payload.budget_inr is not None and effective_tier is not None:
        parts.append(f"Budget constraint: Rs. {payload.budget_inr:,.0f} INR ({BUDGET_VISUAL_FINISH_GUIDES[effective_tier]}).")
    elif payload.budget_inr is not None or payload.budget_evaluation is not None or payload.dimensions is not None:
        budget_constraints = build_budget_prompt_constraints(
            budget_inr=payload.budget_inr,
            evaluation=payload.budget_evaluation,
            dimensions=payload.dimensions,
        )
        if budget_constraints:
            parts.append(budget_constraints)

    if payload.preferred_colours:
        parts.append(f"New colour palette to apply: {', '.join(payload.preferred_colours)}.")

    if payload.recommendations:
        rec = payload.recommendations
        if rec.wall_colours:
            wall_desc = ", ".join(f"{c.color_name} ({c.role})" for c in rec.wall_colours[:4])
            parts.append(f"Repaint walls to: {wall_desc}.")
        if rec.furniture:
            furn_desc = ", ".join(f.item for f in rec.furniture[:5])
            parts.append(f"Install practical {canon}-sized units/furniture: {furn_desc}.")
        if rec.lighting:
            light_desc = ", ".join(item.item for item in rec.lighting[:3])
            parts.append(f"Update lighting to: {light_desc}.")
        if rec.curtains and canon != "kitchen":
            curtain_desc = ", ".join(c.item for c in rec.curtains[:2])
            parts.append(f"Replace curtains with: {curtain_desc}.")
        if rec.flooring:
            floor_desc = ", ".join(f.item for f in rec.flooring[:2])
            parts.append(f"Floor finish: {floor_desc}.")
        if rec.decorations:
            decor_desc = ", ".join(d.item for d in rec.decorations[:3])
            parts.append(f"Add minimal {canon}-safe decor: {decor_desc}.")

    if payload.custom_prompt:
        parts.append(f"Specific user request: {payload.custom_prompt.strip()}")

    parts.append(
        f"CRITICAL: Keep this photo unmistakably a {canon} (same room function, same camera angle, same walls/windows/doors). "
        f"Do NOT leave the old wall colour or old finishes unchanged; it must look like a real post-renovation photograph "
        f"of the exact same {canon}."
    )

    neg_parts = [lock["forbidden"]]
    if payload.negative_prompt:
        neg_parts.append(payload.negative_prompt.strip())
    if effective_tier in ("ultra_budget", "economy"):
        neg_parts.append("luxury Italian marble, crystal chandelier, ornate false ceiling, expensive designer furniture")
    if neg_parts:
        parts.append(f"Avoid: {', '.join(neg_parts)}.")

    parts.append("Photorealistic natural balanced lighting, crisp realistic textures, ordinary Indian home proportions.")
    return " ".join(parts)


def prepare_cloudflare_input_image(source_image_path: Path) -> Tuple[bytes, str, str, int, int]:
    """Resize source image in memory to fit <=512x512 for FLUX.2 input_image_0 without touching the original file.

    Returns (png_bytes, filename, mime_type, out_width, out_height).
    """
    with Image.open(source_image_path) as img:
        rgb = img.convert("RGB")
        orig_w, orig_h = rgb.size
        # Keep input strictly <= 512x512 as required by Cloudflare FLUX.2 [klein]
        scale = min(1.0, MAX_INPUT_IMAGE_DIMENSION / max(orig_w, orig_h))
        new_w = max(64, int(round(orig_w * scale)))
        new_h = max(64, int(round(orig_h * scale)))
        if (new_w, new_h) != (orig_w, orig_h):
            rgb = rgb.resize((new_w, new_h), Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        rgb.save(buf, format="PNG")
        return buf.getvalue(), "input_image_0.png", "image/png", new_w, new_h


def _round_dim_to_64(value: int, low: int = 256, high: int = 1024) -> int:
    clamped = max(low, min(high, value))
    return max(low, min(high, (clamped // 64) * 64))


def _parse_cloudflare_errors(response: httpx.Response) -> Tuple[List[int], str]:
    """Safely extract numeric error codes and summary message from a Cloudflare JSON error body."""
    codes: List[int] = []
    messages: List[str] = []
    try:
        data: Any = response.json()
    except ValueError:
        return codes, response.text[:300].strip()

    if isinstance(data, dict):
        errors = data.get("errors")
        if isinstance(errors, list):
            for err in errors:
                if isinstance(err, dict):
                    code = err.get("code")
                    if isinstance(code, int):
                        codes.append(code)
                    msg = err.get("message")
                    if msg:
                        messages.append(str(msg))
        if not messages and data.get("message"):
            messages.append(str(data["message"]))
    return codes, "; ".join(messages)[:400]


def _detect_image_extension(image_bytes: bytes) -> str:
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return ".webp"
    return ".png"


class ImageGenerationService:
    """Cloudflare Workers AI free-tier image-to-image redesign service."""

    def get_status(self) -> ImageGenerationStatusResponse:
        """Report whether Cloudflare Workers AI free-tier credentials are configured."""
        settings = get_settings()
        provider = settings.image_gen_provider

        if provider != "cloudflare":
            return ImageGenerationStatusResponse(
                provider=provider,
                configured=False,
                required_env_vars=[
                    "IMAGE_GEN_PROVIDER=cloudflare",
                    "CLOUDFLARE_ACCOUNT_ID",
                    "CLOUDFLARE_API_TOKEN",
                ],
                message=(
                    f"Provider '{provider}' is disabled (no Stability AI or paid fallback allowed). "
                    "Set IMAGE_GEN_PROVIDER=cloudflare, CLOUDFLARE_ACCOUNT_ID, and CLOUDFLARE_API_TOKEN "
                    "in backend/.env to use the verified free-tier Cloudflare Workers AI model "
                    f"({VERIFIED_CLOUDFLARE_FREE_MODEL})."
                ),
            )

        model = settings.cloudflare_img2img_model or VERIFIED_CLOUDFLARE_FREE_MODEL
        if model not in SUPPORTED_CLOUDFLARE_MODELS:
            return ImageGenerationStatusResponse(
                provider="cloudflare",
                configured=False,
                required_env_vars=[f"CLOUDFLARE_IMG2IMG_MODEL={VERIFIED_CLOUDFLARE_FREE_MODEL}"],
                message=(
                    f"Model '{model}' is not approved or is deprecated (no SD v1.5 fallback allowed). "
                    f"Set CLOUDFLARE_IMG2IMG_MODEL={VERIFIED_CLOUDFLARE_FREE_MODEL}."
                ),
            )

        required: List[str] = []
        if not settings.cloudflare_account_id:
            required.append("CLOUDFLARE_ACCOUNT_ID")
        if not settings.cloudflare_api_token:
            required.append("CLOUDFLARE_API_TOKEN")

        if required:
            return ImageGenerationStatusResponse(
                provider="cloudflare",
                configured=False,
                required_env_vars=required,
                message=(
                    f"Cloudflare Workers AI ({model}) requires environment variable(s): "
                    f"{', '.join(required)}. Free allowance: 10,000 Neurons/day (resets 00:00 UTC)."
                ),
            )

        if not _ACCOUNT_ID_RE.fullmatch(settings.cloudflare_account_id):
            return ImageGenerationStatusResponse(
                provider="cloudflare",
                configured=False,
                required_env_vars=["CLOUDFLARE_ACCOUNT_ID"],
                message=(
                    "CLOUDFLARE_ACCOUNT_ID must be a 32-character hexadecimal Cloudflare Account ID."
                ),
            )

        return ImageGenerationStatusResponse(
            provider="cloudflare",
            configured=True,
            required_env_vars=["CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"],
            message=(
                f"Cloudflare Workers AI ({model}) is configured. "
                "Free tier limit: 10,000 Neurons/day; requests stop on quota exhaustion with no paid fallback."
            ),
        )

    async def generate_redesign(
        self,
        source_image_path: Path,
        mime_type: str,
        payload: ImageGenerationRequest,
    ) -> Tuple[str, str, str, str]:
        """Generate a redesigned room image via Cloudflare Workers AI and save under uploads/generated/.

        Returns (provider_name, prompt_used, stored_filename, relative_path).
        """
        _ = mime_type  # Input is normalized in-memory to PNG <=512x512 for FLUX.2
        status = self.get_status()
        if not status.configured:
            raise ServiceUnavailableError(
                f"Image-to-image generation is not configured. {status.message}",
                error_code="IMAGE_GEN_NOT_CONFIGURED",
            )

        prompt = build_redesign_prompt(payload)
        logger.info(
            "Generating redesigned image using provider=cloudflare model=%s source=%s",
            get_settings().cloudflare_img2img_model,
            source_image_path.name,
        )
        image_bytes, ext = await self._call_cloudflare(source_image_path, prompt)
        stored_filename, relative_path, _ = save_generated_image(image_bytes, extension=ext)
        return "cloudflare", prompt, stored_filename, relative_path

    async def _call_cloudflare(
        self,
        source_image_path: Path,
        prompt: str,
    ) -> Tuple[bytes, str]:
        settings = get_settings()
        model = settings.cloudflare_img2img_model
        if model not in SUPPORTED_CLOUDFLARE_MODELS:
            raise ServiceUnavailableError(
                f"Model '{model}' is disabled. Only {VERIFIED_CLOUDFLARE_FREE_MODEL} is permitted.",
                error_code="CLOUDFLARE_MODEL_NOT_ALLOWED",
            )

        input_bytes, input_name, input_mime, _, _ = prepare_cloudflare_input_image(source_image_path)
        width = _round_dim_to_64(settings.cloudflare_output_width)
        height = _round_dim_to_64(settings.cloudflare_output_height)

        url = f"{settings.cloudflare_api_base_url}/accounts/{settings.cloudflare_account_id}/ai/run/{model}"
        headers = {"Authorization": f"Bearer {settings.cloudflare_api_token}"}
        form_data = {
            "prompt": prompt,
            "width": str(width),
            "height": str(height),
        }
        files = {
            "input_image_0": (input_name, input_bytes, input_mime),
        }

        _inject_system_truststore()
        try:
            async with httpx.AsyncClient(timeout=float(settings.image_gen_timeout_seconds)) as client:
                response = await client.post(url, headers=headers, data=form_data, files=files)
        except httpx.TimeoutException as exc:
            logger.error("Cloudflare Workers AI timed out (model=%s): %s", model, type(exc).__name__)
            raise ExternalServiceError(
                "Cloudflare Workers AI request timed out. No automatic retry was performed.",
                error_code="CLOUDFLARE_TIMEOUT",
            ) from exc
        except httpx.HTTPError as exc:
            logger.error("Cloudflare Workers AI connection error (model=%s): %s", model, type(exc).__name__)
            raise ExternalServiceError(
                "Unable to reach Cloudflare Workers AI service.",
                error_code="CLOUDFLARE_CONNECTION_ERROR",
            ) from exc

        if response.status_code >= 400:
            err_codes, err_msg = _parse_cloudflare_errors(response)
            safe_msg = err_msg.replace(settings.cloudflare_account_id, "<REDACTED_ACCOUNT_ID>").replace(
                settings.cloudflare_api_token, "<REDACTED_TOKEN>"
            )
            logger.error(
                "Cloudflare Workers AI error (status=%d codes=%s model=%s): %s",
                response.status_code,
                err_codes,
                model,
                safe_msg,
            )
            # Free-tier exhaustion safeguard: hard-stop immediately, NO retries, NO paid fallback.
            if (
                response.status_code == 429
                or any(c in FREE_LIMIT_ERROR_CODES for c in err_codes)
                or "neuron" in err_msg.lower()
                and "limit" in err_msg.lower()
            ):
                raise ExternalServiceError(
                    (
                        "Cloudflare Workers AI free daily allowance (10,000 Neurons/day) or rate limit "
                        "has been reached. Generation stopped without switching to a paid provider. "
                        "Try again after 00:00 UTC."
                    ),
                    status_code=429,
                    error_code="CLOUDFLARE_FREE_LIMIT_EXCEEDED",
                )
            if response.status_code == 410 or any(c in DEPRECATED_ERROR_CODES for c in err_codes):
                raise ExternalServiceError(
                    f"Cloudflare Workers AI model '{model}' has been deprecated or retired.",
                    error_code="CLOUDFLARE_MODEL_DEPRECATED",
                )
            if response.status_code == 404 or any(c in INVALID_ROUTE_ERROR_CODES for c in err_codes):
                raise ExternalServiceError(
                    "Cloudflare Workers AI endpoint or model was not found (HTTP 404). "
                    "Verify CLOUDFLARE_ACCOUNT_ID (32-char hex) and model availability.",
                    error_code="CLOUDFLARE_ROUTE_NOT_FOUND",
                )
            if response.status_code in (401, 403):
                raise ExternalServiceError(
                    "Cloudflare Workers AI authentication failed. Verify CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN (Workers AI permission).",
                    error_code="CLOUDFLARE_AUTH_FAILED",
                )
            raise ExternalServiceError(
                f"Cloudflare Workers AI image generation failed (HTTP {response.status_code}).",
                error_code="CLOUDFLARE_API_ERROR",
            )

        content_type = (response.headers.get("content-type") or "").lower()
        if "application/json" in content_type:
            try:
                body = response.json()
            except ValueError as exc:
                raise ExternalServiceError(
                    "Cloudflare Workers AI returned invalid JSON.",
                    error_code="CLOUDFLARE_INVALID_RESPONSE",
                ) from exc

            if not isinstance(body, dict) or body.get("success") is False:
                err_codes, err_msg = _parse_cloudflare_errors(response)
                logger.error("Cloudflare Workers AI unsuccessful body (codes=%s): %s", err_codes, err_msg)
                if any(c in FREE_LIMIT_ERROR_CODES for c in err_codes):
                    raise ExternalServiceError(
                        "Cloudflare Workers AI free daily allowance reached. No paid fallback used.",
                        status_code=429,
                        error_code="CLOUDFLARE_FREE_LIMIT_EXCEEDED",
                    )
                raise ExternalServiceError(
                    "Cloudflare Workers AI reported an unsuccessful response.",
                    error_code="CLOUDFLARE_API_ERROR",
                )

            result = body.get("result") if isinstance(body.get("result"), dict) else {}
            image_b64 = result.get("image")
            if not isinstance(image_b64, str) or not image_b64:
                raise ExternalServiceError(
                    "Cloudflare Workers AI response did not include a base64 image.",
                    error_code="CLOUDFLARE_INVALID_OUTPUT",
                )
            if image_b64.startswith("data:") and "," in image_b64:
                image_b64 = image_b64.split(",", 1)[1]
            try:
                image_bytes = base64.b64decode(image_b64)
            except (ValueError, TypeError) as exc:
                raise ExternalServiceError(
                    "Failed to decode base64 image returned by Cloudflare Workers AI.",
                    error_code="CLOUDFLARE_INVALID_OUTPUT",
                ) from exc
            if not image_bytes:
                raise ExternalServiceError(
                    "Cloudflare Workers AI returned empty image data.",
                    error_code="CLOUDFLARE_INVALID_OUTPUT",
                )
            return image_bytes, _detect_image_extension(image_bytes)

        # Fallback only if Cloudflare ever streams raw image bytes for FLUX.2
        if "image/" in content_type and response.content:
            return response.content, _detect_image_extension(response.content)

        raise ExternalServiceError(
            "Cloudflare Workers AI returned an unexpected response format.",
            error_code="CLOUDFLARE_INVALID_OUTPUT",
        )


image_generation_service = ImageGenerationService()
