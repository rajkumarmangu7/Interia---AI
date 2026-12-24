"""Groq LLM integration for structured interior design recommendations."""

import json
import re
from typing import Any, Dict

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
from app.schemas.recommendation_schema import (
    DesignRecommendationsResult,
    RecommendationRequest,
)
from app.utils.exceptions import ExternalServiceError, ServiceUnavailableError
from app.utils.logger import get_logger

logger = get_logger(__name__)

RECOMMENDATION_SYSTEM_PROMPT = """You are a senior interior designer.
Using the provided room analysis, dimensions, style, preferred colours, furniture preferences, budget, and instructions, produce practical, cohesive, budget-aware interior design recommendations.

Return ONLY valid JSON matching this exact schema (all keys required):
{
  "design_concept_summary": "string",
  "wall_colours": [{"role": "primary|accent|ceiling|trim", "color_name": "string", "hex_code": "#RRGGBB or null", "finish": "string|null", "rationale": "string"}],
  "furniture": [{"item": "string", "suggestion": "string", "placement_or_details": "string|null", "estimated_budget_note": "string|null"}],
  "furniture_placement": ["string"],
  "lighting": [{"item": "string", "suggestion": "string", "placement_or_details": "string|null", "estimated_budget_note": "string|null"}],
  "curtains": [{"item": "string", "suggestion": "string", "placement_or_details": "string|null", "estimated_budget_note": "string|null"}],
  "flooring": [{"item": "string", "suggestion": "string", "placement_or_details": "string|null", "estimated_budget_note": "string|null"}],
  "decorations": [{"item": "string", "suggestion": "string", "placement_or_details": "string|null", "estimated_budget_note": "string|null"}],
  "space_utilization": ["string"],
  "budget_breakdown_notes": "string"
}

Do not mention fake brand URLs or unverified store prices; give realistic approximate budget notes.
"""


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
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


def _build_user_prompt(payload: RecommendationRequest) -> str:
    dimensions_str = "Not specified"
    if payload.dimensions:
        parts = []
        if payload.dimensions.length is not None:
            parts.append(f"length={payload.dimensions.length} {payload.dimensions.unit}")
        if payload.dimensions.width is not None:
            parts.append(f"width={payload.dimensions.width} {payload.dimensions.unit}")
        if payload.dimensions.height is not None:
            parts.append(f"height={payload.dimensions.height} {payload.dimensions.unit}")
        if parts:
            dimensions_str = ", ".join(parts)

    analysis_json = (
        payload.room_analysis.model_dump_json(indent=2)
        if payload.room_analysis
        else "No prior room analysis provided."
    )

    return (
        f"Room Type: {payload.room_type}\n"
        f"Dimensions: {dimensions_str}\n"
        f"Desired Design Style: {payload.design_style}\n"
        f"Preferred Colours: {', '.join(payload.preferred_colours) if payload.preferred_colours else 'No preference'}\n"
        f"Furniture Preferences: {', '.join(payload.furniture_preferences) if payload.furniture_preferences else 'No preference'}\n"
        f"Budget: {payload.budget}\n"
        f"Additional Instructions: {payload.additional_instructions or 'None'}\n\n"
        f"Existing Room Analysis (from vision model):\n{analysis_json}\n\n"
        "Generate the structured interior design recommendations JSON now."
    )


class GroqLLMService:
    """Service wrapping Groq's text LLM endpoint for design recommendations."""

    def _get_client(self) -> Groq:
        settings = get_settings()
        if not settings.groq_api_key:
            raise ServiceUnavailableError(
                "Groq LLM is not configured. Set the GROQ_API_KEY environment variable.",
                error_code="GROQ_API_KEY_MISSING",
            )
        try:
            import truststore

            truststore.inject_into_ssl()
        except Exception:
            pass
        return Groq(
            api_key=settings.groq_api_key.strip(),
            timeout=float(settings.groq_timeout_seconds),
        )

    def generate_recommendations(
        self,
        payload: RecommendationRequest,
    ) -> tuple[DesignRecommendationsResult, str]:
        """Generate and validate structured interior design recommendations."""
        settings = get_settings()
        client = self._get_client()
        model = settings.groq_llm_model
        user_prompt = _build_user_prompt(payload)

        logger.info(
            "Calling Groq LLM model=%s for room_type='%s' style='%s'",
            model,
            payload.room_type,
            payload.design_style,
        )
        try:
            completion = client.chat.completions.create(
                model=model,
                temperature=0.4,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": RECOMMENDATION_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
            )
        except AuthenticationError as exc:
            logger.error("Groq LLM authentication failed: %s", exc)
            raise ExternalServiceError(
                "Groq API authentication failed. Verify GROQ_API_KEY.",
                error_code="GROQ_AUTH_FAILED",
            ) from exc
        except RateLimitError as exc:
            logger.warning("Groq LLM rate limit hit: %s", exc)
            raise ExternalServiceError(
                "Groq LLM rate limit exceeded. Please retry shortly.",
                status_code=429,
                error_code="GROQ_RATE_LIMITED",
            ) from exc
        except GroqNotFoundError as exc:
            logger.error(
                "Groq LLM model not found or inaccessible (status=%s model=%s): %s",
                getattr(exc, "status_code", None),
                model,
                getattr(exc, "body", None) or exc,
            )
            raise ExternalServiceError(
                f"Configured Groq LLM model '{model}' was not found or is inaccessible.",
                error_code="GROQ_MODEL_NOT_FOUND",
            ) from exc
        except GroqBadRequestError as exc:
            logger.error(
                "Groq LLM bad request (status=%s model=%s): %s",
                getattr(exc, "status_code", None),
                model,
                getattr(exc, "body", None) or exc,
            )
            raise ExternalServiceError(
                "Groq LLM rejected the request.",
                error_code="GROQ_BAD_REQUEST",
            ) from exc
        except (APITimeoutError, APIConnectionError) as exc:
            logger.error("Groq LLM connectivity error (model=%s type=%s): %s", model, type(exc).__name__, exc)
            raise ExternalServiceError(
                "Unable to reach Groq LLM API. Please try again later.",
                error_code="GROQ_CONNECTION_ERROR",
            ) from exc
        except APIError as exc:
            logger.error(
                "Groq LLM API error (status=%s model=%s type=%s): %s",
                getattr(exc, "status_code", None),
                model,
                type(exc).__name__,
                getattr(exc, "body", None) or exc,
            )
            raise ExternalServiceError(
                "Groq LLM service returned an error.",
                error_code="GROQ_API_ERROR",
            ) from exc

        content = completion.choices[0].message.content or ""
        try:
            parsed = _extract_json_object(content)
            result = DesignRecommendationsResult.model_validate(parsed)
        except (ValueError, ValidationError) as exc:
            logger.error("Failed to validate Groq LLM JSON response: %s", exc)
            raise ExternalServiceError(
                "Groq LLM returned an invalid structured response.",
                error_code="GROQ_INVALID_RESPONSE",
            ) from exc

        return result, model


groq_llm_service = GroqLLMService()
