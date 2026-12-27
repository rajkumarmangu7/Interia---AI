"""Tests for kitchen budget-tier differentiation (Rs.20K / Rs.60K / Rs.1L) and prompt accuracy."""

from app.schemas.budget_schema import RoomDimensions
from app.schemas.image_generation_schema import ImageGenerationRequest
from app.services.cost_estimation_service import (
    determine_budget_tier,
    estimate_renovation_budget,
)
from app.services.image_generation_service import build_redesign_prompt


def test_kitchen_budget_tiers_classify_distinctly_across_room_sizes():
    for l, w, h in ((10, 8, 9), (12, 10, 9), (15, 10, 9.5)):
        dims = RoomDimensions(length=l, width=w, height=h, unit="ft")
        t20 = determine_budget_tier(20000, dims.floor_area_sqft, room_type="kitchen")
        t60 = determine_budget_tier(60000, dims.floor_area_sqft, room_type="kitchen")
        t100 = determine_budget_tier(100000, dims.floor_area_sqft, room_type="kitchen")
        assert (t20, t60, t100) == ("ultra_budget", "mid_range", "premium"), (
            f"Kitchen {l}x{w} got {(t20, t60, t100)}"
        )


def test_kitchen_estimates_preserve_intended_tier_without_silent_downgrade():
    dims = RoomDimensions(length=10, width=8, height=9, unit="ft")
    ev20 = estimate_renovation_budget("kitchen", dims, 20000, use_remaining_budget=True)
    ev60 = estimate_renovation_budget("kitchen", dims, 60000, use_remaining_budget=True)
    ev100 = estimate_renovation_budget("kitchen", dims, 100000, use_remaining_budget=True)

    assert ev20.budget_tier == "ultra_budget"
    assert ev20.is_budget_compliant is True
    assert ev20.total_estimated_cost_inr <= 20000

    assert ev60.budget_tier == "mid_range"
    assert ev60.is_budget_compliant is True
    assert ev60.total_estimated_cost_inr <= 60000

    assert ev100.budget_tier == "premium"
    assert ev100.is_budget_compliant is True
    assert ev100.total_estimated_cost_inr <= 100000

    # Strict cost progression
    assert ev20.total_estimated_cost_inr < ev60.total_estimated_cost_inr < ev100.total_estimated_cost_inr


def test_kitchen_generation_prompts_use_distinct_kitchen_materials_no_bed_leak():
    dims = RoomDimensions(length=10, width=8, height=9, unit="ft")
    ev20 = estimate_renovation_budget("kitchen", dims, 20000, use_remaining_budget=True)
    ev60 = estimate_renovation_budget("kitchen", dims, 60000, use_remaining_budget=True)
    ev100 = estimate_renovation_budget("kitchen", dims, 100000, use_remaining_budget=True)

    p20 = build_redesign_prompt(
        ImageGenerationRequest(
            image_id="k1", design_style="Modern", room_type="kitchen",
            dimensions=dims, budget_inr=20000, budget_evaluation=ev20, strength=0.55,
        )
    )
    p60 = build_redesign_prompt(
        ImageGenerationRequest(
            image_id="k1", design_style="Modern", room_type="kitchen",
            dimensions=dims, budget_inr=60000, budget_evaluation=ev60, strength=0.55,
        )
    )
    p100 = build_redesign_prompt(
        ImageGenerationRequest(
            image_id="k1", design_style="Modern", room_type="kitchen",
            dimensions=dims, budget_inr=100000, budget_evaluation=ev100, strength=0.55,
        )
    )

    body20 = p20.split("Avoid:", 1)[0].lower()
    body60 = p60.split("Avoid:", 1)[0].lower()
    body100 = p100.split("Avoid:", 1)[0].lower()

    # Zero bedroom leakage into kitchen finish guides
    for b in (body20, body60, body100):
        assert "metal bed frame" not in b
        assert "bedding" not in b

    # Distinct tier materials
    assert "ultra-budget / basic kitchen finish" in body20
    assert "two-tone modular kitchen cabinetry" in body60
    assert "subway" in body60
    assert "premium modular kitchen transformation" in body100
    assert "handleless matte acrylic" in body100
    assert "quartz" in body100
    assert "no false ceiling" in body100
