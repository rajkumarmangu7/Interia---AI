"""Groq Vision API integration for structured interior room analysis."""

import json
import re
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
from app.schemas.analysis_schema import RoomAnalysisResult
from app.utils.exceptions import ExternalServiceError, ServiceUnavailableError
from app.utils.file_handler import image_file_to_data_url
from app.utils.logger import get_logger

logger = get_logger(__name__)

ROOM_ANALYSIS_SYSTEM_PROMPT = """You are an expert interior designer and architectural vision analyst.
Analyze the room photo and return ONLY compact, valid JSON matching this schema.

Honesty rules:
- Report only visible elements.
- If unclear/obscured, set confidence="uncertain" or "low" and list in "uncertainties".
- Do NOT fabricate measurements, brands, or hidden items.
- Keep descriptions concise (1 short phrase each) so JSON fits cleanly within token limits.

Required JSON schema:
{
  "room_type_estimate": "string",
  "overall_summary": "1-2 concise sentences",
  "furniture": [{"name": "string", "description": "string|null", "color": "string|null", "material": "string|null", "condition": "string|null", "confidence": "high|medium|low|uncertain"}],
  "flooring": [{"name": "string", "description": "string|null", "color": "string|null", "material": "string|null", "condition": "string|null", "confidence": "high|medium|low|uncertain"}],
  "walls": [{"name": "string", "description": "string|null", "color": "string|null", "material": "string|null", "condition": "string|null", "confidence": "high|medium|low|uncertain"}],
  "doors": [{"name": "string", "description": "string|null", "color": "string|null", "material": "string|null", "condition": "string|null", "confidence": "high|medium|low|uncertain"}],
  "windows": [{"name": "string", "description": "string|null", "color": "string|null", "material": "string|null", "condition": "string|null", "confidence": "high|medium|low|uncertain"}],
  "lighting": [{"name": "string", "description": "string|null", "color": "string|null", "material": "string|null", "condition": "string|null", "confidence": "high|medium|low|uncertain"}],
  "decorations": [{"name": "string", "description": "string|null", "color": "string|null", "material": "string|null", "condition": "string|null", "confidence": "high|medium|low|uncertain"}],
  "color_palette_observed": ["string"],
  "space_and_layout_notes": "1 concise sentence",
  "improvement_areas": ["short bullet"],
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


def _inject_system_truststore() -> None:
    """Use OS root CA certificates (e.g., Windows) without disabling TLS verification."""
    try:
        import truststore

        truststore.inject_into_ssl()
    except Exception:
        pass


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


class GroqVisionService:
    """Service wrapping Groq's multimodal vision endpoint."""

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
    ) -> tuple[RoomAnalysisResult, str]:
        """Send an uploaded room image to Groq Vision and return validated structured analysis."""
        settings = get_settings()
        client = self._get_client()
        model = settings.groq_vision_model
        data_url = image_file_to_data_url(image_path, mime_type=mime_type)

        user_text = "Analyze this interior room image and return the structured JSON report."
        if additional_context:
            user_text += f" Additional user context: {additional_context.strip()}"

        logger.info("Calling Groq Vision model=%s for image=%s", model, image_path.name)
        try:
            completion = client.chat.completions.create(
                model=model,
                temperature=0.2,
                max_tokens=settings.groq_vision_max_tokens,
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
        except AuthenticationError as exc:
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
            logger.warning(
                "Groq Vision rate limit hit (status=%s code=%s model=%s): %s",
                status_code,
                err_code,
                model,
                err_msg,
            )
            raise ExternalServiceError(
                "Groq Vision rate limit exceeded. Please retry shortly.",
                status_code=429,
                error_code="GROQ_RATE_LIMITED",
            ) from exc
        except GroqNotFoundError as exc:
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
            logger.error("Groq Vision connectivity error (model=%s type=%s): %s", model, type(exc).__name__, exc)
            raise ExternalServiceError(
                "Unable to reach Groq Vision API. Please try again later.",
                error_code="GROQ_CONNECTION_ERROR",
            ) from exc
        except APIError as exc:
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

        content = completion.choices[0].message.content or ""
        try:
            parsed = _extract_json_object(content)
            analysis = RoomAnalysisResult.model_validate(parsed)
        except (ValueError, ValidationError) as exc:
            logger.error("Failed to validate Groq Vision JSON response: %s", exc)
            raise ExternalServiceError(
                "Groq Vision returned an invalid structured response.",
                error_code="GROQ_INVALID_RESPONSE",
            ) from exc

        return analysis, model


groq_vision_service = GroqVisionService()
