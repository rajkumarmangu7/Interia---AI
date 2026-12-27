"""Comprehensive tests for manual dimensions, INR budget estimation, overrun revision, and budget-aware prompts."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.schemas.budget_schema import RoomDimensions
from app.schemas.image_generation_schema import ImageGenerationRequest
from app.services import groq_llm_service as llm_module
from app.services.cost_estimation_service import (
    estimate_renovation_budget,
    parse_budget_inr,
)
from app.services.image_generation_service import build_redesign_prompt

REQUIRED_CATEGORIES = {
    "furniture",
    "materials",
    "painting_and_wall_treatments",
    "flooring",
    "lighting",
    "labour",
    "other_expenses",
    "contingency",
}


def test_room_dimensions_conversion_and_validation():
    dims_ft = RoomDimensions(length=12, width=10, height=9, unit="ft")
    assert dims_ft.floor_area_sqft == 120.0
    assert dims_ft.wall_area_sqft == round(2 * (12 + 10) * 9 * 0.8, 2)

    dims_m = RoomDimensions(length=4, width=3, height=2.8, unit="m")
    assert 125 < dims_m.floor_area_sqft < 135
    assert dims_m.floor_area_sqm == round(dims_m.floor_area_sqft / (3.28084 ** 2), 2)


def test_manual_dimension_and_budget_api_validation(client, auth_headers):
    # Unauthenticated rejected
    assert (
        client.post(
            "/api/design/estimate-budget",
            json={"room_type": "bedroom", "dimensions": {"length": 12, "width": 10}, "budget_inr": 60000},
        ).status_code
        == 401
    )

    # Zero/negative length rejected
    r_len = client.post(
        "/api/design/estimate-budget",
        json={"room_type": "bedroom", "dimensions": {"length": -10, "width": 10}, "budget_inr": 60000},
        headers=auth_headers,
    )
    assert r_len.status_code == 422

    # Invalid unit rejected
    r_unit = client.post(
        "/api/design/estimate-budget",
        json={"room_type": "bedroom", "dimensions": {"length": 12, "width": 10, "unit": "yards"}, "budget_inr": 60000},
        headers=auth_headers,
    )
    assert r_unit.status_code == 422

    # Zero budget rejected
    r_bud = client.post(
        "/api/design/estimate-budget",
        json={"room_type": "bedroom", "dimensions": {"length": 12, "width": 10}, "budget_inr": 0},
        headers=auth_headers,
    )
    assert r_bud.status_code == 422

    # Recommendations missing both budget_inr and budget rejected
    r_missing = client.post(
        "/api/design/recommendations",
        json={"room_type": "bedroom", "design_style": "Minimalist"},
        headers=auth_headers,
    )
    assert r_missing.status_code == 422


def test_parse_budget_inr_variants():
    assert parse_budget_inr("₹80,000") == 80000.0
    assert parse_budget_inr("Rs. 1,20,000") == 120000.0
    assert parse_budget_inr("1.5 lakh") == 150000.0
    assert parse_budget_inr("50k") == 50000.0
    assert parse_budget_inr("$2,000") is None  # Non-INR currency must NOT be misparsed as INR


def test_cost_estimation_endpoint_covers_all_categories(client, auth_headers):
    resp = client.post(
        "/api/design/estimate-budget",
        json={
            "room_type": "bedroom",
            "dimensions": {"length": 12, "width": 10, "height": 9, "unit": "ft"},
            "budget_inr": 80000,
            "design_style": "Modern Warm Minimalist",
        },
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["currency"] == "INR"
    assert body["floor_area_sqft"] == 120.0
    assert body["user_budget_inr"] == 80000.0
    present_cats = {item["category"] for item in body["item_breakdown"]}
    assert REQUIRED_CATEGORIES.issubset(present_cats)
    total_check = round(sum(i["estimated_cost_inr"] for i in body["item_breakdown"]), 2)
    assert abs(total_check - body["total_estimated_cost_inr"]) < 0.01
    assert body["is_budget_compliant"] is True
    assert body["total_estimated_cost_inr"] <= 80000.0
    assert body["budget_validation_status"] in ("within_budget", "revised_to_fit")


def test_budget_overrun_triggers_revision_and_honest_insufficient_flag():
    dims = RoomDimensions(length=12, width=10, height=9, unit="ft")

    # Moderate tight budget forces revision down from initial estimate to fit
    tight = estimate_renovation_budget(
        room_type="bedroom",
        dimensions=dims,
        budget_inr=42000,
        include_flooring_replacement=True,
    )
    assert tight.was_revised is True
    assert len(tight.revision_notes) > 0
    if tight.is_budget_compliant:
        assert tight.budget_validation_status == "revised_to_fit"
        assert tight.total_estimated_cost_inr <= 42000
    else:
        assert tight.budget_validation_status == "insufficient_budget"

    # Very tiny budget honestly reports insufficient_budget (never falsely claims compliance!)
    tiny = estimate_renovation_budget(room_type="living room", dimensions=dims, budget_inr=5000)
    assert tiny.is_budget_compliant is False
    assert tiny.budget_validation_status == "insufficient_budget"
    assert tiny.remaining_budget_inr < 0
    assert any("exceeds your budget" in note for note in tiny.revision_notes)


def test_budget_based_recommendations_pass_dimensions_and_inr_budget(client, auth_headers, monkeypatch):
    fake_rec = {
        "design_concept_summary": "Affordable Indian economy bedroom makeover.",
        "wall_colours": [{"role": "primary", "color_name": "Warm Ivory", "hex_code": "#F5F0E6", "finish": "matte emulsion", "rationale": "Budget-friendly brightening"}],
        "furniture": [{"item": "Engineered wood queen bed", "suggestion": "Basic laminate storage bed", "estimated_budget_note": "Rs. 16,000-20,000"}],
        "furniture_placement": ["Center bed on 12 ft wall with 2.5 ft clearance."],
        "lighting": [{"item": "Warm LED ceiling panel", "suggestion": "18W warm white LED"}],
        "curtains": [{"item": "Cotton curtains", "suggestion": "Ready-made off-white cotton"}],
        "flooring": [{"item": "Woven rug", "suggestion": "Place over existing tile floor"}],
        "decorations": [{"item": "Minimal framed print", "suggestion": "Single affordable print"}],
        "space_utilization": ["Use under-bed storage drawers."],
        "budget_breakdown_notes": "Aligned with Rs. 60,000 economy budget.",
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
            "design_style": "Modern Minimalist",
            "budget_inr": 60000,
        },
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["room_area_sqft"] == 120.0
    assert body["budget_inr"] == 60000.0
    assert body["budget_evaluation"] is not None
    assert body["budget_evaluation"]["currency"] == "INR"

    sent_prompt = mock_client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
    assert "12.0ft (L) x 10.0ft (W) x 9.0ft (H)" in sent_prompt
    assert "Rs. 60,000 INR" in sent_prompt
    assert "Approximate INR Cost Breakdown" in sent_prompt


def test_budget_based_image_generation_prompt_excludes_luxury_on_low_budget():
    payload = ImageGenerationRequest(
        image_id="dummy",
        design_style="Modern Minimalist",
        room_type="bedroom",
        dimensions=RoomDimensions(length=12, width=10, height=9, unit="ft"),
        budget_inr=30000,
        preferred_colours=["warm white", "beige"],
    )
    prompt = build_redesign_prompt(payload)
    assert "12.0ft (L) x 10.0ft (W) x 9.0ft (H)" in prompt
    assert "120.0 sq ft" in prompt
    assert "Rs. 30,000 INR" in prompt
    assert "Ultra-Budget" in prompt
    assert "Italian marble" in prompt  # Explicitly inside Avoid / NO clause
    assert "crystal chandelier" in prompt
    assert "ordinary Indian home proportions" in prompt


def test_exact_room_redesign_prompt_varies_by_style_and_strength():
    dims = RoomDimensions(length=12, width=10, height=9, unit="ft")
    low_strength = build_redesign_prompt(
        ImageGenerationRequest(
            image_id="dummy",
            design_style="Minimalist",
            room_type="bedroom",
            dimensions=dims,
            budget_inr=60000,
            strength=0.25,
        )
    )
    high_indian = build_redesign_prompt(
        ImageGenerationRequest(
            image_id="dummy",
            design_style="Traditional Indian",
            room_type="bedroom",
            dimensions=dims,
            budget_inr=60000,
            strength=0.85,
        )
    )
    high_industrial = build_redesign_prompt(
        ImageGenerationRequest(
            image_id="dummy",
            design_style="Industrial",
            room_type="bedroom",
            dimensions=dims,
            budget_inr=60000,
            strength=0.85,
        )
    )

    assert "subtle refresh" in low_strength
    assert "Transform the movable furniture" in high_indian
    assert "NEVER move walls, doors, windows" in high_indian
    assert "handloom" in high_indian
    assert "concrete-grey" in high_industrial
    assert high_indian != high_industrial
    assert low_strength != high_indian
    assert "Do NOT leave the old wall colour" in high_indian


def test_use_remaining_budget_applies_customer_upgrades_within_limit(client, auth_headers):
    base_resp = client.post(
        "/api/design/estimate-budget",
        json={
            "room_type": "bedroom",
            "dimensions": {"length": 12, "width": 10, "height": 9, "unit": "ft"},
            "budget_inr": 60000,
            "furniture_preferences": ["study desk", "reading lamp"],
            "use_remaining_budget": False,
        },
        headers=auth_headers,
    )
    assert base_resp.status_code == 200, base_resp.text
    base = base_resp.json()
    assert base["is_budget_compliant"] is True
    assert base["remaining_budget_inr"] > 10000
    assert base["can_use_remaining_budget"] is True
    assert base["remaining_budget_used_inr"] == 0.0

    up_resp = client.post(
        "/api/design/estimate-budget",
        json={
            "room_type": "bedroom",
            "dimensions": {"length": 12, "width": 10, "height": 9, "unit": "ft"},
            "budget_inr": 60000,
            "furniture_preferences": ["study desk", "reading lamp"],
            "use_remaining_budget": True,
        },
        headers=auth_headers,
    )
    assert up_resp.status_code == 200, up_resp.text
    up = up_resp.json()
    assert up["is_budget_compliant"] is True
    assert up["total_estimated_cost_inr"] <= 60000.0
    assert up["total_estimated_cost_inr"] > base["total_estimated_cost_inr"]
    assert up["remaining_budget_used_inr"] == round(
        up["total_estimated_cost_inr"] - base["total_estimated_cost_inr"], 2
    )
    assert up["pre_upgrade_estimated_cost_inr"] == base["total_estimated_cost_inr"]
    assert len(up["upgrade_notes"]) >= 1
    assert any(i["is_upgrade"] for i in up["item_breakdown"])
    assert any("study" in i["item"].lower() for i in up["item_breakdown"])
    total_check = round(sum(i["estimated_cost_inr"] for i in up["item_breakdown"]), 2)
    assert abs(total_check - up["total_estimated_cost_inr"]) < 0.01


def test_budget_items_include_honest_price_source_and_exact_calculation(client, auth_headers):
    from app.schemas.budget_schema import PriceSourceInfo

    resp = client.post(
        "/api/design/estimate-budget",
        json={
            "room_type": "bedroom",
            "dimensions": {"length": 12, "width": 10, "height": 9, "unit": "ft"},
            "budget_inr": 60000,
            "furniture_preferences": ["study desk"],
            "use_remaining_budget": True,
        },
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["item_breakdown"]) >= 8

    for item in body["item_breakdown"]:
        assert item["specification"]
        assert item["quantity"] > 0
        assert item["unit"]
        assert item["unit_price_inr"] is not None
        assert item["calculation_formula"]
        recomputed = round(
            item["quantity"] * item["unit_price_inr"]
            + item["additional_cost_inr"]
            + item["tax_or_delivery_inr"]
            + item["rounding_adjustment_inr"],
            2,
        )
        assert abs(recomputed - item["estimated_cost_inr"]) < 0.02

        src = item["price_source"]
        # Must NEVER fabricate supplier quotations, URLs, or verification dates
        assert src["verification_status"] == "indicative_estimate"
        assert src["supplier_name"] is None
        assert src["product_reference"] is None
        assert src["source_url"] is None
        assert src["last_verified_date"] is None
        assert src["applicable_location"]

    # Schema also supports genuine verified sources when evidence is stored
    verified = PriceSourceInfo(
        supplier_name="Example Verified Store",
        product_reference="QT-2026-001",
        source_url="https://example.com/quote",
        verification_status="verified_supplier_quotation",
        last_verified_date="2026-12-20",
        applicable_location="Bengaluru, India",
    )
    assert verified.verification_status == "verified_supplier_quotation"


def test_redesign_prompt_locks_room_type_and_prevents_cross_room_drift():
    dims = RoomDimensions(length=12, width=10, height=9, unit="ft")

    kitchen_prompt = build_redesign_prompt(
        ImageGenerationRequest(
            image_id="dummy",
            design_style="Modern Indian",
            room_type="kitchen",
            dimensions=dims,
            budget_inr=60000,
            strength=0.8,
        )
    )
    k_body, k_avoid = kitchen_prompt.split("Avoid:", 1)
    assert "EXACT uploaded kitchen" in k_body
    assert "bedding" not in k_body.lower()
    assert "sofa" not in k_body.lower()
    assert "bed, mattress" in k_avoid.lower()
    assert "sofa" in k_avoid.lower()

    bedroom_prompt = build_redesign_prompt(
        ImageGenerationRequest(
            image_id="dummy",
            design_style="Scandinavian",
            room_type="bedroom",
            dimensions=dims,
            budget_inr=60000,
            strength=0.8,
        )
    )
    b_body, b_avoid = bedroom_prompt.split("Avoid:", 1)
    assert "EXACT uploaded bedroom" in b_body
    assert "kitchen" not in b_body.lower()
    assert "sofa" not in b_body.lower()
    assert "kitchen cabinets" in b_avoid.lower()
    assert "sofa set" in b_avoid.lower()

    living_prompt = build_redesign_prompt(
        ImageGenerationRequest(
            image_id="dummy",
            design_style="Minimalist",
            room_type="living room",
            dimensions=dims,
            budget_inr=80000,
            strength=0.8,
        )
    )
    l_body, l_avoid = living_prompt.split("Avoid:", 1)
    assert "EXACT uploaded living room" in l_body
    assert "bedding" not in l_body.lower()
    assert "bed, mattress" in l_avoid.lower()
    assert "kitchen" in l_avoid.lower()
