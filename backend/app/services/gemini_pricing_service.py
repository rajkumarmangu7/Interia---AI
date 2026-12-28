"""Gemini API service with Google Search grounding for Indian renovation price research.

Safety & honesty rules:
- Reads GEMINI_API_KEY exclusively from backend/.env via Pydantic Settings.
- Never logs, prints, or returns the API key.
- Uses Google's official `google-genai` SDK with Google Search grounding enabled.
- Never invents prices, supplier names, quotation references, or source URLs.
- A returned URL is accepted ONLY when it is a valid http(s) URL confirmed against
  Gemini's `grounding_metadata.grounding_chunks` (exact URL or matching domain).
- Never claims a price is 'verified_supplier_quotation' or 'verified_published_price'
  merely because Gemini returned it. Confirmed grounded results are labeled
  'researched_published_price'; missing or ungrounded items stay 'indicative_estimate'.
"""

import json
import math
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from google import genai
from google.genai import types
from pymongo.database import Database

from app.config.settings import get_settings
from app.database.mongodb import get_pricing_research_collection
from app.schemas.pricing_schema import (
    ALL_RESEARCH_CATEGORIES,
    PriceResearchRequest,
    PriceResearchResponse,
    PriceResearchStatusResponse,
    ResearchCategory,
    ResearchedPriceRecord,
)
from app.utils.exceptions import ExternalServiceError, ServiceUnavailableError
from app.utils.logger import get_logger
from app.utils.metrics import record_llm_usage
from app.utils.tls import inject_system_truststore

logger = get_logger(__name__)

_CATEGORY_LABELS: Dict[str, str] = {
    "furniture": "Sofas and furniture (bed frames, sofas, tables)",
    "wardrobes_and_storage": "Wardrobes and storage (laminate wardrobes, shelves, cabinets)",
    "paint_and_wall_treatments": "Paint and wall treatments (interior emulsion/distemper rate per sqft)",
    "flooring": "Flooring (SPC vinyl, laminate, ceramic/vitrified tiles per sqft)",
    "lighting": "Lighting (LED ceiling panels, battens, pendant/table lamps)",
    "curtains_and_furnishings": "Curtains and furnishings (cotton/linen curtains, rugs, cushions)",
    "decor": "Decor (wall art frames, planters, minimal accessories)",
    "labour_and_installation": "Labour and installation (painting, carpentry, electrical fitting in India)",
    "transport_and_other_expenses": "Transport and other expenses (local delivery, putty/primer sundries)",
}

_MAX_VALID_PRICE_INR = 5_000_000.0


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    cleaned = (raw_text or "").strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, flags=re.IGNORECASE)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("Gemini response did not contain a valid JSON object.")
        parsed = json.loads(cleaned[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("Expected JSON object at root of Gemini response.")
    return parsed


def _normalize_url(url: Optional[str]) -> Optional[str]:
    if not isinstance(url, str):
        return None
    cleaned = url.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return None
    return cleaned


def _domain_of(url: str) -> str:
    host = (urlparse(url).netloc or "").lower()
    return host[4:] if host.startswith("www.") else host


def _is_url_grounded(
    candidate_url: Optional[str],
    grounded_urls: List[str],
    grounded_domains: set[str],
) -> bool:
    if not candidate_url or not grounded_urls:
        return False
    if candidate_url in grounded_urls:
        return True
    cand_domain = _domain_of(candidate_url)
    return bool(cand_domain and cand_domain in grounded_domains)


def _sanitize_price_inr(raw_price: Any) -> Optional[float]:
    if raw_price is None or isinstance(raw_price, bool):
        return None
    if isinstance(raw_price, (int, float)):
        val = float(raw_price)
    elif isinstance(raw_price, str):
        cleaned = raw_price.strip().replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
        m = re.search(r"^\d+(?:\.\d+)?$", cleaned)
        if not m:
            return None
        val = float(m.group(0))
    else:
        return None
    if not math.isfinite(val) or val < 1.0 or val > _MAX_VALID_PRICE_INR:
        return None
    return round(val, 2)


def _extract_grounding_metadata(response: Any) -> Tuple[List[str], List[str]]:
    """Extract (search_queries, grounded_urls) from a google-genai response."""
    queries: List[str] = []
    urls: List[str] = []

    candidates = getattr(response, "candidates", None) or []
    if not candidates:
        return queries, urls

    metadata = getattr(candidates[0], "grounding_metadata", None)
    if not metadata:
        return queries, urls

    raw_queries = getattr(metadata, "web_search_queries", None) or []
    for q in raw_queries:
        if isinstance(q, str) and q.strip() and q.strip() not in queries:
            queries.append(q.strip())

    raw_chunks = getattr(metadata, "grounding_chunks", None) or []
    for chunk in raw_chunks:
        web = getattr(chunk, "web", None)
        uri = _normalize_url(getattr(web, "uri", None)) if web else None
        if uri and uri not in urls:
            urls.append(uri)

    return queries, urls


def _build_research_prompt(request: PriceResearchRequest, date_str: str) -> str:
    cat_lines = "\n".join(
        f"- {cat}: {_CATEGORY_LABELS.get(cat, cat)}" for cat in request.categories
    )
    tier_hint = request.budget_tier.replace("_", " ") if request.budget_tier else "economy to mid-range"
    return (
        f"Research current published Indian market prices (in INR) as of {date_str} "
        f"for a {request.room_type} interior renovation in {request.city}, India "
        f"(focus tier: {tier_hint}).\n\n"
        f"Use Google Search to find actual published prices from reputable Indian retailers, "
        f"manufacturers, paint/flooring brands, or rate cards (for example Asian Paints, Berger, "
        f"IKEA India, Pepperfry, Urban Ladder, Livspace, CPWD/state schedule of rates, etc. ONLY if "
        f"they genuinely appear in your search results).\n\n"
        f"Research these categories:\n{cat_lines}\n\n"
        "STRICT HONESTY RULES:\n"
        "1. NEVER invent prices, supplier names, quotation references, or URLs.\n"
        "2. Only include a source_url if it actually appeared in Google Search results.\n"
        "3. If no reliable published price/source is found for a category, set price_inr, source_name, "
        "and source_url to null and explain briefly in notes.\n"
        "4. Prefer per-sqft unit for painting & flooring, piece for furniture/lighting, set/package for "
        "curtains/decor, job/sqft for labour, and lot/trip for transport.\n\n"
        "Return ONLY a valid JSON object matching this schema:\n"
        "{\n"
        '  "items": [\n'
        "    {\n"
        '      "category": "<one of the requested category keys>",\n'
        '      "item_name": "string",\n'
        '      "specification": "string",\n'
        '      "price_inr": number or null,\n'
        '      "unit": "piece|sqft|metre|litre|set|package|job|lot",\n'
        '      "source_name": "string or null",\n'
        '      "source_url": "https://... or null",\n'
        '      "notes": "string or null"\n'
        "    }\n"
        "  ]\n"
        "}"
    )


def _redact_secret(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "<REDACTED_GEMINI_API_KEY>")
    return text


def _serialize_record_doc(doc: Dict[str, Any]) -> ResearchedPriceRecord:
    return ResearchedPriceRecord(
        id=str(doc["_id"]) if doc.get("_id") is not None else None,
        category=doc["category"],
        item_subtype=doc.get("item_subtype"),
        item_name=doc["item_name"],
        specification=doc.get("specification") or "",
        price_inr=doc.get("price_inr"),
        unit=doc.get("unit") or "piece",
        source_name=doc.get("source_name"),
        source_url=doc.get("source_url"),
        grounded_url_confirmed=bool(doc.get("grounded_url_confirmed", False)),
        location=doc.get("location") or "",
        date_researched=doc.get("date_researched") or "",
        verification_status=doc.get("verification_status") or "indicative_estimate",
        research_model=doc.get("research_model"),
        notes=doc.get("notes"),
        created_at=doc.get("created_at"),
    )


class GeminiPricingService:
    """Google Search-grounded Indian interior renovation price research using google-genai."""

    def get_status(self) -> PriceResearchStatusResponse:
        settings = get_settings()
        configured = bool(settings.gemini_api_key)
        return PriceResearchStatusResponse(
            provider="gemini",
            configured=configured,
            model=settings.gemini_model,
            grounding_enabled=True,
            message=(
                f"Gemini price research ({settings.gemini_model}) with Google Search grounding is configured."
                if configured
                else (
                    "GEMINI_API_KEY is not configured in backend/.env. "
                    "Add GEMINI_API_KEY to enable live Google Search-grounded renovation price research. "
                    "Until then, the estimator continues using clearly labeled indicative estimates."
                )
            ),
        )

    def _get_client(self) -> genai.Client:
        settings = get_settings()
        if not settings.gemini_api_key:
            raise ServiceUnavailableError(
                "Gemini price research is not configured. Add GEMINI_API_KEY to backend/.env.",
                error_code="GEMINI_API_KEY_MISSING",
            )
        inject_system_truststore()
        return genai.Client(api_key=settings.gemini_api_key.strip())

    def research_prices(
        self,
        request: PriceResearchRequest,
        user_id: str,
        db: Optional[Database] = None,
    ) -> PriceResearchResponse:
        """Query Gemini with Google Search grounding, validate sources, and persist in Atlas."""
        settings = get_settings()
        client = self._get_client()
        model = settings.gemini_model
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        now_dt = datetime.now(timezone.utc)
        city_clean = request.city.strip()
        city_norm = city_clean.lower()

        prompt = _build_research_prompt(request, date_str)
        config = types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
            temperature=0.1,
        )

        logger.info(
            "Running Gemini grounded price research (model=%s city='%s' categories=%d)",
            model,
            city_clean,
            len(request.categories),
        )
        gem_start = time.perf_counter()
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=config,
            )
        except Exception as exc:
            err_msg = _redact_secret(str(exc), settings.gemini_api_key)
            err_lower = err_msg.lower()
            status_label = "error"
            if "api key" in err_lower or "unauthenticated" in err_lower or "401" in err_lower or "403" in err_lower:
                status_label = "auth_error"
            elif "429" in err_lower or "quota" in err_lower or "resource_exhausted" in err_lower:
                status_label = "rate_limited"
            record_llm_usage("gemini", model, "pricing_research", status_label, time.perf_counter() - gem_start)
            logger.error("Gemini API error (model=%s type=%s): %s", model, type(exc).__name__, err_msg[:400])
            if status_label == "auth_error":
                raise ExternalServiceError(
                    "Gemini API authentication failed. Verify GEMINI_API_KEY in backend/.env.",
                    error_code="GEMINI_AUTH_FAILED",
                ) from exc
            if status_label == "rate_limited":
                raise ExternalServiceError(
                    "Gemini API quota or rate limit exceeded. Please retry later.",
                    status_code=429,
                    error_code="GEMINI_RATE_LIMITED",
                ) from exc
            raise ExternalServiceError(
                "Gemini price research service returned an error.",
                error_code="GEMINI_API_ERROR",
            ) from exc

        gem_usage = getattr(response, "usage_metadata", None)
        record_llm_usage(
            provider="gemini",
            model=model,
            operation="pricing_research",
            status="success",
            duration_seconds=time.perf_counter() - gem_start,
            prompt_tokens=getattr(gem_usage, "prompt_token_count", 0) or 0,
            completion_tokens=getattr(gem_usage, "candidates_token_count", 0) or 0,
        )

        raw_text = getattr(response, "text", None) or ""
        try:
            parsed = _extract_json_object(raw_text)
        except ValueError as exc:
            logger.error("Failed to parse Gemini price research JSON: %s", exc)
            raise ExternalServiceError(
                "Gemini returned an unparseable pricing research response.",
                error_code="GEMINI_INVALID_RESPONSE",
            ) from exc

        raw_items = parsed.get("items")
        if not isinstance(raw_items, list):
            raise ExternalServiceError(
                "Gemini response missing 'items' list.",
                error_code="GEMINI_INVALID_RESPONSE",
            )

        search_queries, grounded_urls = _extract_grounding_metadata(response)
        grounded_domains = {_domain_of(u) for u in grounded_urls if _domain_of(u)}
        allowed_cats = set(ALL_RESEARCH_CATEGORIES)

        records: List[ResearchedPriceRecord] = []
        docs_to_insert: List[Dict[str, Any]] = []
        grounded_count = 0
        ungrounded_count = 0

        for entry in raw_items:
            if not isinstance(entry, dict):
                continue
            cat = str(entry.get("category") or "").strip().lower()
            if cat not in allowed_cats:
                continue
            item_name = str(entry.get("item_name") or "").strip()[:160]
            if not item_name:
                continue

            spec = str(entry.get("specification") or "").strip()[:400]
            unit = str(entry.get("unit") or "piece").strip().lower()[:30] or "piece"
            price_inr = _sanitize_price_inr(entry.get("price_inr"))
            source_name = str(entry.get("source_name") or "").strip()[:160] or None
            candidate_url = _normalize_url(entry.get("source_url"))
            notes = str(entry.get("notes") or "").strip()[:400] or None

            url_confirmed = _is_url_grounded(candidate_url, grounded_urls, grounded_domains)
            if not url_confirmed:
                # Never persist an ungrounded or invented URL
                candidate_url = None

            # Distinguish published online price from supplier quotations (never claim verified quotation!)
            if price_inr is not None and url_confirmed and source_name:
                status_val = "published_online_price"
                grounded_count += 1
            else:
                status_val = "indicative_estimate"
                ungrounded_count += 1
                if not notes and not url_confirmed:
                    notes = "No confirmed Google Search grounding URL returned; retained as indicative estimate."

            doc: Dict[str, Any] = {
                "city": city_clean,
                "city_normalized": city_norm,
                "category": cat,
                "item_name": item_name,
                "specification": spec,
                "price_inr": price_inr,
                "unit": unit,
                "source_name": source_name,
                "source_url": candidate_url,
                "grounded_url_confirmed": url_confirmed,
                "location": f"{city_clean}, India",
                "date_researched": date_str,
                "verification_status": status_val,
                "research_model": model,
                "search_queries": search_queries[:10],
                "notes": notes,
                "created_by_user_id": user_id,
                "created_at": now_dt,
            }
            docs_to_insert.append(doc)

        if db is not None and docs_to_insert:
            coll = get_pricing_research_collection(db)
            for doc in docs_to_insert:
                res = coll.insert_one(doc)
                doc["_id"] = res.inserted_id
                records.append(_serialize_record_doc(doc))
        else:
            records = [_serialize_record_doc(doc) for doc in docs_to_insert]

        return PriceResearchResponse(
            city=city_clean,
            model=model,
            date_researched=date_str,
            total_records=len(records),
            grounded_records=grounded_count,
            ungrounded_or_incomplete=ungrounded_count,
            search_queries=search_queries,
            grounding_sources=grounded_urls[:20],
            records=records,
        )

    def get_city_records(
        self,
        db: Database,
        city: str,
        limit: int = 50,
    ) -> List[ResearchedPriceRecord]:
        """Retrieve latest stored pricing research records for a city from Atlas."""
        city_norm = (city or "").strip().lower()
        if not city_norm:
            return []
        coll = get_pricing_research_collection(db)
        cursor = (
            coll.find({"city_normalized": city_norm})
            .sort("created_at", -1)
            .limit(max(1, min(100, limit)))
        )
        return [_serialize_record_doc(doc) for doc in cursor]

    def get_latest_grounded_by_category(
        self,
        db: Optional[Database],
        city: Optional[str],
    ) -> Dict[str, ResearchedPriceRecord]:
        """Return newest grounded record per research category."""
        grouped = self.get_grounded_candidates_by_category(db, city)
        return {cat: recs[0] for cat, recs in grouped.items() if recs}

    def get_grounded_candidates_by_category(
        self,
        db: Optional[Database],
        city: Optional[str],
    ) -> Dict[str, List[ResearchedPriceRecord]]:
        """Return deduplicated grounded records per category for subtype + tier-band matching."""
        if db is None or not city or not city.strip():
            return {}
        coll = get_pricing_research_collection(db)
        city_norm = city.strip().lower()
        cursor = coll.find(
            {
                "city_normalized": city_norm,
                "grounded_url_confirmed": True,
                "price_inr": {"$gt": 0},
            }
        ).sort("created_at", -1).limit(200)

        grouped: Dict[str, List[ResearchedPriceRecord]] = {}
        seen_keys: set[tuple[str, str]] = set()
        for doc in cursor:
            cat = doc.get("category")
            url = str(doc.get("source_url") or "").strip()
            if not cat or not url:
                continue
            dedupe = (cat, url)
            if dedupe in seen_keys:
                continue
            seen_keys.add(dedupe)
            grouped.setdefault(cat, []).append(_serialize_record_doc(doc))
        return grouped

    _grounding_cooldown_until: float = 0.0
    _COOLDOWN_SECONDS: int = 300

    def resolve_city_prices_automatically(
        self,
        *,
        db: Optional[Database],
        city: Optional[str],
        room_type: str,
        user_id: str,
        auto_research: bool = True,
        force_retry: bool = False,
    ) -> Tuple[Dict[str, ResearchedPriceRecord], str, Optional[str], bool]:
        """Automatically retrieve cached or live grounded published prices for a city.

        Never fails the budget flow on quota errors or missing keys, and never uses
        ungrounded Gemini guesses. Returns:
        (grounded_by_category, live_verification_status, live_verification_message, can_retry).
        """
        city_clean = (city or "").strip()
        if not city_clean:
            return (
                {},
                "not_requested",
                "Enter a project city to enable automatic published-price lookup.",
                False,
            )

        # 1. Reuse fresh grounded records stored in MongoDB Atlas first (zero extra quota use!)
        cached_grouped = self.get_grounded_candidates_by_category(db, city_clean)
        if cached_grouped and not force_retry:
            total_cached = sum(len(v) for v in cached_grouped.values())
            return (
                cached_grouped,
                "cached_grounded",
                (
                    f"Using {total_cached} validated published online price listing(s) across "
                    f"{len(cached_grouped)} category(ies) for {city_clean}. "
                    "Items are matched strictly by room subtype & budget band; unmatched items keep indicative estimates."
                ),
                True,
            )

        cached = cached_grouped

        if not auto_research:
            return (
                cached,
                "cached_grounded" if cached else "not_requested",
                None if cached else "Live source verification was skipped; showing indicative estimates.",
                True,
            )

        # 2. Check GEMINI_API_KEY configuration (NEVER discard already-validated Atlas cache!)
        settings = get_settings()
        if not settings.gemini_api_key:
            if cached:
                total_cached = sum(len(v) for v in cached.values())
                return (
                    cached,
                    "cached_grounded",
                    (
                        f"Using {total_cached} validated published online price listing(s) from MongoDB Atlas "
                        f"across {len(cached)} category(ies) for {city_clean} (GEMINI_API_KEY is not configured "
                        "for live re-research). Unmatched items keep indicative estimates."
                    ),
                    False,
                )
            return (
                {},
                "not_configured",
                (
                    "Live source verification is unavailable (GEMINI_API_KEY is not configured). "
                    "Showing deterministic indicative estimates with no fabricated prices or sources."
                ),
                False,
            )

        # 3. Respect short cooldown after a 429 quota error so we don't spam Google
        now_ts = time.monotonic()
        if not force_retry and now_ts < self._grounding_cooldown_until:
            return (
                cached,
                "grounding_quota_exceeded",
                (
                    "Live source verification via Gemini Google Search grounding is temporarily unavailable "
                    "(quota exceeded / HTTP 429). Showing deterministic indicative estimates with no fabricated "
                    "prices or sources. Retry once quota is available."
                ),
                True,
            )

        # 4. Attempt automatic Google Search-grounded research first (preserve Gemini integration)
        gemini_fallback_reason: Optional[str] = None
        if settings.gemini_api_key and (force_retry or now_ts >= self._grounding_cooldown_until):
            try:
                res = self.research_prices(
                    request=PriceResearchRequest(city=city_clean, room_type=room_type),
                    user_id=user_id,
                    db=db,
                )
                grounded_map = self.get_grounded_candidates_by_category(db, city_clean)
                if grounded_map:
                    self._grounding_cooldown_until = 0.0
                    return (
                        grounded_map,
                        "grounded",
                        (
                            f"Live Google Search research completed for {city_clean}: "
                            f"{res.grounded_records} published online price source(s) found; "
                            f"{res.ungrounded_or_incomplete} item(s) retained as indicative estimates."
                        ),
                        True,
                    )
                gemini_fallback_reason = "no confirmed Google Search citations"
            except ExternalServiceError as exc:
                if exc.error_code == "GEMINI_RATE_LIMITED" or exc.status_code == 429:
                    self._grounding_cooldown_until = now_ts + self._COOLDOWN_SECONDS
                    gemini_fallback_reason = "Gemini grounding quota exceeded (HTTP 429)"
                else:
                    gemini_fallback_reason = f"Gemini grounding unavailable ({exc.error_code})"
            except ServiceUnavailableError:
                gemini_fallback_reason = "GEMINI_API_KEY not configured"
        elif not settings.gemini_api_key:
            gemini_fallback_reason = "GEMINI_API_KEY not configured"
        else:
            gemini_fallback_reason = "Gemini grounding quota exceeded (HTTP 429, cooldown active)"

        # 5. Free self-hosted Crawl4AI fallback (respects robots.txt; never fabricates prices/URLs!)
        try:
            from app.services.crawl4ai_pricing_service import crawl4ai_pricing_service

            crawl_res = crawl4ai_pricing_service.research_city_prices(
                city=city_clean,
                room_type=room_type,
                user_id=user_id,
                db=db,
            )
            grounded_map = self.get_grounded_candidates_by_category(db, city_clean)
            if grounded_map:
                total_saved = sum(len(v) for v in grounded_map.values())
                return (
                    grounded_map,
                    "crawl4ai_published",
                    (
                        f"Retrieved {total_saved} semantically validated published online price listing(s) "
                        f"for {city_clean} via Crawl4AI (robots.txt compliant; fallback after "
                        f"{gemini_fallback_reason}). Unmatched items keep indicative estimates."
                    ),
                    True,
                )
        except Exception as exc:
            logger.warning("Crawl4AI fallback failed for city='%s': %s", city_clean, type(exc).__name__)

        # 6. Honest fallback if neither Gemini grounding nor Crawl4AI yielded valid prices
        status_out = (
            "grounding_quota_exceeded"
            if gemini_fallback_reason and "429" in gemini_fallback_reason
            else ("not_configured" if not settings.gemini_api_key else "unavailable")
        )
        return (
            cached,
            status_out,
            (
                f"Live source verification unavailable ({gemini_fallback_reason}; "
                "Crawl4AI found no accessible parseable listings). Showing deterministic indicative "
                "estimates with no fabricated prices or sources."
            ),
            True,
        )


gemini_pricing_service = GeminiPricingService()
