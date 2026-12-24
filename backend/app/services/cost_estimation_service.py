"""Configurable Indian-market approximate renovation cost estimation & budget validation service.

All rates are approximate planning assumptions in INR (NOT exact supplier quotations).
Visual image generation cannot guarantee actual costs; cost compliance is validated here.
"""

import re
from typing import Dict, List, Optional, Tuple

from app.schemas.budget_schema import (
    BudgetAllocationItem,
    BudgetEvaluationResult,
    BudgetTier,
    CostBreakdownItem,
    RoomDimensions,
)

# ---------------------------------------------------------------------------
# Configurable Indian Market Approximate Unit Rates (INR)
# ---------------------------------------------------------------------------
DEFAULT_ROOM_DIMENSIONS: Dict[str, Tuple[float, float, float]] = {
    "bedroom": (12.0, 10.0, 9.0),
    "living room": (15.0, 12.0, 9.5),
    "kitchen": (10.0, 8.0, 9.0),
    "study room": (10.0, 9.0, 9.0),
    "dining room": (12.0, 10.0, 9.0),
    "other": (11.0, 10.0, 9.0),
}

# Painting cost per sq ft of paintable wall + ceiling (materials only)
PAINT_RATE_PER_SQFT_INR: Dict[BudgetTier, Tuple[float, str]] = {
    "ultra_budget": (10.0, "Economy distemper / basic interior emulsion (2 coats)"),
    "economy": (18.0, "Standard washable acrylic emulsion paint"),
    "mid_range": (28.0, "Premium matte emulsion with one subtle accent wall"),
    "premium": (45.0, "Designer luxury emulsion with textured feature wall"),
}

# Flooring options per sq ft of floor area (materials only)
FLOORING_RATE_PER_SQFT_INR: Dict[BudgetTier, Tuple[float, str]] = {
    "ultra_budget": (0.0, "Retain existing flooring; deep clean only"),
    "economy": (22.0, "Budget area rug / vinyl mat refresh over existing floor"),
    "mid_range": (75.0, "Standard SPC vinyl plank / laminate flooring"),
    "premium": (140.0, "Vitrified tile / engineered wood flooring"),
}

# Base furniture & storage estimates (INR) by room type and tier
FURNITURE_PACKAGE_INR: Dict[str, Dict[BudgetTier, List[Tuple[str, float, bool]]]] = {
    "bedroom": {
        "ultra_budget": [
            ("Engineered wood queen bed frame (basic)", 11000, False),
            ("Simple open shelving / fabric wardrobe", 4500, False),
            ("Compact side stool / shelf", 1800, True),
        ],
        "economy": [
            ("Engineered wood queen bed with storage", 18000, False),
            ("2-door laminate sliding/hinged wardrobe", 16000, False),
            ("Compact bedside table", 3500, True),
        ],
        "mid_range": [
            ("Solid/engineered wood bed with upholstered headboard", 32000, False),
            ("3-door modular laminate wardrobe", 38000, False),
            ("Pair of bedside tables & study corner", 12000, True),
        ],
        "premium": [
            ("Custom hardwood bed with tufted headboard", 58000, False),
            ("Full-height modular acrylic/veneer wardrobe", 75000, False),
            ("Custom bedside units & dressing console", 24000, True),
        ],
    },
    "living room": {
        "ultra_budget": [
            ("Budget 3-seater fabric sofa / futon", 13000, False),
            ("Compact laminate coffee table", 3000, False),
            ("Floating TV shelf panel", 3500, True),
        ],
        "economy": [
            ("3-seater fabric sofa", 22000, False),
            ("Engineered wood coffee table", 6000, False),
            ("Compact modular TV unit", 10000, True),
        ],
        "mid_range": [
            ("L-shape fabric sofa with cushions", 45000, False),
            ("Solid wood/metal coffee table + side table", 14000, False),
            ("Full TV console & open display shelving", 26000, True),
        ],
        "premium": [
            ("Designer sectional sofa + accent armchair", 85000, False),
            ("Marble-top / solid teak coffee table", 28000, False),
            ("Custom fluted-panel entertainment unit", 52000, True),
        ],
    },
    "kitchen": {
        "ultra_budget": [
            ("Modular metal/wire racks & wall shelf storage", 6500, False),
            ("Countertop organizer & spice rack", 2200, True),
        ],
        "economy": [
            ("Basic laminate base cabinet refurbishment", 24000, False),
            ("Open wall-mounted plate/spice shelving", 7000, True),
        ],
        "mid_range": [
            ("Semi-modular waterproof ply + laminate cabinets", 65000, False),
            ("Quartz/granite countertop upgrade", 22000, True),
        ],
        "premium": [
            ("Full modular acrylic kitchen cabinetry + soft-close", 130000, False),
            ("Engineered quartz countertop & tall pantry unit", 45000, True),
        ],
    },
    "study room": {
        "ultra_budget": [
            ("Compact engineered wood study desk", 4500, False),
            ("Basic ergonomic mesh chair", 3800, False),
            ("Wall-mounted 3-tier bookshelf", 2500, True),
        ],
        "economy": [
            ("Laminate study desk with drawer", 8500, False),
            ("Ergonomic mid-back office chair", 6500, False),
            ("Tall open laminate bookcase", 6000, True),
        ],
        "mid_range": [
            ("Custom wall-to-wall desk unit", 22000, False),
            ("Ergonomic high-back chair", 14000, False),
            ("Closed + open modular storage wall", 18000, True),
        ],
        "premium": [
            ("Custom veneer executive desk & credenza", 45000, False),
            ("Premium ergonomic chair", 28000, False),
            ("Floor-to-ceiling library shelving", 42000, True),
        ],
    },
    "dining room": {
        "ultra_budget": [
            ("Compact 4-seater metal/laminate dining set", 10000, False),
            ("Simple wall shelf / serving ledge", 2500, True),
        ],
        "economy": [
            ("4-seater engineered wood dining set", 18000, False),
            ("Compact sideboard cabinet", 8500, True),
        ],
        "mid_range": [
            ("6-seater solid wood dining set", 42000, False),
            ("Modular crockery cabinet", 22000, True),
        ],
        "premium": [
            ("Custom 6-seater stone/teak dining table + chairs", 78000, False),
            ("Fluted-glass bar & crockery console", 45000, True),
        ],
    },
    "other": {
        "ultra_budget": [
            ("Essential multi-purpose storage unit", 6000, False),
            ("Compact seating / utility table", 4000, True),
        ],
        "economy": [
            ("Modular laminate storage cabinet", 14000, False),
            ("Accent chair / compact table", 8000, True),
        ],
        "mid_range": [
            ("Custom storage + seating arrangement", 35000, False),
            ("Utility console table", 14000, True),
        ],
        "premium": [
            ("Bespoke cabinetry & seating suite", 70000, False),
            ("Designer accent console", 25000, True),
        ],
    },
}

# Materials, soft furnishings, curtains, and minimal decor (flat INR baseline scaled slightly by room size)
MATERIALS_AND_FURNISHINGS_INR: Dict[BudgetTier, Tuple[float, str]] = {
    "ultra_budget": (3000.0, "Basic polyester/cotton curtains, hardware, wall putty touch-ups"),
    "economy": (7500.0, "Ready-made cotton/linen curtains, rods, laminate/edge trims, cushions"),
    "mid_range": (18000.0, "Layered sheer + blackout curtains, textured upholstery, wood trim"),
    "premium": (38000.0, "Custom floor-to-ceiling drapery, wall paneling/louver accents, soft furnishings"),
}

LIGHTING_PACKAGE_INR: Dict[BudgetTier, Tuple[float, str]] = {
    "ultra_budget": (1800.0, "Energy-efficient warm LED tube/batten + basic LED bulbs"),
    "economy": (4500.0, "LED ceiling panel + 1 warm table/floor lamp"),
    "mid_range": (12000.0, "Recessed warm LED downlights + pendant/cove accent + lamp"),
    "premium": (28000.0, "Layered architectural lighting, pendant fixture, concealed cove strips, dimmers"),
}

LABOUR_PERCENT_OF_WORK: Dict[BudgetTier, float] = {
    "ultra_budget": 0.14,
    "economy": 0.16,
    "mid_range": 0.18,
    "premium": 0.20,
}

OTHER_EXPENSES_INR: Dict[BudgetTier, float] = {
    "ultra_budget": 1500.0,  # delivery, fasteners, minor electrical
    "economy": 3500.0,
    "mid_range": 7500.0,
    "premium": 15000.0,
}

CONTINGENCY_RATE = 0.08  # 8% planning buffer

CATEGORY_TARGET_SHARES: Dict[str, float] = {
    "furniture": 38.0,
    "materials": 10.0,
    "painting_and_wall_treatments": 12.0,
    "flooring": 8.0,
    "lighting": 7.0,
    "labour": 12.0,
    "other_expenses": 5.0,
    "contingency": 8.0,
}

TIER_ORDER: List[BudgetTier] = ["ultra_budget", "economy", "mid_range", "premium"]

TIER_LABELS: Dict[BudgetTier, str] = {
    "ultra_budget": "Ultra-Budget / Essentials Only",
    "economy": "Economy / Value-Focused",
    "mid_range": "Mid-Range / Balanced",
    "premium": "Premium / High-Finish",
}

TIER_MATERIAL_GUIDANCE: Dict[BudgetTier, str] = {
    "ultra_budget": (
        "Strictly low-cost practical makeover: retain existing flooring and structural fixtures, "
        "use basic emulsion/distemper wall paint, budget flat-pack/engineered wood or metal-frame furniture, "
        "simple warm LED batten/bulb lighting, basic cotton curtains, minimal uncluttered decor. "
        "NO luxury finishes, NO marble, NO chandelier, NO false ceiling, NO fluted wood wall paneling."
    ),
    "economy": (
        "Affordable Indian home renovation: standard washable emulsion paint, laminate engineered wood furniture, "
        "basic LED ceiling panel + one affordable lamp, ready-made cotton/linen curtains, budget woven rug "
        "over existing flooring, simple wall prints. Avoid Italian marble, teak veneer, ornate false ceilings, "
        "and designer chandeliers."
    ),
    "mid_range": (
        "Balanced mid-range finishes: matte emulsion with one subtle accent wall, modular laminate furniture "
        "with practical storage, SPC/laminate flooring or large textured rug, layered warm LED lighting with "
        "one simple pendant, sheer + blackout curtains, tasteful minimal accessories."
    ),
    "premium": (
        "Refined high-finish design within the specified budget: designer emulsion or restrained accent paneling, "
        "solid/engineered hardwood or quartz accents, vitrified tile or engineered wood flooring, layered warm "
        "architectural lighting, full-height tailored drapery, and curated focal decor."
    ),
}

ASSUMPTIONS_DISCLAIMER = (
    "Costs are approximate planning estimates in INR based on typical local Indian market rates "
    "(not exact supplier or contractor quotations). Actual prices vary by city, brand, and labour rates. "
    "Visual image generation illustrates style and mood only and cannot guarantee real-world renovation cost."
)


def _normalize_room_key(room_type: str) -> str:
    rt = (room_type or "").strip().lower()
    if "bed" in rt:
        return "bedroom"
    if "living" in rt or "hall" in rt or "lounge" in rt:
        return "living room"
    if "kitchen" in rt:
        return "kitchen"
    if "study" in rt or "office" in rt or "work" in rt:
        return "study room"
    if "dining" in rt:
        return "dining room"
    return "other"


def parse_budget_inr(budget_str: Optional[str]) -> Optional[float]:
    """Parse free-text INR budgets like '₹80,000', '1.5 lakh', 'Rs. 1,20,000', or '50k'."""
    if not budget_str:
        return None
    raw = budget_str.strip().lower().replace(",", "")
    # Reject explicit non-INR currency symbols so we don't misread USD as INR
    if "$" in raw or "usd" in raw or "€" in raw or "£" in raw:
        return None

    m_lakh = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac|lacs)\b", raw)
    if m_lakh:
        return float(m_lakh.group(1)) * 100_000.0
    m_k = re.search(r"(\d+(?:\.\d+)?)\s*k\b", raw)
    if m_k:
        return float(m_k.group(1)) * 1_000.0
    m_num = re.search(r"\d+(?:\.\d+)?", raw)
    if m_num:
        val = float(m_num.group(0))
        return val if val > 0 else None
    return None


def determine_budget_tier(budget_inr: float, floor_area_sqft: float) -> BudgetTier:
    """Classify INR renovation budget relative to room floor area (INR per sq ft)."""
    per_sqft = budget_inr / max(floor_area_sqft, 50.0)
    if per_sqft < 350 or budget_inr < 35_000:
        return "ultra_budget"
    if per_sqft < 850 or budget_inr < 95_000:
        return "economy"
    if per_sqft < 1700 or budget_inr < 220_000:
        return "mid_range"
    return "premium"


def _tier_to_item_tier(tier: BudgetTier) -> str:
    return "economy" if tier in ("ultra_budget", "economy") else ("standard" if tier == "mid_range" else "premium")


def _compute_items_for_tier(
    room_key: str,
    dimensions: RoomDimensions,
    tier: BudgetTier,
    include_optional: bool = True,
    include_flooring_replacement: bool = False,
    include_wardrobe_or_storage: bool = True,
) -> List[CostBreakdownItem]:
    floor_sqft = dimensions.floor_area_sqft
    wall_sqft = dimensions.wall_area_sqft
    size_factor = max(0.75, min(1.8, floor_sqft / 120.0))
    item_tier = _tier_to_item_tier(tier)

    items: List[CostBreakdownItem] = []

    # 1. Furniture & storage
    for name, base_cost, is_opt in FURNITURE_PACKAGE_INR[room_key][tier]:
        if is_opt and not include_optional:
            continue
        if not include_wardrobe_or_storage and ("wardrobe" in name.lower() or "storage" in name.lower() or "bookcase" in name.lower()):
            continue
        scaled_cost = round(base_cost * (0.9 + 0.1 * size_factor), -2)
        items.append(
            CostBreakdownItem(
                category="furniture",
                item=name,
                estimated_cost_inr=float(max(1000.0, scaled_cost)),
                basis_note=f"Approximate {tier.replace('_', ' ')} Indian market estimate (scaled for {floor_sqft:.0f} sq ft)",
                tier="essential" if not is_opt else item_tier,
                is_optional=is_opt,
            )
        )

    # 2. Painting & wall treatments (walls + ceiling approx)
    paint_rate, paint_desc = PAINT_RATE_PER_SQFT_INR[tier]
    paintable_sqft = wall_sqft + floor_sqft  # walls + ceiling
    paint_cost = round(paintable_sqft * paint_rate, -2)
    items.append(
        CostBreakdownItem(
            category="painting_and_wall_treatments",
            item=paint_desc,
            estimated_cost_inr=float(paint_cost),
            basis_note=f"~Rs. {paint_rate:.0f}/sq ft x {paintable_sqft:.0f} sq ft (walls + ceiling)",
            tier=item_tier,
            is_optional=False,
        )
    )

    # 3. Flooring
    if include_flooring_replacement and tier in ("ultra_budget", "economy"):
        fl_rate, fl_desc = 55.0, "Budget peel-and-stick vinyl plank flooring over existing base"
    else:
        fl_rate, fl_desc = FLOORING_RATE_PER_SQFT_INR[tier]
    fl_cost = round(floor_sqft * fl_rate, -2) if fl_rate > 0 else 0.0
    items.append(
        CostBreakdownItem(
            category="flooring",
            item=fl_desc,
            estimated_cost_inr=float(fl_cost),
            basis_note=(
                "Existing flooring retained (deep-clean only)"
                if fl_cost == 0
                else f"~Rs. {fl_rate:.0f}/sq ft x {floor_sqft:.0f} sq ft floor area"
            ),
            tier="essential" if fl_cost == 0 else item_tier,
            is_optional=(fl_cost > 0 and tier == "economy"),
        )
    )

    # 4. Materials, curtains & soft furnishings
    mat_base, mat_desc = MATERIALS_AND_FURNISHINGS_INR[tier]
    mat_cost = round(mat_base * size_factor, -2)
    items.append(
        CostBreakdownItem(
            category="materials",
            item=mat_desc,
            estimated_cost_inr=float(mat_cost),
            basis_note=f"Approximate materials, hardware & curtains package ({tier.replace('_', ' ')})",
            tier=item_tier,
            is_optional=False,
        )
    )

    # 5. Lighting
    light_base, light_desc = LIGHTING_PACKAGE_INR[tier]
    light_cost = round(light_base * (0.85 + 0.15 * size_factor), -2)
    items.append(
        CostBreakdownItem(
            category="lighting",
            item=light_desc,
            estimated_cost_inr=float(light_cost),
            basis_note=f"Fixtures & warm LED bulbs ({tier.replace('_', ' ')})",
            tier=item_tier,
            is_optional=False,
        )
    )

    # 6. Labour (painting, carpentry assembly, electrical fitting)
    work_subtotal = sum(i.estimated_cost_inr for i in items)
    labour_rate = LABOUR_PERCENT_OF_WORK[tier]
    labour_cost = round(work_subtotal * labour_rate, -2)
    items.append(
        CostBreakdownItem(
            category="labour",
            item="Painting, assembly, electrical & installation labour",
            estimated_cost_inr=float(labour_cost),
            basis_note=f"~{int(labour_rate * 100)}% of furniture/materials/work subtotal",
            tier="essential",
            is_optional=False,
        )
    )

    # 7. Other necessary expenses (delivery, consumables, minor repairs)
    other_cost = round(OTHER_EXPENSES_INR[tier] * size_factor, -2)
    items.append(
        CostBreakdownItem(
            category="other_expenses",
            item="Delivery, fasteners, putty/primer sundries & minor electrical",
            estimated_cost_inr=float(other_cost),
            basis_note="Estimated miscellaneous execution expenses",
            tier="essential",
            is_optional=False,
        )
    )

    # 8. Contingency buffer
    pre_contingency = sum(i.estimated_cost_inr for i in items)
    contingency_cost = round(pre_contingency * CONTINGENCY_RATE, -2)
    items.append(
        CostBreakdownItem(
            category="contingency",
            item="Planning contingency reserve",
            estimated_cost_inr=float(contingency_cost),
            basis_note=f"{int(CONTINGENCY_RATE * 100)}% buffer for price variance",
            tier="essential",
            is_optional=False,
        )
    )
    return items


def _build_category_allocation(
    user_budget_inr: float,
    items: List[CostBreakdownItem],
) -> List[BudgetAllocationItem]:
    totals_by_cat: Dict[str, float] = {k: 0.0 for k in CATEGORY_TARGET_SHARES}
    for item in items:
        totals_by_cat[item.category] = totals_by_cat.get(item.category, 0.0) + item.estimated_cost_inr

    allocations: List[BudgetAllocationItem] = []
    for cat, pct in CATEGORY_TARGET_SHARES.items():
        alloc_amt = round(user_budget_inr * (pct / 100.0), 2)
        est_amt = round(totals_by_cat.get(cat, 0.0), 2)
        allocations.append(
            BudgetAllocationItem(
                category=cat,
                allocated_percentage=pct,
                allocated_amount_inr=alloc_amt,
                estimated_amount_inr=est_amt,
                variance_inr=round(alloc_amt - est_amt, 2),
            )
        )
    return allocations


def estimate_renovation_budget(
    room_type: str,
    dimensions: RoomDimensions,
    budget_inr: float,
    include_flooring_replacement: bool = False,
    include_wardrobe_or_storage: bool = True,
) -> BudgetEvaluationResult:
    """Compute an approximate INR renovation estimate and automatically revise if over budget."""
    room_key = _normalize_room_key(room_type)
    requested_tier = determine_budget_tier(budget_inr, dimensions.floor_area_sqft)
    current_tier: BudgetTier = requested_tier
    revision_notes: List[str] = []

    initial_items = _compute_items_for_tier(
        room_key=room_key,
        dimensions=dimensions,
        tier=current_tier,
        include_optional=True,
        include_flooring_replacement=include_flooring_replacement,
        include_wardrobe_or_storage=include_wardrobe_or_storage,
    )
    initial_total = round(sum(i.estimated_cost_inr for i in initial_items), 2)

    best_items = initial_items
    best_total = initial_total
    was_revised = False

    if best_total > budget_inr:
        # Step 1: Drop optional furniture & keep same tier
        trimmed = _compute_items_for_tier(
            room_key=room_key,
            dimensions=dimensions,
            tier=current_tier,
            include_optional=False,
            include_flooring_replacement=include_flooring_replacement,
            include_wardrobe_or_storage=include_wardrobe_or_storage,
        )
        trimmed_total = round(sum(i.estimated_cost_inr for i in trimmed), 2)
        if trimmed_total < best_total:
            was_revised = True
            revision_notes.append(
                f"Removed optional/non-essential furniture items to reduce estimate from "
                f"Rs. {best_total:,.0f} to Rs. {trimmed_total:,.0f}."
            )
            best_items, best_total = trimmed, trimmed_total

    # Step 2: Step down material/finish tiers until compliant or ultra_budget reached
    tier_idx = TIER_ORDER.index(current_tier)
    while best_total > budget_inr and tier_idx > 0:
        tier_idx -= 1
        current_tier = TIER_ORDER[tier_idx]
        candidate = _compute_items_for_tier(
            room_key=room_key,
            dimensions=dimensions,
            tier=current_tier,
            include_optional=False,
            include_flooring_replacement=(False if current_tier == "ultra_budget" else include_flooring_replacement),
            include_wardrobe_or_storage=include_wardrobe_or_storage,
        )
        cand_total = round(sum(i.estimated_cost_inr for i in candidate), 2)
        was_revised = True
        revision_notes.append(
            f"Stepped finish/material tier down to '{current_tier.replace('_', ' ')}' "
            f"(new estimate: Rs. {cand_total:,.0f}; retained existing flooring where needed)."
        )
        best_items, best_total = candidate, cand_total

    # Step 3: If still over budget, drop optional flooring replacement explicitly
    if best_total > budget_inr and include_flooring_replacement:
        candidate = _compute_items_for_tier(
            room_key=room_key,
            dimensions=dimensions,
            tier=current_tier,
            include_optional=False,
            include_flooring_replacement=False,
            include_wardrobe_or_storage=include_wardrobe_or_storage,
        )
        cand_total = round(sum(i.estimated_cost_inr for i in candidate), 2)
        if cand_total < best_total:
            was_revised = True
            revision_notes.append(
                f"Deferred flooring replacement to retain existing floor (new estimate: Rs. {cand_total:,.0f})."
            )
            best_items, best_total = candidate, cand_total

    is_compliant = best_total <= budget_inr
    if is_compliant and not was_revised:
        validation_status = "within_budget"
    elif is_compliant and was_revised:
        validation_status = "revised_to_fit"
    else:
        validation_status = "insufficient_budget"
        shortfall = round(best_total - budget_inr, 2)
        revision_notes.append(
            f"Even at minimum essential scope ({current_tier.replace('_', ' ')}), estimated cost "
            f"(Rs. {best_total:,.0f}) exceeds your budget (Rs. {budget_inr:,.0f}) by Rs. {shortfall:,.0f}. "
            "Consider phasing the work (e.g., paint & lighting first) or increasing the budget."
        )

    return BudgetEvaluationResult(
        currency="INR",
        user_budget_inr=round(budget_inr, 2),
        budget_tier=current_tier,
        floor_area_sqft=dimensions.floor_area_sqft,
        wall_area_sqft=dimensions.wall_area_sqft,
        item_breakdown=best_items,
        category_allocation=_build_category_allocation(budget_inr, best_items),
        initial_estimated_cost_inr=initial_total,
        total_estimated_cost_inr=best_total,
        remaining_budget_inr=round(budget_inr - best_total, 2),
        budget_validation_status=validation_status,
        was_revised=was_revised,
        revision_notes=revision_notes,
        is_budget_compliant=is_compliant,
        assumptions_disclaimer=ASSUMPTIONS_DISCLAIMER,
    )


def build_budget_prompt_constraints(
    budget_inr: Optional[float],
    evaluation: Optional[BudgetEvaluationResult],
    dimensions: Optional[RoomDimensions] = None,
) -> str:
    """Build explicit budget & dimension constraints suitable for LLM and image-generation prompts."""
    parts: List[str] = []
    if dimensions:
        parts.append(f"Room dimensions: {dimensions.format_summary()}.")
    if budget_inr is not None and evaluation is not None:
        tier_label = TIER_LABELS[evaluation.budget_tier]
        parts.append(
            f"Renovation budget constraint: Rs. {budget_inr:,.0f} INR ({tier_label} tier; "
            f"estimated cost Rs. {evaluation.total_estimated_cost_inr:,.0f}, "
            f"status: {evaluation.budget_validation_status})."
        )
        parts.append(TIER_MATERIAL_GUIDANCE[evaluation.budget_tier])
    elif budget_inr is not None:
        area = dimensions.floor_area_sqft if dimensions else 120.0
        tier = determine_budget_tier(budget_inr, area)
        parts.append(f"Renovation budget constraint: Rs. {budget_inr:,.0f} INR ({TIER_LABELS[tier]} tier).")
        parts.append(TIER_MATERIAL_GUIDANCE[tier])
    return " ".join(parts)
