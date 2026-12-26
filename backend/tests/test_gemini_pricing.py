"""Tests for Gemini Google Search-grounded renovation price research & deterministic cost integration."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.config.settings import get_settings
from app.database.mongodb import get_pricing_research_collection
from app.schemas.pricing_schema import ALL_RESEARCH_CATEGORIES
from app.services import gemini_pricing_service as pricing_module


def _fake_grounded_response(items_payload, queries=None, chunks=None):
    return SimpleNamespace(
        text=json.dumps({"items": items_payload}),
        candidates=[
            SimpleNamespace(
                grounding_metadata=SimpleNamespace(
                    web_search_queries=queries or ["Asian Paints emulsion rate per sqft Bengaluru INR"],
                    grounding_chunks=[
                        SimpleNamespace(web=SimpleNamespace(uri=u, title=t))
                        for (u, t) in (chunks or [])
                    ],
                )
            )
        ],
    )


def test_pricing_routes_require_auth_and_handle_missing_key(client, auth_headers, monkeypatch):
    # Unauthenticated rejected
    assert client.get("/api/pricing/status").status_code == 401
    assert client.post("/api/pricing/research", json={"city": "Bengaluru"}).status_code == 401
    assert client.get("/api/pricing/records?city=Bengaluru").status_code == 401

    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    try:
        st = client.get("/api/pricing/status", headers=auth_headers)
        assert st.status_code == 200
        body = st.json()
        assert body["configured"] is False
        assert body["grounding_enabled"] is True
        assert "GEMINI_API_KEY" in body["message"]
        assert "gemini_api_key" not in body
        assert "api_key" not in body

        res = client.post("/api/pricing/research", json={"city": "Bengaluru"}, headers=auth_headers)
        assert res.status_code == 503
        assert res.json()["error"]["code"] == "GEMINI_API_KEY_MISSING"
    finally:
        get_settings.cache_clear()


def test_gemini_auth_error_redacts_api_key(client, auth_headers, monkeypatch):
    fake_secret = "AIzaSyFAKE_TEST_SECRET_KEY_123456"
    monkeypatch.setenv("GEMINI_API_KEY", fake_secret)
    get_settings.cache_clear()
    try:
        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = RuntimeError(
            f"401 UNAUTHENTICATED: Invalid API key {fake_secret}"
        )
        svc = pricing_module.GeminiPricingService()
        monkeypatch.setattr(svc, "_get_client", lambda: mock_client)
        monkeypatch.setattr("app.routes.pricing.gemini_pricing_service", svc)

        res = client.post("/api/pricing/research", json={"city": "Bengaluru"}, headers=auth_headers)
        assert res.status_code == 502
        assert res.json()["error"]["code"] == "GEMINI_AUTH_FAILED"
        assert fake_secret not in res.text
    finally:
        get_settings.cache_clear()


def test_gemini_rate_limit_error(client, auth_headers, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key-for-rate-limit-test")
    get_settings.cache_clear()
    try:
        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED quota")
        svc = pricing_module.GeminiPricingService()
        monkeypatch.setattr(svc, "_get_client", lambda: mock_client)
        monkeypatch.setattr("app.routes.pricing.gemini_pricing_service", svc)

        res = client.post("/api/pricing/research", json={"city": "Mumbai"}, headers=auth_headers)
        assert res.status_code == 429
        assert res.json()["error"]["code"] == "GEMINI_RATE_LIMITED"
    finally:
        get_settings.cache_clear()


def test_gemini_grounding_validation_persistence_and_estimator_integration(
    client, auth_headers, test_db, monkeypatch
):
    city = "PytestTestCity"
    coll = get_pricing_research_collection(test_db)
    coll.delete_many({"city_normalized": city.lower()})

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key-for-mocked-grounding")
    get_settings.cache_clear()
    try:
        mock_client = MagicMock()
        mock_client.models.generate_content.return_value = _fake_grounded_response(
            items_payload=[
                # 1. Valid grounded published price (paint in sqft) -> accepted as researched_published_price
                {
                    "category": "paint_and_wall_treatments",
                    "item_name": "Interior acrylic emulsion (2 coats)",
                    "specification": "Washable interior emulsion published estimate",
                    "price_inr": 22.0,
                    "unit": "sqft",
                    "source_name": "Asian Paints",
                    "source_url": "https://www.asianpaints.com/painting-cost-guide",
                },
                # 2. Invented / UNGROUNDED URL -> stripped to None, downgraded to indicative_estimate!
                {
                    "category": "furniture",
                    "item_name": "Queen bed frame",
                    "specification": "Engineered wood",
                    "price_inr": 15000.0,
                    "unit": "piece",
                    "source_name": "FakeUnverifiedSite",
                    "source_url": "https://invented-ungrounded.example/bed",
                },
                # 3. Invalid negative price -> sanitized to None, downgraded to indicative_estimate!
                {
                    "category": "flooring",
                    "item_name": "SPC flooring",
                    "specification": "4mm plank",
                    "price_inr": -50,
                    "unit": "sqft",
                    "source_name": "Asian Paints",
                    "source_url": "https://www.asianpaints.com/flooring",
                },
                # 4. Unit-mismatched grounded record (litre instead of sqft) -> ignored by per-sqft paint estimator
                {
                    "category": "lighting",
                    "item_name": "LED panel",
                    "specification": "18W warm white",
                    "price_inr": 950.0,
                    "unit": "litre",
                    "source_name": "Asian Paints",
                    "source_url": "https://www.asianpaints.com/lighting",
                },
                # 5. Missing source altogether -> indicative_estimate
                {
                    "category": "decor",
                    "item_name": "Framed wall print",
                    "specification": "A3 frame",
                    "price_inr": None,
                    "unit": "piece",
                    "source_name": None,
                    "source_url": None,
                },
            ],
            queries=["painting cost per sqft India INR"],
            chunks=[
                ("https://www.asianpaints.com/painting-cost-guide", "Asian Paints Painting Guide"),
            ],
        )

        svc = pricing_module.GeminiPricingService()
        monkeypatch.setattr(svc, "_get_client", lambda: mock_client)
        monkeypatch.setattr("app.routes.pricing.gemini_pricing_service", svc)

        res = client.post(
            "/api/pricing/research",
            json={
                "city": city,
                "room_type": "bedroom",
                "categories": ALL_RESEARCH_CATEGORIES,
            },
            headers=auth_headers,
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["city"] == city
        assert body["total_records"] == 5
        assert body["grounded_records"] == 2  # paint + unit-mismatched lighting (grounded URL + valid price + source)
        assert body["ungrounded_or_incomplete"] == 3

        by_cat = {r["category"]: r for r in body["records"]}

        # Grounded paint MUST be labeled published_online_price (NEVER verified_supplier_quotation!)
        assert by_cat["paint_and_wall_treatments"]["verification_status"] == "published_online_price"
        assert by_cat["paint_and_wall_treatments"]["grounded_url_confirmed"] is True
        assert by_cat["paint_and_wall_treatments"]["source_url"] == "https://www.asianpaints.com/painting-cost-guide"

        # Invented URL stripped & downgraded
        assert by_cat["furniture"]["source_url"] is None
        assert by_cat["furniture"]["grounded_url_confirmed"] is False
        assert by_cat["furniture"]["verification_status"] == "indicative_estimate"

        # Negative price rejected & downgraded
        assert by_cat["flooring"]["price_inr"] is None
        assert by_cat["flooring"]["verification_status"] == "indicative_estimate"

        # Missing source stays indicative
        assert by_cat["decor"]["verification_status"] == "indicative_estimate"

        # Verify MongoDB persistence via GET /api/pricing/records
        stored = client.get(f"/api/pricing/records?city={city}", headers=auth_headers)
        assert stored.status_code == 200
        assert stored.json()["total_records"] == 5

        # Verify deterministic integration in POST /api/design/estimate-budget
        est_resp = client.post(
            "/api/design/estimate-budget",
            json={
                "room_type": "bedroom",
                "dimensions": {"length": 12, "width": 10, "height": 9, "unit": "ft"},
                "budget_inr": 60000,
                "location_city": city,
                "use_researched_prices": True,
                "use_remaining_budget": True,
            },
            headers=auth_headers,
        )
        assert est_resp.status_code == 200, est_resp.text
        est = est_resp.json()
        assert est["location_city"] == city
        assert est["researched_prices_applied"] == 1  # ONLY valid sqft paint applied; litre lighting safely skipped!

        paint_item = next(
            i for i in est["item_breakdown"] if i["category"] == "painting_and_wall_treatments"
        )
        assert paint_item["unit_price_inr"] == 22.0
        assert paint_item["price_source"]["verification_status"] == "published_online_price"
        assert paint_item["price_source"]["source_url"] == "https://www.asianpaints.com/painting-cost-guide"
        assert paint_item["price_source"]["supplier_name"] == "Asian Paints"
        assert abs(paint_item["estimated_cost_inr"] - round(paint_item["quantity"] * 22.0, 0)) < 0.01

        # Lighting (unit mismatch) and furniture (ungrounded) remain indicative_estimate!
        light_item = next(i for i in est["item_breakdown"] if i["category"] == "lighting")
        assert light_item["price_source"]["verification_status"] == "indicative_estimate"
        furn_item = next(i for i in est["item_breakdown"] if i["category"] == "furniture")
        assert furn_item["price_source"]["verification_status"] == "indicative_estimate"
        assert furn_item["price_source"]["supplier_name"] is None

        # Total equals sum of all item rows deterministically
        total_check = round(sum(i["estimated_cost_inr"] for i in est["item_breakdown"]), 2)
        assert abs(total_check - est["total_estimated_cost_inr"]) < 0.01
    finally:
        coll.delete_many({"city_normalized": city.lower()})
        get_settings.cache_clear()


def test_estimate_budget_gracefully_handles_429_grounding_quota(
    client, auth_headers, test_db, monkeypatch
):
    city = "QuotaBlockedCity"
    coll = get_pricing_research_collection(test_db)
    coll.delete_many({"city_normalized": city.lower()})

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key-quota-test")
    get_settings.cache_clear()
    try:
        mock_client = MagicMock()
        mock_client.models.generate_content.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED quota")
        svc = pricing_module.GeminiPricingService()
        svc._grounding_cooldown_until = 0.0
        monkeypatch.setattr(svc, "_get_client", lambda: mock_client)
        monkeypatch.setattr("app.routes.recommendations.gemini_pricing_service", svc)
        # Stub Crawl4AI fallback in this unit test so it tests pure 429 fallback deterministically
        monkeypatch.setattr(
            "app.services.crawl4ai_pricing_service.crawl4ai_pricing_service.research_city_prices",
            lambda **kwargs: {"total_records": 0, "records": [], "crawled_urls": [], "skipped_pages": []},
        )

        resp = client.post(
            "/api/design/estimate-budget",
            json={
                "room_type": "bedroom",
                "dimensions": {"length": 12, "width": 10, "height": 9, "unit": "ft"},
                "budget_inr": 60000,
                "location_city": city,
                "auto_research_prices": True,
                "force_retry_research": True,
            },
            headers=auth_headers,
        )
        # Budget flow MUST still succeed with HTTP 200 and indicative estimates (never fabricate!)
        assert resp.status_code == 200, resp.text
        est = resp.json()
        assert est["live_verification_status"] == "grounding_quota_exceeded"
        assert est["can_retry_verification"] is True
        assert est["researched_prices_applied"] == 0
        assert "unavailable" in (est["live_verification_message"] or "").lower()
        assert all(
            item["price_source"]["verification_status"] == "indicative_estimate"
            and item["price_source"]["supplier_name"] is None
            and item["price_source"]["source_url"] is None
            for item in est["item_breakdown"]
        )
    finally:
        coll.delete_many({"city_normalized": city.lower()})
        get_settings.cache_clear()
