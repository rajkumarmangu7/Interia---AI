"""Phase 1 tests: budget tier differentiation, MongoDB products catalog, and strict image-gen gating."""

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.database.mongodb import get_pricing_research_collection, get_products_collection
from app.schemas.budget_schema import RoomDimensions
from app.services import groq_llm_service as llm_module
from app.services.cost_estimation_service import (
    determine_budget_tier,
    estimate_renovation_budget,
)
from app.services.product_catalog_service import (
    get_verified_products_by_category,
    sync_products_from_pricing_research,
)
from tests.conftest import make_test_image_bytes


def _seed_sample_pricing_research(db):
    now = datetime.now(timezone.utc)
    coll = get_pricing_research_collection(db)
    rows = [
        ("furniture", "bed", "IKEA India", "GRIMSBU", 5990.0, "piece", "Bed frame, grey, 140x200 cm", "https://www.ikea.com/in/en/p/grimsbu-test/"),
        ("furniture", "bed", "IKEA India", "SLATTUM", 6990.0, "piece", "Upholstered bed frame, Vissle dark grey, 90x200 cm", "https://www.ikea.com/in/en/p/slattum-test/"),
        ("furniture", "bed", "IKEA India", "RAMNEFJÄLL", 17990.0, "piece", "Upholstered bed frame, Klovsta grey, 160x200 cm", "https://www.ikea.com/in/en/p/ramnefjaell-test/"),
        ("furniture", "bedside_table", "IKEA India", "KNARREVIK", 899.0, "piece", "Bedside table, black, 37x28x45 cm", "https://www.ikea.com/in/en/p/knarrevik-test/"),
        ("wardrobes_and_storage", "wardrobe", "IKEA India", "GURSKEN", 7990.0, "piece", "Wardrobe, light beige, 49x55x186 cm", "https://www.ikea.com/in/en/p/gursken-test/"),
        ("wardrobes_and_storage", "wardrobe", "IKEA India", "RAKKESTAD", 14990.0, "piece", "Wardrobe with 3 doors, black-brown, 117x176 cm", "https://www.ikea.com/in/en/p/rakkestad-test/"),
        ("curtains_and_furnishings", "curtain", "IKEA India", "ALVINE SPETS", 899.0, "set", "Net curtains, white, 145x250 cm", "https://www.ikea.com/in/en/p/alvine-test/"),
        ("curtains_and_furnishings", "curtain", "IKEA India", "STENFRÖ", 1490.0, "set", "Sheer curtains, turquoise, 145x250 cm", "https://www.ikea.com/in/en/p/stenfroe-test/"),
        ("curtains_and_furnishings", "rug", "IKEA India", "TIPHEDE", 899.0, "piece", "Rug, flatwoven, natural/black, 120x180 cm", "https://www.ikea.com/in/en/p/tiphede-test/"),
        ("lighting", "lamp", "IKEA India", "STRANDAD", 799.0, "piece", "Table lamp, white/black, 29 cm", "https://www.ikea.com/in/en/p/strandad-test/"),
        ("lighting", "lamp", "IKEA India", "BRUNBÅGE", 1990.0, "piece", "LED work lamp", "https://www.ikea.com/in/en/p/brunbage-test/"),
        ("lighting", "lamp", "IKEA India", "IKEA PS 2014", 5990.0, "piece", "Pendant lamp, white/copper-colour", "https://www.ikea.com/in/en/p/ps2014-test/"),
        ("lighting", "lamp", "IKEA India", "STOCKHOLM 2025", 9990.0, "piece", "Pendant lamp, glass/brass-plated", "https://www.ikea.com/in/en/p/stockholm-test/"),
        ("decor", "wall_decor", "IKEA India", "RÖDALM Frame", 499.0, "piece", "Frame, oak effect, 21x30 cm", "https://www.ikea.com/in/en/p/rodalm-test/"),
        ("decor", "wall_decor", "IKEA India", "LINDBYN Mirror", 2990.0, "piece", "Mirror, gold-colour, 50 cm", "https://www.ikea.com/in/en/p/lindbyn-test/"),
        # Deliberately bogus unit record -> MUST be flagged unverified during sync!
        ("decor", "wall_decor", "IKEA India", "SMYCKA Bad Unit", 699.0, "litre", "Bouquet", "https://www.ikea.com/in/en/p/smycka-bad/"),
    ]
    for cat, sub, brand, name, price, unit, spec, url in rows:
        coll.insert_one(
            {
                "city": "Bengaluru",
                "city_normalized": "bengaluru",
                "category": cat,
                "item_subtype": sub,
                "source_name": brand,
                "item_name": name,
                "price_inr": price,
                "unit": unit,
                "specification": spec,
                "source_url": url,
                "location": "Bengaluru, India (online India catalog price)",
                "date_researched": "2026-12-26",
                "verification_status": "published_online_price",
                "grounded_url_confirmed": True,
                "fetch_method": "crawl4ai",
                "created_at": now,
            }
        )


def test_sync_products_flags_incompatible_unit_as_unverified(test_db):
    _seed_sample_pricing_research(test_db)
    summary = sync_products_from_pricing_research(test_db)
    assert summary["synced"] == 16
    assert summary["unverified"] == 1

    # Idempotent re-sync must not duplicate
    summary2 = sync_products_from_pricing_research(test_db)
    assert summary2["synced"] == 16
    assert get_products_collection(test_db).count_documents({}) == 16

    bad = get_products_collection(test_db).find_one({"name": "SMYCKA Bad Unit"})
    assert bad["verification_status"] == "unverified"
    assert bad["gst_included_in_mrp"] is True
    assert bad["gst_rate_pct"] is None  # Never guessed!

    verified = get_verified_products_by_category(test_db)
    all_names = [p.name for plist in verified.values() for p in plist]
    assert "SMYCKA Bad Unit" not in all_names
    assert "RAMNEFJÄLL" in all_names


def test_20k_60k_100k_produce_distinct_tiers_and_products(test_db):
    _seed_sample_pricing_research(test_db)
    sync_products_from_pricing_research(test_db)
    catalog = get_verified_products_by_category(test_db)
    dims = RoomDimensions(length=12, width=10, height=9, unit="ft")

    raw_20 = determine_budget_tier(20000, dims.floor_area_sqft, room_type="bedroom")
    raw_60 = determine_budget_tier(60000, dims.floor_area_sqft, room_type="bedroom")
    raw_100 = determine_budget_tier(100000, dims.floor_area_sqft, room_type="bedroom")
    assert len({raw_20, raw_60, raw_100}) == 3
    assert (raw_20, raw_60, raw_100) == ("ultra_budget", "economy", "mid_range")

    ev_20 = estimate_renovation_budget(
        "bedroom", dims, 20000, use_remaining_budget=True, location_city="Bengaluru", researched_prices=catalog
    )
    ev_60 = estimate_renovation_budget(
        "bedroom", dims, 60000, use_remaining_budget=True, location_city="Bengaluru", researched_prices=catalog
    )
    ev_100 = estimate_renovation_budget(
        "bedroom", dims, 100000, use_remaining_budget=True, location_city="Bengaluru", researched_prices=catalog
    )

    assert len({ev_20.budget_tier, ev_60.budget_tier, ev_100.budget_tier}) == 3
    assert ev_20.is_budget_compliant is False
    assert ev_20.can_generate_image is False
    assert ev_20.budget_validation_status == "insufficient_budget"
    # Phase 1.1: honest phased makeover option MUST fit Rs. 20,000 and list excluded items
    assert ev_20.phased_makeover_option is not None
    assert ev_20.phased_makeover_option.fits_budget is True
    assert ev_20.phased_makeover_option.estimated_cost_inr <= 20000
    assert len(ev_20.phased_makeover_option.excluded_items) >= 3
    assert any("bed frame" in x.lower() for x in ev_20.phased_makeover_option.excluded_items)
    assert any("wardrobe" in x.lower() for x in ev_20.phased_makeover_option.excluded_items)

    # Phase 1.1: without wardrobe, genuine low-cost GRIMSBU + STRANDAD + 1 curtain fits <= Rs. 20,000!
    ev_20_no_wardrobe = estimate_renovation_budget(
        "bedroom",
        dims,
        20000,
        include_wardrobe_or_storage=False,
        location_city="Bengaluru",
        researched_prices=catalog,
    )
    assert ev_20_no_wardrobe.is_budget_compliant is True
    assert ev_20_no_wardrobe.total_estimated_cost_inr <= 20000
    assert any("GRIMSBU" in i.item for i in ev_20_no_wardrobe.item_breakdown)
    assert any("STRANDAD" in i.item for i in ev_20_no_wardrobe.item_breakdown)

    assert ev_60.is_budget_compliant is True
    assert ev_60.total_estimated_cost_inr <= 60000
    assert ev_60.can_generate_image is True

    assert ev_100.is_budget_compliant is True
    assert ev_100.total_estimated_cost_inr <= 100000
    assert ev_100.total_estimated_cost_inr > ev_60.total_estimated_cost_inr
    assert ev_100.verified_total_inr > ev_60.verified_total_inr

    # Verified vs estimated sums + Phase 1.1 5-bucket transparency math invariant
    for ev in (ev_20, ev_20_no_wardrobe, ev_60, ev_100):
        bucket_sum = (
            ev.verified_products_total_inr
            + ev.indicative_labour_total_inr
            + ev.indicative_delivery_install_total_inr
            + ev.unverified_expenses_total_inr
        )
        assert abs(bucket_sum - ev.total_estimated_cost_inr) < 0.02
        assert abs((ev.verified_total_inr + ev.estimated_total_inr) - ev.total_estimated_cost_inr) < 0.02
        assert "PLANNING ESTIMATE" in ev.planning_vs_quote_notice.upper()

    # Product sets differ meaningfully across budget tiers
    p60 = {i.product_id for i in ev_60.item_breakdown if i.product_id}
    p100 = {i.product_id for i in ev_100.item_breakdown if i.product_id}
    assert p60 != p100
    assert any("GRIMSBU" in i.item for i in ev_60.item_breakdown)
    assert any("GURSKEN" in i.item for i in ev_60.item_breakdown)
    assert any("RAMNEFJÄLL" in i.item for i in ev_100.item_breakdown)
    assert any("RAKKESTAD" in i.item for i in ev_100.item_breakdown)
    assert any("STOCKHOLM 2025" in i.item for i in ev_100.item_breakdown)
    assert any(i.tier == "economy" and "BRUNBÅGE" in i.item for i in ev_60.item_breakdown)


def test_insufficient_budget_blocks_image_generation(client, auth_headers, test_db, monkeypatch):
    _seed_sample_pricing_research(test_db)
    sync_products_from_pricing_research(test_db)

    up = client.post(
        "/api/uploads/room-image",
        files={"file": ("room.png", make_test_image_bytes("PNG"), "image/png")},
        headers=auth_headers,
    )
    image_id = up.json()["image_id"]

    # Ensure Cloudflare is NEVER called when budget fails validation
    called = {"flag": False}

    async def _fail_if_called(**_kwargs):
        called["flag"] = True
        raise AssertionError("Cloudflare image generation must NOT be called on insufficient budget")

    monkeypatch.setattr(
        "app.routes.image_generation.image_generation_service.generate_redesign",
        _fail_if_called,
    )

    resp = client.post(
        "/api/design/generate-image",
        json={
            "image_id": image_id,
            "design_style": "Modern",
            "room_type": "bedroom",
            "dimensions": {"length": 12, "width": 10, "height": 9, "unit": "ft"},
            "budget_inr": 20000,
        },
        headers=auth_headers,
    )
    assert resp.status_code == 422, resp.text
    err = resp.json()["error"]
    assert err["code"] == "INSUFFICIENT_BUDGET"
    assert err["details"]["shortfall_inr"] > 0
    assert called["flag"] is False


def test_products_api_and_groq_prompt_receive_verified_products(client, auth_headers, test_db, monkeypatch):
    _seed_sample_pricing_research(test_db)
    sync_products_from_pricing_research(test_db)

    prods_resp = client.get("/api/pricing/products?verified_only=true", headers=auth_headers)
    assert prods_resp.status_code == 200, prods_resp.text
    prods = prods_resp.json()
    assert len(prods) == 15
    assert all(p["verification_status"] != "unverified" for p in prods)

    fake_rec = {
        "design_concept_summary": "Mid-range Bengaluru bedroom using verified IKEA India selections.",
        "wall_colours": [{"role": "primary", "color_name": "Warm White", "hex_code": "#F4F1EA", "finish": "matte", "rationale": "Clean base"}],
        "furniture": [{"item": "RAMNEFJÄLL bed", "suggestion": "Selected verified bed frame", "estimated_budget_note": "Rs. 17,990"}],
        "furniture_placement": ["Center bed on 12 ft wall."],
        "lighting": [{"item": "STOCKHOLM 2025", "suggestion": "Glass/brass pendant"}],
        "curtains": [{"item": "STENFRÖ", "suggestion": "Sheer curtains"}],
        "flooring": [{"item": "Budget rug", "suggestion": "Over existing floor"}],
        "decorations": [{"item": "LINDBYN Mirror", "suggestion": "Gold mirror"}],
        "space_utilization": ["Use compact bedside storage."],
        "budget_breakdown_notes": "Aligned with Rs. 1,00,000 budget.",
    }
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(fake_rec)))]
    )
    service = llm_module.GroqLLMService()
    monkeypatch.setattr(service, "_get_client", lambda: mock_client)
    monkeypatch.setattr("app.routes.recommendations.groq_llm_service", service)

    resp = client.post(
        "/api/design/recommendations",
        json={
            "room_type": "bedroom",
            "dimensions": {"length": 12, "width": 10, "height": 9, "unit": "ft"},
            "design_style": "Modern",
            "location_city": "Bengaluru",
            "budget_inr": 100000,
            "use_remaining_budget": True,
        },
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    sent_prompt = mock_client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
    assert "[VERIFIED PRODUCT]" in sent_prompt
    assert "RAMNEFJÄLL" in sent_prompt
    assert "MRP incl. GST" in sent_prompt
    assert resp.json()["budget_evaluation"]["budget_tier"] == "mid_range"
