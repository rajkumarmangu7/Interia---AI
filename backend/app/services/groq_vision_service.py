"""Groq Vision API integration for structured interior room analysis."""

import json
import re
import time
from pathlib import Path
from typing import Any, Dict, Optional

from groq import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError as GroqBadRequestError,
    Groq,
    NotFoundError as GroqNotFoundError,
    RateLimitError,
)
from pydantic import ValidationError

from app.config.settings import get_settings
from app.schemas.analysis_schema import (
    ROOM_CONFIRMATION_CONFIDENCE_THRESHOLD,
    DetectedElement,
    RoomAnalysisResult,
    assign_stable_element_ids,
    audit_ambiguous_windows,
    classify_canonical_room_type,
    compute_furniture_counts,
    has_clear_exterior_evidence,
)
from app.utils.exceptions import ExternalServiceError, ServiceUnavailableError
from app.utils.file_handler import image_file_to_data_url
from app.utils.logger import get_logger
from app.utils.metrics import record_llm_usage
from app.utils.tls import inject_system_truststore as _inject_system_truststore

logger = get_logger(__name__)

ROOM_ANALYSIS_SYSTEM_PROMPT = """You are an architectural and furniture-inventory vision analyst preparing a strict preservation blueprint for interior redesign.
Return ONLY compact, valid JSON matching this EXACT key order. Complete ALL architectural fields FIRST, then list EVERY individual movable furniture piece separately.

Honesty & strict disambiguation rules:
- Report ONLY visible elements. Never invent missing doors, windows, mirrors, exact measurements, or hidden items.
- MIRROR vs WINDOW: Wall mirrors show indoor reflections/frames/solid walls behind them — put them in "mirrors", NEVER in "windows"! Bright reflection in a mirror is NOT a window.
- GLASS PANEL vs WINDOW: Interior glass partitions/cabinet glass go in "glass_panels", NOT "windows" (only exterior daylight openings with frames/sills go in "windows").
- DOOR vs APPLIANCE: Dark doorways/recesses/openings go in "doors", NEVER call them refrigerators or cabinets.
- BUILT-IN SHELVES & APPLIANCES: Wall-mounted/floor-to-ceiling bookcases and fixed cabinetry go in "built_in_structures"; stove, sink, chimney, fridge, washing machine go in "fixed_appliances".
- NO MERGING: Scan left-to-right, foreground-to-background. Emit a SEPARATE entry for EACH distinct wall, door, window, mirror, bed, wardrobe (check back corners too!), table, chair, nightstand, shelf. Give unique "element_id" (e.g. "window_1", "mirror_1", "wardrobe_1", "wardrobe_2", "bed_1", "bed_2") and normalized "object_type".
- Use "bounds_norm": [x_min,y_min,x_max,y_max] (0.0-1.0) ONLY when edges are visible; otherwise omit.
- Add short "relationship" when helpful (e.g. "between bed_1 and bed_2", "on right wall").
- Mark obscured/uncertain items confidence="low" or "uncertain" — if uncertain, preserve original appearance instead of guessing.
- Keep EVERY string very short (2-5 words) and OMIT null keys so JSON fits comfortably under 850 tokens.

Compact element object (include short description/color/material/condition so UI cards stay rich):
{"element_id":"wardrobe_1","object_type":"wardrobe","name":"wood wardrobe","description":"Two-door dark wooden wardrobe","color":"dark brown","material":"wood","condition":"aged/worn","position":"back corner","relationship":"behind bed_2","approx_size_note":"tall","bounds_norm":[0.52,0.33,0.69,0.68],"confidence":"medium","is_permanent":false}

REQUIRED JSON ORDER:
{
  "room_type_estimate": "str (short human label)",
  "room_type_canonical": "bedroom|kitchen|living room|dining room|bathroom|study room|office|other|unknown",
  "room_type_confidence": 0.0,
  "room_purpose_summary": "3-6 words on room function",
  "overall_summary": "1 very short sentence",
  "walls": [element — each visible wall, position, and corner/boundary],
  "doors": [element — each visible door or [] if none visible],
  "windows": [each true EXTERIOR window with "exterior_evidence":"sky/trees/curtains/mullions/sill" — NEVER mirrors!],
  "mirrors": [each visible wall/standing mirror or [] if none],
  "glass_panels": [each interior glass panel/partition or [] if none],
  "ceiling": [ceiling shape, height feel, fixed beams/fixtures],
  "floor_boundaries": "short note on floor edges/corners or null",
  "fixed_architectural_elements": [columns, beams, radiators, niches, plumbing, switches],
  "built_in_structures": [built-in bookcases, wall shelves, alcove cabinetry],
  "fixed_appliances": [stove, sink, fridge, washing machine, chimney],
  "camera_viewpoint": "short note e.g. 'eye-level corner view'",
  "perspective_notes": "vanishing point, framing, verticals",
  "furniture": [ALWAYS list major pieces first — bed, wardrobe, sofa, table, desk, chair separately with description, color, material, condition, id, pos, bounds],
  "flooring": [element with description, color, material, condition],
  "lighting": [element with description, color, material, condition],
  "decorations": [element if clearly visible],
  "color_palette_observed": ["str"],
  "space_and_layout_notes": "1 concise sentence on arrangement",
  "improvement_areas": ["short bullet"],
  "uncertainties": ["short bullet"]
}
"""


ROOM_STAGE2_SYSTEM_PROMPT = """You are completing Stage 2 of a strict room-preservation audit:
1) Inventory EVERY individual movable furniture item with rich details (description, color, material, condition — NEVER merge two beds, wardrobes, tables, chairs, or nightstands!).
2) Fill flooring, lighting, decorations, color_palette_observed, and improvement_areas if missing.
3) Re-audit EVERY Stage 1 "window_*" opening for BRIGHT MIRROR vs EXTERIOR WINDOW confusion!
   - Check frame style, indoor reflections (lamps/ceiling/chairs/room walls), solid wall continuity around frame, curtains, and outdoor visibility (sky/trees/buildings/mullions/exterior sill).
   - NEVER classify a bright rectangle as a window from brightness alone!
   - Verdict MUST be one of: "exterior_window", "wall_mirror", "glass_panel", or "uncertain".

Return ONLY compact valid JSON (omit null keys, max 10 furniture items):
{
  "furniture": [{"element_id":"bed_1","object_type":"bed","name":"metal bed","description":"Single iron-frame bed with patterned blanket","color":"brown/multicolor","material":"metal","condition":"worn/dusty","position":"left fg","relationship":"next to nightstand_1","approx_size_note":"single","bounds_norm":[0.0,0.4,0.4,0.65],"confidence":"high","is_permanent":false}],
  "flooring": [{"name":"floor","description":"surface description","color":"str","material":"str","condition":"str","confidence":"medium"}],
  "lighting": [{"name":"light","description":"fixture description","color":"str","material":"str","condition":"str","confidence":"medium"}],
  "decorations": [{"name":"decor","description":"short note","color":"str","material":"str","confidence":"medium"}],
  "color_palette_observed": ["str"],
  "improvement_areas": ["short bullet"],
  "window_audit": [{"element_id":"window_1","verdict":"exterior_window|wall_mirror|glass_panel|uncertain","reason":"short visual evidence"}],
  "space_and_layout_notes": "1 concise sentence",
  "uncertainties": ["short bullet"]
}
"""


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    """Extract and parse a JSON object from model output (tolerating code fences)."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, flags=re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("Model response did not contain a valid JSON object.")
        parsed = json.loads(cleaned[start : end + 1])

    if not isinstance(parsed, dict):
        raise ValueError("Expected JSON object at root level.")
    return parsed


def _extract_provider_error_summary(exc: APIError) -> tuple[Optional[int], Optional[str], str]:
    """Safely extract HTTP status, provider error code, and message without exposing secrets."""
    status_code = getattr(exc, "status_code", None)
    body = getattr(exc, "body", None)
    err_code = None
    err_msg = str(exc)
    if isinstance(body, dict):
        err_obj = body.get("error") if isinstance(body.get("error"), dict) else body
        err_code = err_obj.get("code") or err_obj.get("type")
        if err_obj.get("message"):
            err_msg = str(err_obj["message"])
    return status_code, err_code, err_msg[:500]


def _extract_retry_after_seconds(exc: APIError) -> Optional[float]:
    """Read retry delay from HTTP Retry-After header or Groq error message text."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) if response is not None else None
    if headers:
        raw_header = headers.get("retry-after") or headers.get("Retry-After")
        if raw_header:
            try:
                val = float(str(raw_header).strip())
                if val > 0:
                    return val
            except ValueError:
                pass
    _, _, err_msg = _extract_provider_error_summary(exc)
    match = re.search(r"try again in\s+(\d+(?:\.\d+)?)\s*(ms|s|m)\b", err_msg, flags=re.IGNORECASE)
    if match:
        amount = float(match.group(1))
        unit = match.group(2).lower()
        if unit == "ms":
            return amount / 1000.0
        if unit == "m":
            return amount * 60.0
        return amount
    return None


class GroqVisionService:
    """Service wrapping Groq's multimodal vision endpoint."""

    def __init__(self) -> None:
        self._rate_limited_until: float = 0.0

    def _cooldown_remaining_seconds(self) -> int:
        remaining = self._rate_limited_until - time.monotonic()
        return int(round(remaining)) if remaining > 0 else 0

    def _record_rate_limit(self, retry_after: Optional[float]) -> int:
        cooldown = min(max(retry_after if retry_after is not None else 30.0, 5.0), 120.0)
        self._rate_limited_until = time.monotonic() + cooldown
        return int(max(1, round(cooldown)))

    def _get_client(self) -> Groq:
        settings = get_settings()
        if not settings.groq_api_key:
            raise ServiceUnavailableError(
                "Groq Vision is not configured. Set the GROQ_API_KEY environment variable.",
                error_code="GROQ_API_KEY_MISSING",
            )
        _inject_system_truststore()
        return Groq(
            api_key=settings.groq_api_key.strip(),
            timeout=float(settings.groq_timeout_seconds),
        )

    def analyze_room_image(
        self,
        image_path: Path,
        mime_type: str = "image/jpeg",
        additional_context: Optional[str] = None,
        allow_stage2: bool = True,
        skip_on_rate_limit: bool = False,
    ) -> tuple[RoomAnalysisResult, str]:
        """Send an uploaded room image to Groq Vision and return validated structured analysis."""
        settings = get_settings()
        model = settings.groq_vision_model

        cooldown_left = self._cooldown_remaining_seconds()
        if cooldown_left > 0:
            if settings.gemini_api_key:
                logger.info(
                    "Groq Vision in rate-limit cooldown (%ds left); using Gemini Vision fallback (%s).",
                    cooldown_left,
                    settings.gemini_model,
                )
                fallback = self._analyze_with_gemini_fallback(
                    image_path=image_path,
                    mime_type=mime_type,
                    additional_context=additional_context,
                )
                if fallback is not None:
                    return fallback
            if skip_on_rate_limit:
                raise ExternalServiceError(
                    f"Groq Vision rate limit exceeded. Please retry in ~{cooldown_left}s.",
                    status_code=429,
                    error_code="GROQ_RATE_LIMITED",
                    details={"retry_after_seconds": cooldown_left},
                )

        client = self._get_client()
        data_url = image_file_to_data_url(
            image_path,
            mime_type=mime_type,
            max_dimension=1024,
            quality=82,
        )

        user_text = "Analyze this interior room image and return the structured JSON report."
        if additional_context:
            user_text += f" Additional user context: {additional_context.strip()}"

        # Stage 1 reserve leaves room inside Groq's 1,000 OTPM free-tier ceiling for Stage 2!
        stage1_max_tokens = min(int(settings.groq_vision_max_tokens), 600)
        stage2_max_tokens = max(256, min(350, int(settings.groq_vision_max_tokens) - stage1_max_tokens))

        logger.info(
            "Calling Groq Vision Stage 1 model=%s max_tokens=%d for image=%s",
            model,
            stage1_max_tokens,
            image_path.name,
        )
        completion = None
        stage1_start = time.perf_counter()
        for attempt in range(2):
            try:
                completion = client.chat.completions.create(
                    model=model,
                    temperature=0.2,
                    max_tokens=stage1_max_tokens,
                    response_format={"type": "json_object"},
                    messages=[
                        {"role": "system", "content": ROOM_ANALYSIS_SYSTEM_PROMPT},
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": user_text},
                                {"type": "image_url", "image_url": {"url": data_url}},
                            ],
                        },
                    ],
                )
                self._rate_limited_until = 0.0
                usage = getattr(completion, "usage", None)
                record_llm_usage(
                    provider="groq",
                    model=model,
                    operation="room_analysis_stage1",
                    status="success",
                    duration_seconds=time.perf_counter() - stage1_start,
                    prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                    completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
                )
                break
            except AuthenticationError as exc:
                record_llm_usage("groq", model, "room_analysis_stage1", "auth_error", time.perf_counter() - stage1_start)
                status_code, err_code, err_msg = _extract_provider_error_summary(exc)
                logger.error(
                    "Groq Vision authentication failed (status=%s code=%s model=%s): %s",
                    status_code,
                    err_code,
                    model,
                    err_msg,
                )
                raise ExternalServiceError(
                    "Groq API authentication failed. Verify GROQ_API_KEY.",
                    error_code="GROQ_AUTH_FAILED",
                ) from exc
            except RateLimitError as exc:
                status_code, err_code, err_msg = _extract_provider_error_summary(exc)
                retry_after = _extract_retry_after_seconds(exc)
                if attempt == 0 and retry_after is not None and 0 < retry_after <= 5.0:
                    logger.warning(
                        "Groq Vision brief rate limit (retry_after=%.2fs); retrying once...",
                        retry_after,
                    )
                    time.sleep(retry_after + 0.25)
                    continue
                wait_seconds = self._record_rate_limit(retry_after)
                record_llm_usage("groq", model, "room_analysis_stage1", "rate_limited", time.perf_counter() - stage1_start)
                logger.warning(
                    "Groq Vision rate limit hit (status=%s code=%s model=%s retry_after=%s): %s",
                    status_code,
                    err_code,
                    model,
                    retry_after,
                    err_msg,
                )
                if settings.gemini_api_key:
                    logger.info("Attempting approved-stack Gemini Vision fallback (%s)...", settings.gemini_model)
                    fallback = self._analyze_with_gemini_fallback(
                        image_path=image_path,
                        mime_type=mime_type,
                        additional_context=additional_context,
                    )
                    if fallback is not None:
                        return fallback
                raise ExternalServiceError(
                    f"Groq Vision rate limit exceeded. Please retry in ~{wait_seconds}s.",
                    status_code=429,
                    error_code="GROQ_RATE_LIMITED",
                    details={"retry_after_seconds": wait_seconds},
                ) from exc
            except GroqNotFoundError as exc:
                record_llm_usage("groq", model, "room_analysis_stage1", "model_not_found", time.perf_counter() - stage1_start)
                status_code, err_code, err_msg = _extract_provider_error_summary(exc)
                logger.error(
                    "Groq Vision model not found or inaccessible (status=%s code=%s model=%s): %s",
                    status_code,
                    err_code,
                    model,
                    err_msg,
                )
                raise ExternalServiceError(
                    f"Configured Groq Vision model '{model}' was not found or is inaccessible.",
                    error_code="GROQ_MODEL_NOT_FOUND",
                ) from exc
            except GroqBadRequestError as exc:
                record_llm_usage("groq", model, "room_analysis_stage1", "bad_request", time.perf_counter() - stage1_start)
                status_code, err_code, err_msg = _extract_provider_error_summary(exc)
                logger.error(
                    "Groq Vision bad request (status=%s code=%s model=%s): %s",
                    status_code,
                    err_code,
                    model,
                    err_msg,
                )
                raise ExternalServiceError(
                    "Groq Vision rejected the request. Check image format and model configuration.",
                    error_code="GROQ_BAD_REQUEST",
                ) from exc
            except (APITimeoutError, APIConnectionError) as exc:
                record_llm_usage("groq", model, "room_analysis_stage1", "connection_error", time.perf_counter() - stage1_start)
                logger.error("Groq Vision connectivity error (model=%s type=%s): %s", model, type(exc).__name__, exc)
                raise ExternalServiceError(
                    "Unable to reach Groq Vision API. Please try again later.",
                    error_code="GROQ_CONNECTION_ERROR",
                ) from exc
            except APIError as exc:
                record_llm_usage("groq", model, "room_analysis_stage1", "api_error", time.perf_counter() - stage1_start)
                status_code, err_code, err_msg = _extract_provider_error_summary(exc)
                logger.error(
                    "Groq Vision API error (status=%s code=%s model=%s type=%s): %s",
                    status_code,
                    err_code,
                    model,
                    type(exc).__name__,
                    err_msg,
                )
                raise ExternalServiceError(
                    "Groq Vision service returned an error.",
                    error_code="GROQ_API_ERROR",
                ) from exc

        choice0 = completion.choices[0]
        finish_reason = getattr(choice0, "finish_reason", None)
        content = choice0.message.content or ""
        try:
            parsed = _extract_json_object(content)
            # Normalize room classification BEFORE strict Literal validation so free-text never crashes parse
            raw_canon = parsed.get("room_type_canonical")
            raw_est = parsed.get("room_type_estimate")
            canon_val, recognized = classify_canonical_room_type(
                str(raw_canon) if raw_canon is not None else str(raw_est or "")
            )
            if not recognized and raw_est:
                canon_val, recognized = classify_canonical_room_type(str(raw_est))
            parsed["room_type_canonical"] = canon_val

            raw_conf = parsed.get("room_type_confidence")
            try:
                conf_val = max(0.0, min(1.0, float(raw_conf))) if raw_conf is not None else (0.75 if recognized else 0.35)
            except (TypeError, ValueError):
                conf_val = 0.75 if recognized else 0.35
            parsed["room_type_confidence"] = round(conf_val, 2)
            parsed["needs_room_confirmation"] = bool(
                canon_val in ("other", "unknown") or conf_val < ROOM_CONFIRMATION_CONFIDENCE_THRESHOLD
            )

            analysis = RoomAnalysisResult.model_validate(parsed)
            assign_stable_element_ids(analysis)
        except (ValueError, ValidationError) as exc:
            logger.error("Failed to validate Groq Vision JSON response: %s", exc)
            raise ExternalServiceError(
                "Groq Vision returned an invalid structured response.",
                error_code="GROQ_INVALID_RESPONSE",
            ) from exc

        # Compact Stage 2: fires ONLY when furniture was truncated/omitted OR any window needs bright-mirror verification.
        windows_need_audit = any(not has_clear_exterior_evidence(w) for w in analysis.windows)
        needs_stage2 = (
            finish_reason == "length"
            or (
                len(analysis.furniture) == 0
                and (
                    analysis.room_type_canonical != "unknown"
                    or len(analysis.built_in_structures) > 0
                    or len(analysis.walls) > 0
                )
            )
            or windows_need_audit
        )
        if allow_stage2 and needs_stage2:
            self._run_stage2_inventory_and_mirror_audit(
                client=client,
                model=model,
                data_url=data_url,
                analysis=analysis,
                max_tokens=stage2_max_tokens,
            )
            assign_stable_element_ids(analysis)

        # Deterministic post-check for any remaining ambiguous bright openings
        for warn in audit_ambiguous_windows(analysis):
            if warn not in analysis.uncertainties:
                analysis.uncertainties.append(warn)
        analysis.furniture_counts = compute_furniture_counts(analysis)
        return analysis, model

    def _run_stage2_inventory_and_mirror_audit(
        self,
        client: Groq,
        model: str,
        data_url: str,
        analysis: RoomAnalysisResult,
        max_tokens: int,
    ) -> None:
        """Compact Stage 2 recovering omitted furniture and disambiguating bright mirrors vs windows."""
        id_summary = {
            "room_type": analysis.room_type_canonical,
            "walls": [w.element_id for w in analysis.walls],
            "doors": [d.element_id for d in analysis.doors],
            "windows": [
                {"id": w.element_id, "name": w.name, "pos": w.position, "bounds": w.bounds_norm.model_dump() if w.bounds_norm else None}
                for w in analysis.windows
            ],
            "mirrors": [m.element_id for m in analysis.mirrors],
            "built_ins": [b.element_id for b in analysis.built_in_structures],
        }
        user_msg = (
            f"Stage 1 architecture IDs (keep consistent): {json.dumps(id_summary)}. "
            "List EVERY movable furniture item separately (do NOT omit desks, chairs, beds, wardrobes, tables, TVs) "
            "and verify whether each Stage 1 window_* is truly an exterior window or a wall mirror/glass panel/uncertain."
        )
        stage2_start = time.perf_counter()
        try:
            logger.info("Calling Groq Vision Stage 2 (furniture + mirror audit) max_tokens=%d", max_tokens)
            s2 = client.chat.completions.create(
                model=model,
                temperature=0.1,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": ROOM_STAGE2_SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": user_msg},
                            {"type": "image_url", "image_url": {"url": data_url}},
                        ],
                    },
                ],
            )
            s2_usage = getattr(s2, "usage", None)
            record_llm_usage(
                provider="groq",
                model=model,
                operation="room_analysis_stage2",
                status="success",
                duration_seconds=time.perf_counter() - stage2_start,
                prompt_tokens=getattr(s2_usage, "prompt_tokens", 0) or 0,
                completion_tokens=getattr(s2_usage, "completion_tokens", 0) or 0,
            )
            s2_raw = _extract_json_object(s2.choices[0].message.content or "{}")
        except RateLimitError as exc:
            record_llm_usage("groq", model, "room_analysis_stage2", "rate_limited", time.perf_counter() - stage2_start)
            self._record_rate_limit(_extract_retry_after_seconds(exc))
            logger.warning("Groq Vision Stage 2 deferred (OTPM rate limit); preserving Stage 1 result.")
            analysis.uncertainties.append("Stage 2 furniture/mirror audit deferred (Groq OTPM rate limit).")
            return
        except Exception as exc:
            record_llm_usage("groq", model, "room_analysis_stage2", "error", time.perf_counter() - stage2_start)
            logger.warning("Groq Vision Stage 2 skipped safely (%s); preserving Stage 1 result.", type(exc).__name__)
            return

        # Merge recovered furniture ONLY if Stage 1 had none or Stage 2 found strictly more items
        s2_furn_raw = s2_raw.get("furniture")
        if isinstance(s2_furn_raw, list) and s2_furn_raw:
            parsed_furn: list[DetectedElement] = []
            for item in s2_furn_raw[:10]:
                if isinstance(item, dict) and item.get("name"):
                    try:
                        parsed_furn.append(DetectedElement.model_validate(item))
                    except ValidationError:
                        continue
            if len(parsed_furn) > len(analysis.furniture):
                analysis.furniture = parsed_furn

        # Apply strict bright-mirror vs window corrections
        audits = s2_raw.get("window_audit")
        if isinstance(audits, list) and audits and analysis.windows:
            verdict_by_id = {
                str(a.get("element_id") or "").strip().lower(): a
                for a in audits
                if isinstance(a, dict) and a.get("element_id")
            }
            kept_windows: list[DetectedElement] = []
            for w in analysis.windows:
                wid = (w.element_id or "").strip().lower()
                audit = verdict_by_id.get(wid)
                if not audit:
                    kept_windows.append(w)
                    continue
                verdict = str(audit.get("verdict") or "").strip().lower()
                reason = str(audit.get("reason") or "").strip()
                if verdict == "wall_mirror":
                    w.object_type = "mirror"
                    w.description = reason or "Reclassified from bright reflection/frame audit"
                    w.exterior_evidence = None
                    w.element_id = None  # assign_stable_element_ids gives mirror_N
                    analysis.mirrors.append(w)
                    analysis.uncertainties.append(f"Reclassified {wid} from window to wall mirror ({reason or 'mirror cues'}).")
                elif verdict == "glass_panel":
                    w.object_type = "glass_panel"
                    w.description = reason or "Interior glass panel"
                    w.element_id = None
                    analysis.glass_panels.append(w)
                elif verdict == "uncertain":
                    w.confidence = "low"
                    w.exterior_evidence = f"uncertain: {reason}" if reason else "uncertain"
                    kept_windows.append(w)
                else:
                    if reason and not w.exterior_evidence:
                        w.exterior_evidence = reason
                    kept_windows.append(w)
            analysis.windows = kept_windows

        if not analysis.space_and_layout_notes and isinstance(s2_raw.get("space_and_layout_notes"), str):
            analysis.space_and_layout_notes = s2_raw["space_and_layout_notes"].strip()
        for list_field in ("flooring", "lighting", "decorations"):
            if not getattr(analysis, list_field) and isinstance(s2_raw.get(list_field), list):
                parsed_list: list[DetectedElement] = []
                for item in s2_raw[list_field][:6]:
                    if isinstance(item, dict) and item.get("name"):
                        try:
                            parsed_list.append(DetectedElement.model_validate(item))
                        except ValidationError:
                            continue
                if parsed_list:
                    setattr(analysis, list_field, parsed_list)
        if not analysis.color_palette_observed and isinstance(s2_raw.get("color_palette_observed"), list):
            analysis.color_palette_observed = [str(c).strip() for c in s2_raw["color_palette_observed"][:8] if str(c).strip()]
        if not analysis.improvement_areas and isinstance(s2_raw.get("improvement_areas"), list):
            analysis.improvement_areas = [str(a).strip() for a in s2_raw["improvement_areas"][:6] if str(a).strip()]
        if isinstance(s2_raw.get("uncertainties"), list):
            for u in s2_raw["uncertainties"][:4]:
                if isinstance(u, str) and u.strip() and u.strip() not in analysis.uncertainties:
                    analysis.uncertainties.append(u.strip())

    def _analyze_with_gemini_fallback(
        self,
        image_path: Path,
        mime_type: str = "image/jpeg",
        additional_context: Optional[str] = None,
    ) -> Optional[tuple[RoomAnalysisResult, str]]:
        """Fallback to existing approved-stack Gemini Vision when Groq hits free-tier 429 limits."""
        settings = get_settings()
        if not settings.gemini_api_key:
            return None
        try:
            from google import genai
            from google.genai import types

            _inject_system_truststore()
            client = genai.Client(api_key=settings.gemini_api_key.strip())
            img_bytes = image_path.read_bytes()
            full_prompt = (
                f"{ROOM_ANALYSIS_SYSTEM_PROMPT}\n\n"
                "CRITICAL EXTRACTION RULES (no token squeeze — include ALL visible elements!):\n"
                "1. List EVERY individual movable furniture item separately (NEVER omit wardrobes, beds, desks, chairs, sofas, tables, nightstands, TVs, trunks!).\n"
                "2. BRIGHT MIRROR vs WINDOW: Wall mirrors have flat/decorative frames, sit flush on solid interior walls, or show indoor reflections (lamps, ceiling, chairs, opposite wall). Put them in 'mirrors', NEVER in 'windows'! Only classify 'windows' when clear exterior proof exists (sky, trees, buildings, exterior sill, mullions, blinds/curtains) and fill 'exterior_evidence'.\n"
                "3. Keep dark doorways/openings in 'doors' (NEVER refrigerators/cabinets).\n"
                "4. List ALL built-in bookshelves/wall cabinets in 'built_in_structures' and fixed stove/sink/fridge/washer in 'fixed_appliances'.\n"
                "5. Supply normalized bounds_norm [x_min,y_min,x_max,y_max] in [0.0,1.0] ONLY where edges are clearly visible.\n"
                "6. Do NOT invent missing doors or windows; return [] when absent.\n"
                "7. RICH DETAILS REQUIRED (like the original detailed Vision report): for EVERY furniture, wall, window, door, flooring, lighting, and decoration item, populate description, color, material, and condition honestly, plus overall_summary, color_palette_observed, space_and_layout_notes, improvement_areas, and uncertainties.\n"
            )
            if additional_context:
                full_prompt += f"Additional context: {additional_context.strip()}\n"

            gem_start = time.perf_counter()
            resp = client.models.generate_content(
                model=settings.gemini_model,
                contents=[
                    types.Part.from_bytes(data=img_bytes, mime_type=mime_type or "image/jpeg"),
                    full_prompt,
                ],
                config=types.GenerateContentConfig(
                    temperature=0.1,
                    max_output_tokens=3072,
                    response_mime_type="application/json",
                ),
            )
            gem_usage = getattr(resp, "usage_metadata", None)
            record_llm_usage(
                provider="gemini",
                model=settings.gemini_model,
                operation="room_analysis_fallback",
                status="success",
                duration_seconds=time.perf_counter() - gem_start,
                prompt_tokens=getattr(gem_usage, "prompt_token_count", 0) or 0,
                completion_tokens=getattr(gem_usage, "candidates_token_count", 0) or 0,
            )
            parsed = _extract_json_object(resp.text or "")
            raw_canon = parsed.get("room_type_canonical")
            raw_est = parsed.get("room_type_estimate")
            canon_val, recognized = classify_canonical_room_type(
                str(raw_canon) if raw_canon is not None else str(raw_est or "")
            )
            if not recognized and raw_est:
                canon_val, recognized = classify_canonical_room_type(str(raw_est))
            parsed["room_type_canonical"] = canon_val

            raw_conf = parsed.get("room_type_confidence")
            try:
                conf_val = max(0.0, min(1.0, float(raw_conf))) if raw_conf is not None else (0.75 if recognized else 0.35)
            except (TypeError, ValueError):
                conf_val = 0.75 if recognized else 0.35
            parsed["room_type_confidence"] = round(conf_val, 2)
            parsed["needs_room_confirmation"] = bool(
                canon_val in ("other", "unknown") or conf_val < ROOM_CONFIRMATION_CONFIDENCE_THRESHOLD
            )

            analysis = RoomAnalysisResult.model_validate(parsed)
            assign_stable_element_ids(analysis)
            for warn in audit_ambiguous_windows(analysis):
                if warn not in analysis.uncertainties:
                    analysis.uncertainties.append(warn)
            analysis.furniture_counts = compute_furniture_counts(analysis)
            return analysis, f"gemini:{settings.gemini_model}"
        except Exception as exc:
            logger.warning("Gemini Vision fallback failed gracefully (%s): %s", type(exc).__name__, str(exc)[:200])
            return None


groq_vision_service = GroqVisionService()
