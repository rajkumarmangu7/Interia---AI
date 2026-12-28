"""Groq LLM integration for structured interior design recommendations."""

import json
import re
import time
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
from app.schemas.budget_schema import BudgetEvaluationResult
from app.schemas.recommendation_schema import (
    DesignRecommendationsResult,
    RecommendationRequest,
)
from app.services.cost_estimation_service import (
    build_budget_prompt_constraints,
    estimate_renovation_budget,
    parse_budget_inr,
)
from app.services.gemini_pricing_service import gemini_pricing_service
from app.services.product_catalog_service import get_verified_products_by_category
from app.utils.exceptions import ExternalServiceError, ServiceUnavailableError
from app.utils.logger import get_logger
from app.utils.metrics import record_llm_usage
from app.utils.tls import inject_system_truststore

logger = get_logger(__name__)

RECOMMENDATION_SYSTEM_PROMPT = """You are a senior Indian interior designer specializing in realistic, budget-based room renovations.
Using the user's MANUALLY entered room dimensions, floor area, wall area, INR renovation budget, budget tier, cost-estimation breakdown, style, colour preferences, furniture preferences, and vision analysis, produce practical, cohesive, budget-compliant interior design recommendations.

Mandatory budget & sizing rules:
- Size and place every furniture piece to fit the manually entered room dimensions comfortably with clear walkways.
- Prioritize affordable, practical Indian-market materials when the budget is limited (emulsion/distemper paint, laminate/engineered wood, LED panels, cotton/linen curtains, woven rugs).
- Cover bed/sofa/furniture, wardrobes/storage, flooring, wall paint/treatments, ceiling treatment, lighting, curtains/furnishings, and minimal decor.
- Explicitly avoid expensive materials (Italian marble, solid teak veneer, ornate false ceilings, designer chandeliers) and unnecessary furniture on ultra_budget or economy tiers.
- Preserve the visible room architecture (walls, doors, windows, ceiling, camera viewpoint) and existing furniture count/positions from Vision analysis unless an item is explicitly excluded by the budget plan.
- When approved catalog products are listed in the prompt (marked [VERIFIED PRODUCT]), use those EXACT product names, brands, and INR prices in your recommendations — do NOT independently suggest unaffordable alternatives.
- Clearly distinguish indicative/estimated items from verified published catalog products.
- If budget_validation_status is 'revised_to_fit' or 'insufficient_budget', clearly prioritize essential items first and suggest phased upgrades.
- All estimated_budget_note values must be realistic approximate INR ranges matching the budget tier (never invent exact supplier quotes or brand URLs).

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


def _build_user_prompt(
    payload: RecommendationRequest,
    budget_inr: Optional[float] = None,
    budget_evaluation: Optional[BudgetEvaluationResult] = None,
) -> str:
    dimensions_str = (
        payload.dimensions.format_summary() if payload.dimensions else "Not specified"
    )
    budget_display = (
        f"Rs. {budget_inr:,.0f} INR" if budget_inr is not None else (payload.budget or "Not specified")
    )
    constraints_str = build_budget_prompt_constraints(
        budget_inr=budget_inr,
        evaluation=budget_evaluation,
        dimensions=payload.dimensions,
    )
    cost_summary = "Not computed (no numeric INR budget or manual dimensions provided)."
    if budget_evaluation is not None:
        lines = []
        for item in budget_evaluation.item_breakdown:
            tag = " [VERIFIED PRODUCT]" if item.is_price_verified else " [INDICATIVE ESTIMATE]"
            meta_parts = []
            if item.brand:
                meta_parts.append(f"brand={item.brand}")
            if item.dimensions:
                meta_parts.append(f"size={item.dimensions}")
            if item.material_and_finish:
                meta_parts.append(f"material={item.material_and_finish}")
            if item.gst_included_in_mrp:
                meta_parts.append("MRP incl. GST")
            meta_str = f" ({', '.join(meta_parts)})" if meta_parts else ""
            lines.append(
                f"- {item.category}: {item.item} (~Rs. {item.estimated_cost_inr:,.0f}){tag}{meta_str}"
                + (" [UPGRADE FROM REMAINING BUDGET]" if item.is_upgrade else "")
            )
        if budget_evaluation.revision_notes:
            lines.append("Revisions applied: " + " | ".join(budget_evaluation.revision_notes))
        if budget_evaluation.upgrade_notes:
            lines.append("Upgrades funded by remaining budget: " + " | ".join(budget_evaluation.upgrade_notes))
        lines.append(
            f"Final Estimated Total: Rs. {budget_evaluation.total_estimated_cost_inr:,.0f} "
            f"(Verified Products: Rs. {budget_evaluation.verified_total_inr:,.0f}, "
            f"Indicative Allowances: Rs. {budget_evaluation.estimated_total_inr:,.0f}, "
            f"Remaining Buffer: Rs. {budget_evaluation.remaining_budget_inr:,.0f}, "
            f"Tier: {budget_evaluation.budget_tier}, Status: {budget_evaluation.budget_validation_status})"
        )
        cost_summary = "\n".join(lines)

    analysis_json = (
        payload.room_analysis.model_dump_json(indent=2, exclude_none=True)
        if payload.room_analysis
        else "No prior room analysis provided."
    )
    inv_summary = "Not available"
    if payload.room_analysis is not None:
        parts = []
        if payload.room_analysis.walls:
            parts.append(f"walls={len(payload.room_analysis.walls)}")
        if payload.room_analysis.doors:
            parts.append(f"doors={len(payload.room_analysis.doors)}")
        if payload.room_analysis.windows:
            parts.append(f"windows={len(payload.room_analysis.windows)}")
        if payload.room_analysis.ceiling:
            parts.append(f"ceiling={len(payload.room_analysis.ceiling)}")
        if payload.room_analysis.camera_viewpoint:
            parts.append(f"viewpoint='{payload.room_analysis.camera_viewpoint}'")
        if payload.room_analysis.furniture_counts:
            cnts = ", ".join(f"{v} {k}(s)" for k, v in sorted(payload.room_analysis.furniture_counts.items()))
            parts.append(f"furniture_counts=[{cnts}]")
        if parts:
            inv_summary = "; ".join(parts)

    return (
        f"Room Type: {payload.room_type}\n"
        f"Manual Dimensions: {dimensions_str}\n"
        f"Desired Design Style: {payload.design_style}\n"
        f"Preferred Colours: {', '.join(payload.preferred_colours) if payload.preferred_colours else 'No preference'}\n"
        f"Furniture Preferences: {', '.join(payload.furniture_preferences) if payload.furniture_preferences else 'No preference'}\n"
        f"Renovation Budget: {budget_display}\n"
        f"Budget Constraints & Material Guidance: {constraints_str or 'Use practical, cost-conscious materials.'}\n"
        f"Additional Instructions: {payload.additional_instructions or 'None'}\n\n"
        f"Detected Architecture & Furniture Counts (preserve unless budget excludes): {inv_summary}\n\n"
        f"Approximate INR Cost Breakdown (stay within these limits):\n{cost_summary}\n\n"
        f"Existing Room Analysis (from vision model):\n{analysis_json}\n\n"
        "Generate the structured budget-compliant interior design recommendations JSON now."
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
        inject_system_truststore()
        return Groq(
            api_key=settings.groq_api_key.strip(),
            timeout=float(settings.groq_timeout_seconds),
        )

    def generate_recommendations(
        self,
        payload: RecommendationRequest,
        db: Any = None,
        user_id: str = "system",
    ) -> tuple[DesignRecommendationsResult, str, Optional[BudgetEvaluationResult], Optional[float]]:
        """Generate and validate structured budget-based interior design recommendations."""
        settings = get_settings()
        client = self._get_client()
        model = settings.groq_llm_model

        resolved_budget_inr = payload.budget_inr
        if resolved_budget_inr is None and payload.budget:
            resolved_budget_inr = parse_budget_inr(payload.budget)

        budget_evaluation: Optional[BudgetEvaluationResult] = None
        if resolved_budget_inr is not None and payload.dimensions is not None:
            researched_map = None
            live_status = "not_requested"
            live_msg = None
            can_retry = False
            if db is not None and payload.location_city:
                researched_map, live_status, live_msg, can_retry = (
                    gemini_pricing_service.resolve_city_prices_automatically(
                        db=db,
                        city=payload.location_city,
                        room_type=payload.room_type,
                        user_id=user_id,
                        auto_research=True,
                        force_retry=False,
                    )
                )
            if db is not None:
                catalog_products = get_verified_products_by_category(db)
                if catalog_products:
                    researched_map = catalog_products
                    if not live_msg:
                        total_prod = sum(len(v) for v in catalog_products.values())
                        live_status = "cached_grounded"
                        live_msg = (
                            f"Using {total_prod} verified product(s) from MongoDB `products` catalog."
                        )
                elif not payload.location_city:
                    live_msg = "Enter a project city to match city-specific and published online prices."
            budget_evaluation = estimate_renovation_budget(
                room_type=payload.room_type,
                dimensions=payload.dimensions,
                budget_inr=resolved_budget_inr,
                include_flooring_replacement=payload.include_flooring_replacement,
                include_wardrobe_or_storage=payload.include_wardrobe_or_storage,
                furniture_preferences=payload.furniture_preferences,
                additional_instructions=payload.additional_instructions,
                use_remaining_budget=payload.use_remaining_budget,
                location_city=payload.location_city,
                researched_prices=researched_map,
                live_verification_status=live_status,
                live_verification_message=live_msg,
                can_retry_verification=can_retry,
            )

        user_prompt = _build_user_prompt(
            payload,
            budget_inr=resolved_budget_inr,
            budget_evaluation=budget_evaluation,
        )

        logger.info(
            "Calling Groq LLM model=%s for room_type='%s' style='%s'",
            model,
            payload.room_type,
            payload.design_style,
        )
        llm_start = time.perf_counter()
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
            record_llm_usage("groq", model, "recommendations", "auth_error", time.perf_counter() - llm_start)
            logger.error("Groq LLM authentication failed: %s", exc)
            raise ExternalServiceError(
                "Groq API authentication failed. Verify GROQ_API_KEY.",
                error_code="GROQ_AUTH_FAILED",
            ) from exc
        except RateLimitError as exc:
            record_llm_usage("groq", model, "recommendations", "rate_limited", time.perf_counter() - llm_start)
            logger.warning("Groq LLM rate limit hit: %s", exc)
            raise ExternalServiceError(
                "Groq LLM rate limit exceeded. Please retry shortly.",
                status_code=429,
                error_code="GROQ_RATE_LIMITED",
            ) from exc
        except GroqNotFoundError as exc:
            record_llm_usage("groq", model, "recommendations", "model_not_found", time.perf_counter() - llm_start)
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
            record_llm_usage("groq", model, "recommendations", "bad_request", time.perf_counter() - llm_start)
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
            record_llm_usage("groq", model, "recommendations", "connection_error", time.perf_counter() - llm_start)
            logger.error("Groq LLM connectivity error (model=%s type=%s): %s", model, type(exc).__name__, exc)
            raise ExternalServiceError(
                "Unable to reach Groq LLM API. Please try again later.",
                error_code="GROQ_CONNECTION_ERROR",
            ) from exc
        except APIError as exc:
            record_llm_usage("groq", model, "recommendations", "api_error", time.perf_counter() - llm_start)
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

        usage = getattr(completion, "usage", None)
        record_llm_usage(
            provider="groq",
            model=model,
            operation="recommendations",
            status="success",
            duration_seconds=time.perf_counter() - llm_start,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
        )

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

        return result, model, budget_evaluation, resolved_budget_inr


groq_llm_service = GroqLLMService()
