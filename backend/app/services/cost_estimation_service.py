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
    PhasedMakeoverOption,
    PriceSourceInfo,
    RoomDimensions,
)

DEFAULT_INDICATIVE_LOCATION = "India (general planning assumption; city rates vary)"


def _build_cost_item(
    *,
    category: str,
    item: str,
    estimated_cost_inr: float,
    basis_note: str,
    tier: str,
    is_optional: bool = False,
    is_upgrade: bool = False,
    specification: Optional[str] = None,
    quantity: float = 1.0,
    unit: str = "piece",
    unit_price_inr: Optional[float] = None,
    additional_cost_inr: float = 0.0,
    tax_or_delivery_inr: float = 0.0,
    product_id: Optional[str] = None,
    brand: Optional[str] = None,
    dimensions: Optional[str] = None,
    material_and_finish: Optional[str] = None,
    image_url: Optional[str] = None,
    gst_included_in_mrp: bool = False,
    gst_rate_pct: Optional[float] = None,
    delivery_cost_inr: Optional[float] = None,
    installation_cost_inr: Optional[float] = None,
    is_price_verified: bool = False,
    price_source: Optional[PriceSourceInfo] = None,
) -> CostBreakdownItem:
    """Construct a CostBreakdownItem with mathematically consistent pricing details and honest source metadata."""
    qty = round(float(quantity), 2) if quantity > 0 else 1.0
    unit_price = round(float(unit_price_inr), 2) if unit_price_inr is not None else round(float(estimated_cost_inr) / qty, 2)
    base_subtotal = round(qty * unit_price, 2)
    addl = round(float(additional_cost_inr), 2)
    tax_del = round(float(tax_or_delivery_inr), 2)
    rounding_adj = round(float(estimated_cost_inr) - (base_subtotal + addl + tax_del), 2)

    qty_str = f"{int(qty)}" if qty.is_integer() else f"{qty:.1f}"
    formula_parts = [f"{qty_str} {unit} × Rs. {unit_price:,.2f}"]
    if addl > 0:
        formula_parts.append(f"+ Rs. {addl:,.2f} addl.")
    if tax_del > 0:
        formula_parts.append(f"+ Rs. {tax_del:,.2f} tax/delivery")
    if abs(rounding_adj) >= 0.01:
        sign = "+" if rounding_adj > 0 else "-"
        formula_parts.append(f"{sign} Rs. {abs(rounding_adj):,.2f} rounding")
    formula = " ".join(formula_parts) + f" = Rs. {estimated_cost_inr:,.2f}"

    resolved_source = price_source or PriceSourceInfo(
        supplier_name=None,
        product_reference=None,
        source_url=None,
        verification_status="indicative_estimate",
        last_verified_date=None,
        applicable_location=DEFAULT_INDICATIVE_LOCATION,
    )

    return CostBreakdownItem(
        category=category,  # type: ignore[arg-type]
        item=item,
        estimated_cost_inr=float(estimated_cost_inr),
        basis_note=basis_note,
        tier=tier,  # type: ignore[arg-type]
        is_optional=is_optional,
        is_upgrade=is_upgrade,
        specification=specification or basis_note,
        quantity=qty,
        unit=unit,
        unit_price_inr=unit_price,
        additional_cost_inr=addl,
        tax_or_delivery_inr=tax_del,
        rounding_adjustment_inr=rounding_adj,
        calculation_formula=formula,
        product_id=product_id,
        brand=brand,
        dimensions=dimensions,
        material_and_finish=material_and_finish,
        image_url=image_url,
        gst_included_in_mrp=gst_included_in_mrp,
        gst_rate_pct=gst_rate_pct,
        delivery_cost_inr=delivery_cost_inr,
        installation_cost_inr=installation_cost_inr,
        is_price_verified=is_price_verified,
        price_source=resolved_source,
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
            ("Modular metal/wire racks & basic shutter repaint", 5500, False),
            ("Countertop organizer & spice rack", 1800, True),
        ],
        "economy": [
            ("Basic laminate base cabinet refurbishment", 16000, False),
            ("Open wall-mounted plate/spice shelving", 4500, True),
        ],
        "mid_range": [
            ("Two-tone matte/satin laminate modular cabinets & hardware", 21500, False),
            ("Modern subway backsplash & compact wall storage", 5500, True),
        ],
        "premium": [
            ("Handleless acrylic/wood-accent modular cabinetry + soft-close", 35000, False),
            ("Engineered quartz/marble-look countertop & tall pantry upgrade", 15000, True),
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
    "office": {
        "ultra_budget": [
            ("Compact laminate office work desk", 4800, False),
            ("Basic mesh task chair", 4000, False),
            ("Simple wall shelf / file organizer", 2200, True),
        ],
        "economy": [
            ("Modular office desk with drawer pedestal", 9500, False),
            ("Ergonomic mid-back office chair", 7000, False),
            ("Compact storage cabinet", 6500, True),
        ],
        "mid_range": [
            ("Wide modular executive work desk", 24000, False),
            ("Ergonomic high-back mesh chair", 15000, False),
            ("Closed filing & display cabinet", 18000, True),
        ],
        "premium": [
            ("Custom walnut/veneer executive desk & credenza", 48000, False),
            ("Flagship ergonomic office chair", 30000, False),
            ("Floor-to-ceiling modular office storage", 40000, True),
        ],
    },
    "bathroom": {
        "ultra_budget": [
            ("Compact wall mirror & basic shelf accessories", 2500, False),
            ("Towel rail, soap dispenser & organizer set", 1800, True),
        ],
        "economy": [
            ("Moisture-resistant laminate vanity cabinet", 9500, False),
            ("Framed mirror & chrome bathroom fittings", 4500, True),
        ],
        "mid_range": [
            ("Modular vanity unit with quartz/ceramic basin", 22000, False),
            ("LED backlit mirror & modern shower/faucet fittings", 12000, True),
        ],
        "premium": [
            ("Custom fluted/stone-top floating vanity & mirror cabinet", 42000, False),
            ("Premium brushed-brass/matte-black fixtures & glass partition", 26000, True),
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
    if "kitchen" in rt:
        return "kitchen"
    if any(k in rt for k in ("bath", "washroom", "restroom", "toilet", "shower", "wc")):
        return "bathroom"
    if "dining" in rt:
        return "dining room"
    if any(k in rt for k in ("bed", "dormitory", "dorm")):
        return "bedroom"
    if any(k in rt for k in ("office", "workspace", "workstation")):
        return "office"
    if any(k in rt for k in ("study", "library")):
        return "study room"
    if any(k in rt for k in ("living", "hall", "lounge", "parlor", "parlour", "sitting")):
        return "living room"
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


ROOM_COMPLEXITY_FACTOR: Dict[str, float] = {
    "kitchen": 1.00,
    "living room": 1.12,
    "dining room": 1.05,
    "bathroom": 1.00,
    "bedroom": 1.00,
    "study room": 0.90,
    "office": 0.95,
    "other": 1.00,
}


def determine_budget_tier(
    budget_inr: float,
    floor_area_sqft: float,
    room_type: str = "bedroom",
    include_flooring_replacement: bool = False,
    include_wardrobe_or_storage: bool = True,
) -> BudgetTier:
    """Classify INR renovation budget using budget, room area, room type, and scope of work.

    Calibrated so ₹20K, ₹60K, and ₹1L map to genuinely distinct quality tiers:
      - Bedroom (12x10 ft): ₹20K -> ultra_budget, ₹60K -> economy, ₹1L -> mid_range, ≥₹1.65L -> premium
      - Kitchen (typical 60-160 sq ft surface/modular makeover):
          ₹20K -> ultra_budget, ₹60K -> mid_range, ₹1L -> premium
    """
    room_key = _normalize_room_key(room_type)
    room_factor = ROOM_COMPLEXITY_FACTOR.get(room_key, 1.0)
    scope_factor = 1.0
    if include_flooring_replacement:
        scope_factor += 0.15
    if include_wardrobe_or_storage:
        scope_factor += 0.08
    else:
        scope_factor -= 0.12

    effective_area = max(floor_area_sqft, 60.0) * room_factor * scope_factor
    eff_per_sqft = budget_inr / effective_area

    if room_key == "kitchen":
        if budget_inr < 35_000 or eff_per_sqft < 220:
            return "ultra_budget"
        if budget_inr < 50_000 or eff_per_sqft < 310:
            return "economy"
        if budget_inr < 85_000 or eff_per_sqft < 520:
            return "mid_range"
        return "premium"

    if room_key == "living room":
        # Typical Indian living rooms (140-220 sq ft) should still differentiate ₹20K / ₹60K / ₹1L cleanly.
        if budget_inr < 35_000 or eff_per_sqft < 180:
            return "ultra_budget"
        if budget_inr < 85_000 or eff_per_sqft < 390:
            return "economy"
        if budget_inr < 165_000 or eff_per_sqft < 760:
            return "mid_range"
        return "premium"

    if eff_per_sqft < 280 or budget_inr < 35_000:
        return "ultra_budget"
    if eff_per_sqft < 650 or budget_inr < 85_000:
        return "economy"
    if eff_per_sqft < 1200 or budget_inr < 165_000:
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
        scaled_cost = float(max(1000.0, round(base_cost * (0.9 + 0.1 * size_factor), -2)))
        items.append(
            _build_cost_item(
                category="furniture",
                item=name,
                estimated_cost_inr=scaled_cost,
                basis_note=f"Approximate {tier.replace('_', ' ')} Indian market estimate (scaled for {floor_sqft:.0f} sq ft)",
                specification=f"{name}; {tier.replace('_', ' ')} Indian-market room package sized for {floor_sqft:.0f} sq ft",
                tier="essential" if not is_opt else item_tier,
                is_optional=is_opt,
                quantity=1.0,
                unit="piece",
                unit_price_inr=scaled_cost,
            )
        )

    # 2. Painting & wall treatments (walls + ceiling approx)
    paint_rate, paint_desc = PAINT_RATE_PER_SQFT_INR[tier]
    paintable_sqft = round(wall_sqft + floor_sqft, 1)  # walls + ceiling
    paint_cost = float(round(paintable_sqft * paint_rate, -2))
    items.append(
        _build_cost_item(
            category="painting_and_wall_treatments",
            item=paint_desc,
            estimated_cost_inr=paint_cost,
            basis_note=f"~Rs. {paint_rate:.0f}/sq ft x {paintable_sqft:.1f} sq ft (walls + ceiling)",
            specification=f"{paint_desc} covering net wall area ({wall_sqft:.1f} sq ft) + ceiling ({floor_sqft:.1f} sq ft); materials only (labour listed separately)",
            tier=item_tier,
            is_optional=False,
            quantity=paintable_sqft,
            unit="sqft",
            unit_price_inr=paint_rate,
        )
    )

    # 3. Flooring
    if include_flooring_replacement and tier in ("ultra_budget", "economy"):
        fl_rate, fl_desc = 55.0, "Budget peel-and-stick vinyl plank flooring over existing base"
    elif room_key == "kitchen" and not include_flooring_replacement:
        # Kitchen surface/cabinet makeover budgets retain existing tile flooring by default
        fl_rate, fl_desc = 0.0, "Retain existing kitchen floor tiles; deep clean & regrout only"
    else:
        fl_rate, fl_desc = FLOORING_RATE_PER_SQFT_INR[tier]
    fl_area = round(floor_sqft, 1)
    fl_cost = float(round(fl_area * fl_rate, -2)) if fl_rate > 0 else 0.0
    items.append(
        _build_cost_item(
            category="flooring",
            item=fl_desc,
            estimated_cost_inr=fl_cost,
            basis_note=(
                "Existing flooring retained (deep-clean only)"
                if fl_cost == 0
                else f"~Rs. {fl_rate:.0f}/sq ft x {fl_area:.1f} sq ft floor area"
            ),
            specification=(
                f"Existing floor retained over {fl_area:.1f} sq ft (no material replacement cost)"
                if fl_cost == 0
                else f"{fl_desc} over {fl_area:.1f} sq ft floor area (materials only; installation in labour row)"
            ),
            tier="essential" if fl_cost == 0 else item_tier,
            is_optional=(fl_cost > 0 and tier == "economy"),
            quantity=fl_area,
            unit="sqft",
            unit_price_inr=fl_rate,
        )
    )

    # 4. Materials, backsplash/hardware (kitchens do NOT use bedroom floor-to-ceiling drapery!)
    if room_key == "kitchen":
        kitchen_mat_map: Dict[BudgetTier, Tuple[float, str]] = {
            "ultra_budget": (1500.0, "Cabinet hinges/handles, silicone sealant & putty touch-ups"),
            "economy": (3200.0, "Brushed-steel handles, basic backsplash trim & wall prep sundries"),
            "mid_range": (4800.0, "Modern subway tile backsplash materials, matte-black pulls & edge trims"),
            "premium": (7500.0, "Full-height marble-look backsplash materials, soft-close hardware & brushed-brass pulls"),
        }
        mat_base, mat_desc = kitchen_mat_map[tier]
    else:
        mat_base, mat_desc = MATERIALS_AND_FURNISHINGS_INR[tier]
    mat_cost = float(round(mat_base * size_factor, -2))
    items.append(
        _build_cost_item(
            category="materials",
            item=mat_desc,
            estimated_cost_inr=mat_cost,
            basis_note=f"Approximate materials, hardware & trim package ({tier.replace('_', ' ')})",
            specification=f"{mat_desc}; sized for {floor_sqft:.0f} sq ft room",
            tier=item_tier,
            is_optional=False,
            quantity=1.0,
            unit="package",
            unit_price_inr=mat_cost,
        )
    )

    # 5. Lighting
    if room_key == "kitchen":
        kitchen_light_map: Dict[BudgetTier, Tuple[float, str]] = {
            "ultra_budget": (1200.0, "Warm LED tube/batten task light"),
            "economy": (2600.0, "LED ceiling panel + compact counter task light"),
            "mid_range": (4500.0, "Warm under-cabinet LED strip + modern ceiling fixture"),
            "premium": (8500.0, "Layered under-cabinet LED task strips + warm pendant/flush fixture"),
        }
        light_base, light_desc = kitchen_light_map[tier]
    else:
        light_base, light_desc = LIGHTING_PACKAGE_INR[tier]
    light_cost = float(round(light_base * (0.85 + 0.15 * size_factor), -2))
    items.append(
        _build_cost_item(
            category="lighting",
            item=light_desc,
            estimated_cost_inr=light_cost,
            basis_note=f"Fixtures & warm LED bulbs ({tier.replace('_', ' ')})",
            specification=f"{light_desc}; supply estimate (fitting covered in labour row)",
            tier=item_tier,
            is_optional=False,
            quantity=1.0,
            unit="set",
            unit_price_inr=light_cost,
        )
    )

    # 6. Labour (painting, carpentry assembly, electrical fitting)
    work_subtotal = sum(i.estimated_cost_inr for i in items)
    labour_rate = LABOUR_PERCENT_OF_WORK[tier]
    labour_cost = float(round(work_subtotal * labour_rate, -2))
    items.append(
        _build_cost_item(
            category="labour",
            item="Painting, assembly, electrical & installation labour",
            estimated_cost_inr=labour_cost,
            basis_note=f"~{int(labour_rate * 100)}% of furniture/materials/work subtotal",
            specification=f"Combined local labour allowance at {int(labour_rate * 100)}% of Rs. {work_subtotal:,.0f} core subtotal",
            tier="essential",
            is_optional=False,
            quantity=1.0,
            unit="job",
            unit_price_inr=labour_cost,
        )
    )

    # 7. Other necessary expenses (delivery, consumables, minor repairs)
    if room_key == "kitchen":
        kitchen_other_map: Dict[BudgetTier, float] = {
            "ultra_budget": 1000.0,
            "economy": 2000.0,
            "mid_range": 3000.0,
            "premium": 4500.0,
        }
        other_cost = float(round(kitchen_other_map[tier] * size_factor, -2))
    else:
        other_cost = float(round(OTHER_EXPENSES_INR[tier] * size_factor, -2))
    items.append(
        _build_cost_item(
            category="other_expenses",
            item="Delivery, fasteners, putty/primer sundries & minor electrical",
            estimated_cost_inr=other_cost,
            basis_note="Estimated miscellaneous execution expenses",
            specification="Covers local delivery, fasteners, wall putty/primer sundries, and minor electrical consumables",
            tier="essential",
            is_optional=False,
            quantity=1.0,
            unit="lot",
            unit_price_inr=other_cost,
        )
    )

    # 8. Contingency buffer
    pre_contingency = sum(i.estimated_cost_inr for i in items)
    contingency_cost = float(round(pre_contingency * CONTINGENCY_RATE, -2))
    items.append(
        _build_cost_item(
            category="contingency",
            item="Planning contingency reserve",
            estimated_cost_inr=contingency_cost,
            basis_note=f"{int(CONTINGENCY_RATE * 100)}% buffer for price variance",
            specification=f"{int(CONTINGENCY_RATE * 100)}% reserve on Rs. {pre_contingency:,.0f} subtotal for city/brand variance",
            tier="essential",
            is_optional=False,
            quantity=1.0,
            unit="reserve",
            unit_price_inr=contingency_cost,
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


def _extract_customer_addon_candidates(
    furniture_preferences: Optional[List[str]],
    additional_instructions: Optional[str],
    existing_items: List[CostBreakdownItem],
) -> List[Tuple[str, str, float, str]]:
    """Detect affordable add-on items requested by the customer that aren't already in the base list.

    Returns list of (category, item_name, base_cost_inr, basis_note).
    """
    combined = " ".join(
        [*(furniture_preferences or []), additional_instructions or ""]
    ).strip().lower()
    if not combined:
        return []

    existing_text = " ".join(i.item.lower() for i in existing_items)
    catalog: List[Tuple[Tuple[str, ...], str, str, float, str]] = [
        (("study desk", "work desk", "study table", "computer desk", "desk"), "furniture", "Compact laminate study / work desk", 5500.0, "Requested in customer preferences"),
        (("office chair", "ergonomic chair", "study chair", "accent chair", "armchair"), "furniture", "Ergonomic study / accent chair", 4500.0, "Requested in customer preferences"),
        (("bookshelf", "bookcase", "wall shelf", "floating shelf", "display rack"), "furniture", "Wall-mounted bookshelf / display ledge", 2800.0, "Requested in customer preferences"),
        (("dresser", "dressing table", "vanity", "full-length mirror", "mirror"), "furniture", "Wall-mounted dressing mirror & compact ledge", 3500.0, "Requested in customer preferences"),
        (("bedside", "nightstand", "side table"), "furniture", "Compact bedside / side table", 2800.0, "Requested in customer preferences"),
        (("tv unit", "media unit", "tv shelf", "entertainment"), "furniture", "Compact wall-mounted TV console panel", 5500.0, "Requested in customer preferences"),
        (("reading nook", "floor lamp", "table lamp", "reading lamp"), "lighting", "Warm task / floor reading lamp", 2400.0, "Requested in customer instructions"),
        (("plant", "greenery", "planter", "indoor plants"), "materials", "Indoor planters & greenery styling pack", 1800.0, "Requested in customer instructions"),
        (("wall art", "painting", "frames", "poster", "gallery wall", "decor"), "materials", "Minimal framed wall art & accent cushions", 2200.0, "Requested in customer instructions"),
        (("blackout", "sheer curtain", "blinds"), "materials", "Upgraded blackout/sheer window drapery", 3800.0, "Requested in customer instructions"),
    ]

    additions: List[Tuple[str, str, float, str]] = []
    for keywords, cat, label, cost, note in catalog:
        if any(kw in combined for kw in keywords):
            # Avoid duplicating items already covered in the base list
            short_tokens = [kw.split()[-1] for kw in keywords]
            if any(tok in existing_text for tok in short_tokens if len(tok) >= 4):
                continue
            additions.append((cat, label, cost, note))
    return additions


def _recalculate_overheads(
    items: List[CostBreakdownItem],
    tier: BudgetTier,
    size_factor: float,
) -> List[CostBreakdownItem]:
    """Strip and deterministically recompute labour, other expenses, and contingency."""
    core = [
        i.model_copy(deep=True)
        for i in items
        if i.category not in ("labour", "other_expenses", "contingency")
    ]
    work_subtotal = sum(i.estimated_cost_inr for i in core)
    labour_rate = LABOUR_PERCENT_OF_WORK[tier]
    labour_cost = round(work_subtotal * labour_rate, -2)
    core.append(
        _build_cost_item(
            category="labour",
            item="Painting, assembly, electrical & installation labour",
            estimated_cost_inr=float(labour_cost),
            basis_note=f"~{int(labour_rate * 100)}% of furniture/materials/work subtotal",
            specification=f"Combined local labour allowance at {int(labour_rate * 100)}% of Rs. {work_subtotal:,.0f} core subtotal",
            tier="essential",
            is_optional=False,
            quantity=1.0,
            unit="job",
            unit_price_inr=float(labour_cost),
        )
    )
    other_cost = round(OTHER_EXPENSES_INR[tier] * size_factor, -2)
    core.append(
        _build_cost_item(
            category="other_expenses",
            item="Delivery, fasteners, putty/primer sundries & minor electrical",
            estimated_cost_inr=float(other_cost),
            basis_note="Estimated miscellaneous execution expenses",
            specification="Covers local delivery, fasteners, wall putty/primer sundries, and minor electrical consumables",
            tier="essential",
            is_optional=False,
            quantity=1.0,
            unit="lot",
            unit_price_inr=float(other_cost),
        )
    )
    pre_contingency = sum(i.estimated_cost_inr for i in core)
    contingency_cost = round(pre_contingency * CONTINGENCY_RATE, -2)
    core.append(
        _build_cost_item(
            category="contingency",
            item="Planning contingency reserve",
            estimated_cost_inr=float(contingency_cost),
            basis_note=f"{int(CONTINGENCY_RATE * 100)}% buffer for price variance",
            specification=f"{int(CONTINGENCY_RATE * 100)}% reserve on Rs. {pre_contingency:,.0f} subtotal for city/brand variance",
            tier="essential",
            is_optional=False,
            quantity=1.0,
            unit="reserve",
            unit_price_inr=float(contingency_cost),
        )
    )
    return core


def _items_total(items: List[CostBreakdownItem]) -> float:
    return round(sum(i.estimated_cost_inr for i in items), 2)


def _replace_single_category(
    items: List[CostBreakdownItem],
    category: str,
    new_item: CostBreakdownItem,
) -> List[CostBreakdownItem]:
    updated = [i.model_copy(deep=True) for i in items if i.category != category]
    updated.append(new_item)
    return updated


def _infer_effective_tier(items: List[CostBreakdownItem], fallback_tier: BudgetTier) -> BudgetTier:
    """Derive a truthful finish tier after progressive upgrades are applied."""
    score_map = {"essential": 0, "economy": 1, "standard": 2, "premium": 3}
    # Count main finish categories (paint, lighting, materials, flooring)
    finish_cats = [
        i for i in items if i.category in ("painting_and_wall_treatments", "lighting", "materials")
    ]
    if not finish_cats:
        return fallback_tier
    avg = sum(score_map.get(i.tier, 1) for i in finish_cats) / len(finish_cats)
    if avg >= 2.6:
        return "premium"
    if avg >= 1.65:
        return "mid_range"
    if any(i.is_upgrade for i in items) and fallback_tier == "ultra_budget" and avg >= 0.9:
        return "economy"
    return fallback_tier


def _run_remaining_budget_upgrades(
    *,
    room_key: str,
    dimensions: RoomDimensions,
    base_tier: BudgetTier,
    base_items: List[CostBreakdownItem],
    budget_inr: float,
    include_wardrobe_or_storage: bool,
    furniture_preferences: Optional[List[str]],
    additional_instructions: Optional[str],
) -> Tuple[List[CostBreakdownItem], List[str], BudgetTier]:
    """Greedily apply high-value, customer-aligned upgrades within the remaining INR budget."""
    floor_sqft = dimensions.floor_area_sqft
    wall_sqft = dimensions.wall_area_sqft
    paintable_sqft = wall_sqft + floor_sqft
    size_factor = max(0.75, min(1.8, floor_sqft / 120.0))

    items = [i.model_copy(deep=True) for i in base_items]
    notes: List[str] = []
    current_total = _items_total(items)

    def try_apply(candidate_core: List[CostBreakdownItem], label: str) -> bool:
        nonlocal items, current_total
        recomputed = _recalculate_overheads(candidate_core, base_tier, size_factor)
        new_total = _items_total(recomputed)
        if new_total <= budget_inr and new_total > current_total:
            delta = new_total - current_total
            items = recomputed
            current_total = new_total
            notes.append(f"{label} (+Rs. {delta:,.0f} incl. labour & contingency)")
            return True
        return False

    # 1. Customer-requested add-on furniture/items (highest priority!)
    addon_candidates = _extract_customer_addon_candidates(
        furniture_preferences=furniture_preferences,
        additional_instructions=additional_instructions,
        existing_items=items,
    )
    for cat, name, base_cost, basis in addon_candidates:
        cost = float(max(1000.0, round(base_cost * (0.9 + 0.1 * size_factor), -2)))
        candidate = [i.model_copy(deep=True) for i in items]
        unit_name = "piece" if cat == "furniture" else ("set" if cat == "lighting" else "package")
        candidate.append(
            _build_cost_item(
                category=cat,
                item=name,
                estimated_cost_inr=cost,
                basis_note=f"{basis} (funded from remaining budget)",
                specification=f"{name}; {basis.lower()}",
                tier="economy" if base_tier == "ultra_budget" else _tier_to_item_tier(base_tier),
                is_optional=False,
                is_upgrade=True,
                quantity=1.0,
                unit=unit_name,
                unit_price_inr=cost,
            )
        )
        try_apply(candidate, f"Added requested '{name}'")

    # 2. Restore optional furniture from current tier if it was dropped during revision
    existing_names = {i.item.lower() for i in items}
    for name, base_cost, is_opt in FURNITURE_PACKAGE_INR[room_key][base_tier]:
        if not is_opt or name.lower() in existing_names:
            continue
        if not include_wardrobe_or_storage and ("wardrobe" in name.lower() or "storage" in name.lower()):
            continue
        scaled_cost = float(max(1000.0, round(base_cost * (0.9 + 0.1 * size_factor), -2)))
        candidate = [i.model_copy(deep=True) for i in items]
        candidate.append(
            _build_cost_item(
                category="furniture",
                item=name,
                estimated_cost_inr=scaled_cost,
                basis_note="Restored optional item using remaining budget",
                specification=f"{name}; restored {base_tier.replace('_', ' ')} item funded from remaining budget",
                tier=_tier_to_item_tier(base_tier),
                is_optional=True,
                is_upgrade=True,
                quantity=1.0,
                unit="piece",
                unit_price_inr=scaled_cost,
            )
        )
        try_apply(candidate, f"Added '{name}'")

    # 3. Progressive finish upgrades (paint -> lighting -> curtains/materials -> flooring)
    start_idx = TIER_ORDER.index(base_tier)
    for target_idx in range(start_idx + 1, len(TIER_ORDER)):
        next_tier = TIER_ORDER[target_idx]
        next_item_tier = _tier_to_item_tier(next_tier)

        # Wall paint upgrade
        paint_rate, paint_desc = PAINT_RATE_PER_SQFT_INR[next_tier]
        paint_qty = round(paintable_sqft, 1)
        paint_cost = float(round(paint_qty * paint_rate, -2))
        cur_paint = next((i for i in items if i.category == "painting_and_wall_treatments"), None)
        if cur_paint and paint_cost > cur_paint.estimated_cost_inr:
            cand = _replace_single_category(
                items,
                "painting_and_wall_treatments",
                _build_cost_item(
                    category="painting_and_wall_treatments",
                    item=paint_desc,
                    estimated_cost_inr=paint_cost,
                    basis_note=f"Upgraded to {next_tier.replace('_', ' ')} (~Rs. {paint_rate:.0f}/sq ft x {paint_qty:.1f} sq ft)",
                    specification=f"{paint_desc} covering net walls ({wall_sqft:.1f} sq ft) + ceiling ({floor_sqft:.1f} sq ft); upgraded from remaining budget",
                    tier=next_item_tier,
                    is_optional=False,
                    is_upgrade=True,
                    quantity=paint_qty,
                    unit="sqft",
                    unit_price_inr=paint_rate,
                ),
            )
            try_apply(cand, f"Upgraded wall paint to '{paint_desc}'")

        # Lighting upgrade
        light_base, light_desc = LIGHTING_PACKAGE_INR[next_tier]
        light_cost = float(round(light_base * (0.85 + 0.15 * size_factor), -2))
        cur_light = next((i for i in items if i.category == "lighting"), None)
        if cur_light and light_cost > cur_light.estimated_cost_inr:
            cand = _replace_single_category(
                items,
                "lighting",
                _build_cost_item(
                    category="lighting",
                    item=light_desc,
                    estimated_cost_inr=light_cost,
                    basis_note=f"Upgraded lighting ({next_tier.replace('_', ' ')})",
                    specification=f"{light_desc}; upgraded supply estimate (fitting covered in labour row)",
                    tier=next_item_tier,
                    is_optional=False,
                    is_upgrade=True,
                    quantity=1.0,
                    unit="set",
                    unit_price_inr=light_cost,
                ),
            )
            try_apply(cand, f"Upgraded lighting to '{light_desc}'")

        # Curtains & materials upgrade
        mat_base, mat_desc = MATERIALS_AND_FURNISHINGS_INR[next_tier]
        mat_cost = float(round(mat_base * size_factor, -2))
        cur_mat = next((i for i in items if i.category == "materials"), None)
        if cur_mat and mat_cost > cur_mat.estimated_cost_inr:
            cand = _replace_single_category(
                items,
                "materials",
                _build_cost_item(
                    category="materials",
                    item=mat_desc,
                    estimated_cost_inr=mat_cost,
                    basis_note=f"Upgraded materials & curtains ({next_tier.replace('_', ' ')})",
                    specification=f"{mat_desc}; upgraded package sized for {floor_sqft:.0f} sq ft room",
                    tier=next_item_tier,
                    is_optional=False,
                    is_upgrade=True,
                    quantity=1.0,
                    unit="package",
                    unit_price_inr=mat_cost,
                ),
            )
            try_apply(cand, f"Upgraded curtains & materials to '{next_tier.replace('_', ' ')}'")

        # Flooring / rug upgrade
        fl_rate, fl_desc = FLOORING_RATE_PER_SQFT_INR[next_tier]
        fl_qty = round(floor_sqft, 1)
        fl_cost = float(round(fl_qty * fl_rate, -2))
        cur_fl = next((i for i in items if i.category == "flooring"), None)
        if cur_fl and fl_cost > cur_fl.estimated_cost_inr:
            cand = _replace_single_category(
                items,
                "flooring",
                _build_cost_item(
                    category="flooring",
                    item=fl_desc,
                    estimated_cost_inr=fl_cost,
                    basis_note=f"Upgraded flooring (~Rs. {fl_rate:.0f}/sq ft x {fl_qty:.1f} sq ft)",
                    specification=f"{fl_desc} over {fl_qty:.1f} sq ft floor area; upgraded from remaining budget",
                    tier=next_item_tier,
                    is_optional=False,
                    is_upgrade=True,
                    quantity=fl_qty,
                    unit="sqft",
                    unit_price_inr=fl_rate,
                ),
            )
            try_apply(cand, f"Upgraded flooring to '{fl_desc}'")

        # Upgrade primary furniture package if remaining buffer covers it cleanly
        if target_idx == start_idx + 1:
            non_furn = [i.model_copy(deep=True) for i in items if i.category != "furniture"]
            upgraded_furn: List[CostBreakdownItem] = []
            for name, f_cost, is_opt in FURNITURE_PACKAGE_INR[room_key][next_tier]:
                if is_opt:
                    continue
                if not include_wardrobe_or_storage and ("wardrobe" in name.lower() or "storage" in name.lower() or "bookcase" in name.lower()):
                    continue
                scaled = float(max(1000.0, round(f_cost * (0.9 + 0.1 * size_factor), -2)))
                upgraded_furn.append(
                    _build_cost_item(
                        category="furniture",
                        item=name,
                        estimated_cost_inr=scaled,
                        basis_note=f"Upgraded to {next_tier.replace('_', ' ')} tier using remaining budget",
                        specification=f"{name}; upgraded core furniture package ({next_tier.replace('_', ' ')})",
                        tier=next_item_tier,
                        is_optional=False,
                        is_upgrade=True,
                        quantity=1.0,
                        unit="piece",
                        unit_price_inr=scaled,
                    )
                )
            # Keep any customer-requested upgraded items already added
            extra_customer_furn = [
                i.model_copy(deep=True)
                for i in items
                if i.category == "furniture" and "Requested in customer preferences" in i.basis_note
            ]
            try_apply(
                non_furn + upgraded_furn + extra_customer_furn,
                f"Upgraded core furniture package to '{next_tier.replace('_', ' ')}' tier",
            )

    # 4. Finishing decor pack if a modest buffer still remains
    if budget_inr - current_total >= 3000 and not any("styling" in i.item.lower() for i in items):
        decor_cost = float(round(min(3500.0, max(1800.0, (budget_inr - current_total) * 0.45)), -2))
        cand = [i.model_copy(deep=True) for i in items]
        cand.append(
            _build_cost_item(
                category="materials",
                item="Framed wall art, cushion covers & indoor plant styling pack",
                estimated_cost_inr=decor_cost,
                basis_note="Finishing decor accents funded from remaining budget",
                specification="Minimal framed prints, accent cushion covers, and potted indoor plant styling pack",
                tier="economy" if base_tier == "ultra_budget" else _tier_to_item_tier(base_tier),
                is_optional=True,
                is_upgrade=True,
                quantity=1.0,
                unit="package",
                unit_price_inr=decor_cost,
            )
        )
        try_apply(cand, "Added finishing wall art, cushions & plant styling pack")

    effective_tier = _infer_effective_tier(items, base_tier)
    return items, notes, effective_tier


def _infer_line_item_subtype(item: CostBreakdownItem) -> Optional[str]:
    """Identify the exact semantic product subtype of a cost-breakdown row."""
    text = (item.item or "").lower()
    if item.category == "furniture":
        if any(k in text for k in ("wardrobe", "almirah", "closet")):
            return "wardrobe"
        if any(k in text for k in ("tv unit", "tv console", "tv shelf", "tv bench", "entertainment", "media unit")):
            return "tv_unit"
        if any(k in text for k in ("bedside", "nightstand", "side stool")):
            return "bedside_table"
        if any(k in text for k in ("bed frame", "queen bed", "king bed", "hardwood bed", "wood bed")):
            return "bed"
        if "sofa" in text or "sectional" in text or "futon" in text:
            return "sofa"
        if "dining" in text:
            return "dining_set"
        if "desk" in text or "study table" in text:
            return "desk"
        if any(k in text for k in ("rack", "shelv", "bookcase", "shelf", "cabinet")):
            return "shelving"
        return None
    if item.category == "painting_and_wall_treatments":
        return "paint"
    if item.category == "flooring":
        return "flooring"
    if item.category == "lighting":
        return "lamp"
    if item.category == "materials":
        if "curtain" in text or "drapery" in text:
            return "curtain"
        if "wall art" in text or "plant" in text or "styling" in text:
            return "wall_decor"
        return None
    return None


def _as_candidate_list(value: object) -> List[object]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _pick_best_validated_candidate(
    candidates: List[object],
    *,
    expected_subtype: str,
    target_cost_inr: float,
    allowed_units: set[str],
    min_ratio: float = 0.45,
    max_ratio: float = 1.80,
    prefer_cheapest: bool = False,
) -> Tuple[Optional[object], Optional[str]]:
    """Select the closest-priced semantically validated source matching subtype, unit, and price band.

    Returns (best_candidate_or_None, rejection_reason_if_none).
    """
    if not candidates:
        return None, None

    valid_pool: List[Tuple[float, object]] = []
    saw_subtype_mismatch = False
    saw_band_mismatch = False
    saw_unit_mismatch = False

    for rec in candidates:
        grounded = bool(getattr(rec, "grounded_url_confirmed", False)) or (
            getattr(rec, "verification_status", "unverified") != "unverified"
            and bool(getattr(rec, "source_url", None))
        )
        source_url = getattr(rec, "source_url", None)
        source_name = getattr(rec, "brand", None) or getattr(rec, "source_name", None)
        price = getattr(rec, "price_inr", None)
        unit = str(getattr(rec, "unit", "") or "").strip().lower()
        rec_subtype = getattr(rec, "item_subtype", None)
        rec_name = str(getattr(rec, "name", None) or getattr(rec, "item_name", "") or "").lower()
        rec_spec = str(getattr(rec, "material_and_finish", None) or getattr(rec, "specification", "") or "").lower()

        if not grounded or not source_url or not source_name or price is None or float(price) <= 0:
            continue
        if unit not in allowed_units:
            saw_unit_mismatch = True
            continue

        # Strict subtype verification (handles legacy records without item_subtype too!)
        if rec_subtype:
            if rec_subtype != expected_subtype:
                saw_subtype_mismatch = True
                continue
        else:
            combined = f"{rec_name} {rec_spec}"
            subtype_checks = {
                "bed": ("bed frame", "queen bed", "king bed", "bed with", "ottoman bed"),
                "sofa": ("sofa", "couch", "sectional", "loveseat"),
                "tv_unit": ("tv bench", "tv unit", "media unit", "tv stand"),
                "bedside_table": ("bedside table", "nightstand", "chest of 2 drawers"),
                "desk": ("desk", "study table"),
                "dining_set": ("dining",),
                "shelving": ("shelf", "shelving", "rack", "bookcase", "cabinet"),
                "wardrobe": ("wardrobe", "closet", "kleppstad", "nodeland"),
                "curtain": ("curtain", "sheer", "block-out", "blackout", "drape"),
                "rug": ("rug", "carpet", "flatwoven"),
                "lamp": ("lamp", "light", "led", "pendant", "bulb"),
                "wall_decor": ("frame", "vase", "mirror", "poster", "plant"),
                "paint": ("paint", "emulsion", "distemper"),
                "flooring": ("floor", "vinyl", "plank", "tile", "laminate"),
            }
            kws = subtype_checks.get(expected_subtype, ())
            if kws and not any(k in combined for k in kws):
                saw_subtype_mismatch = True
                continue
            # Hard reject known cross-sell traps even without rec_subtype
            if expected_subtype == "lamp" and "side table" in combined:
                saw_subtype_mismatch = True
                continue
            if expected_subtype == "bed" and any(x in combined for x in ("tray", "box", "side table")):
                saw_subtype_mismatch = True
                continue

        p = float(price)
        if target_cost_inr > 0 and not (target_cost_inr * min_ratio <= p <= target_cost_inr * max_ratio):
            saw_band_mismatch = True
            continue

        valid_pool.append((abs(p - target_cost_inr), rec))

    if valid_pool:
        if prefer_cheapest:
            valid_pool.sort(key=lambda pair: float(getattr(pair[1], "price_inr")))
        else:
            valid_pool.sort(key=lambda pair: pair[0])
        return valid_pool[0][1], None

    if saw_band_mismatch:
        return None, f"available online {expected_subtype} listing(s) fell outside the {min_ratio:.2f}x–{max_ratio:.2f}x tier price band"
    if saw_unit_mismatch:
        return None, f"available {expected_subtype} listing(s) used an incompatible unit"
    if saw_subtype_mismatch:
        return None, f"no semantically matching online {expected_subtype} listing found"
    return None, None


def _apply_researched_prices(
    items: List[CostBreakdownItem],
    researched_prices: Optional[Dict[str, object]],
    tier: BudgetTier,
    size_factor: float,
    budget_inr: Optional[float] = None,
) -> Tuple[List[CostBreakdownItem], int, List[str]]:
    """Deterministically apply semantically validated published online prices (Qty x Unit Price).

    Guarantees:
    - Matches ONLY exact subtype (never swaps a bed with a tray, sofa, or kitchen rack).
    - Enforces BOTH lower & upper price-band guards (never slashes a ₹18k bed to ₹1,990
      or blows out an ₹11k bed slot with ₹42,990).
    - For multi-part packages (like materials/curtains + hardware), splits out the matched
      curtain line item while preserving the hardware/putty/cushion balance so NO scope disappears!
    - Recalculates labour and contingency afterward deterministically.
    """
    if not researched_prices:
        return items, 0, []

    def _source_from_rec(rec: object) -> PriceSourceInfo:
        return PriceSourceInfo(
            supplier_name=getattr(rec, "brand", None) or getattr(rec, "source_name", None),
            product_reference=getattr(rec, "name", None) or getattr(rec, "item_name", None),
            source_url=getattr(rec, "source_url", None),
            verification_status="published_online_price",
            last_verified_date=getattr(rec, "verification_date", None) or getattr(rec, "date_researched", None),
            applicable_location=getattr(rec, "city_availability", None) or getattr(rec, "location", None),
        )

    def _rec_meta(rec: object) -> Dict[str, object]:
        return {
            "product_id": getattr(rec, "product_id", None),
            "brand": getattr(rec, "brand", None) or getattr(rec, "source_name", None),
            "dimensions": getattr(rec, "dimensions", None),
            "material_and_finish": getattr(rec, "material_and_finish", None),
            "image_url": getattr(rec, "image_url", None),
            "gst_included_in_mrp": bool(getattr(rec, "gst_included_in_mrp", False)),
            "gst_rate_pct": getattr(rec, "gst_rate_pct", None),
            "delivery_cost_inr": getattr(rec, "delivery_cost_inr", None),
            "installation_cost_inr": getattr(rec, "installation_cost_inr", None),
            "is_price_verified": True,
        }

    applied_count = 0
    notes: List[str] = []
    # Track working items greedily so EVERY accepted published substitution individually
    # keeps the recomputed project total (incl. labour & contingency) within budget_inr!
    base_was_compliant = budget_inr is not None and _items_total(items) <= budget_inr
    accepted_items: List[CostBreakdownItem] = [i.model_copy(deep=True) for i in items]
    insert_offset = 0

    for orig_idx, cur in enumerate(items):
        subtype = _infer_line_item_subtype(cur)
        if not subtype:
            continue

        # Map line-item subtype to pricing_research lookup keys
        if subtype == "wardrobe":
            candidates = _as_candidate_list(researched_prices.get("wardrobes_and_storage"))
            allowed_units = {"piece"}
        elif subtype == "shelving":
            candidates = (
                _as_candidate_list(researched_prices.get("wardrobes_and_storage"))
                + _as_candidate_list(researched_prices.get("furniture"))
            )
            allowed_units = {"piece"}
        elif subtype in ("bed", "sofa", "tv_unit", "bedside_table", "desk", "dining_set"):
            candidates = _as_candidate_list(researched_prices.get("furniture"))
            allowed_units = {"piece"}
        elif subtype == "paint":
            candidates = _as_candidate_list(researched_prices.get("paint_and_wall_treatments"))
            allowed_units = {"sqft"}
        elif subtype == "flooring":
            if cur.estimated_cost_inr == 0:
                continue
            candidates = _as_candidate_list(researched_prices.get("flooring"))
            allowed_units = {"sqft"}
        elif subtype == "lamp":
            candidates = _as_candidate_list(researched_prices.get("lighting"))
            allowed_units = {"set", "piece"}
        elif subtype == "curtain":
            candidates = _as_candidate_list(researched_prices.get("curtains_and_furnishings"))
            allowed_units = {"set", "package", "piece"}
        elif subtype == "wall_decor":
            candidates = _as_candidate_list(researched_prices.get("decor"))
            allowed_units = {"piece", "set"}
        else:
            candidates = []
            allowed_units = set()

        if not candidates:
            continue

        work_idx = orig_idx + insert_offset

        # Split multi-item materials package cleanly so a single ₹899 curtain NEVER wipes out hardware/putty/cushions!
        prefer_cheapest_now = (tier == "ultra_budget") or (not base_was_compliant)
        if subtype == "curtain":
            qty_curtain = 1.0 if (budget_inr is not None and budget_inr <= 25_000) or cur.estimated_cost_inr < 3_500 else 2.0
            per_set_target = max(600.0, cur.estimated_cost_inr * 0.28)
            best, reason = _pick_best_validated_candidate(
                candidates,
                expected_subtype="curtain",
                target_cost_inr=per_set_target,
                allowed_units=allowed_units,
                min_ratio=0.35,
                max_ratio=2.2,
                prefer_cheapest=prefer_cheapest_now,
            )
            if best is None:
                if reason:
                    notes.append(f"Kept indicative estimate for curtains: {reason}.")
                continue
            unit_p = round(float(getattr(best, "price_inr")), 2)
            curtain_total = float(round(qty_curtain * unit_p, 0))
            if curtain_total >= cur.estimated_cost_inr:
                curtain_total = float(round(unit_p, 0))
                qty_curtain = 1.0
            remainder = round(max(0.0, cur.estimated_cost_inr - curtain_total), 2)
            src_name = getattr(best, "brand", None) or getattr(best, "source_name")
            prod_name = getattr(best, "name", None) or getattr(best, "item_name")
            prod_spec = (
                getattr(best, "specification", None)
                or " · ".join(
                    p
                    for p in (
                        getattr(best, "material_and_finish", None),
                        getattr(best, "dimensions", None),
                    )
                    if p
                )
                or prod_name
            )
            meta = _rec_meta(best)

            replacement_slice = [
                _build_cost_item(
                    category="materials",
                    item=f"{prod_name} (window curtains)",
                    estimated_cost_inr=curtain_total,
                    basis_note=f"Published online price from {src_name} ({int(qty_curtain)} set(s); MRP incl. GST, not a supplier quote)",
                    specification=prod_spec,
                    tier=cur.tier,
                    is_optional=cur.is_optional,
                    is_upgrade=cur.is_upgrade,
                    quantity=qty_curtain,
                    unit=str(getattr(best, "unit", "set")),
                    unit_price_inr=unit_p,
                    price_source=_source_from_rec(best),
                    **meta,
                )
            ]
            if remainder >= 500.0:
                replacement_slice.append(
                    _build_cost_item(
                        category="materials",
                        item="Curtain rods, hardware, wall putty touch-ups & soft furnishings",
                        estimated_cost_inr=remainder,
                        basis_note="Indicative remainder for hardware & consumables (not covered by curtain listing)",
                        specification="Estimated curtain rods, brackets, fasteners, wall putty touch-ups, and basic cushions",
                        tier=cur.tier,
                        is_optional=False,
                        quantity=1.0,
                        unit="package",
                        unit_price_inr=remainder,
                    )
                )
            trial = accepted_items[:work_idx] + replacement_slice + accepted_items[work_idx + 1 :]
            if not base_was_compliant or _items_total(_recalculate_overheads(trial, tier, size_factor)) <= budget_inr:
                accepted_items = trial
                insert_offset += len(replacement_slice) - 1
                applied_count += 1
                notes.append(
                    f"Validated curtains from {src_name}: '{prod_name}' "
                    f"(Rs. {unit_p:,.0f} × {int(qty_curtain)} = Rs. {curtain_total:,.0f}); hardware/putty kept separately."
                )
            continue

        # Direct 1:1 validated match (per-sqft paint/flooring uses unit price target!)
        target_for_match = float(cur.unit_price_inr or 0.0) if subtype in ("paint", "flooring") else cur.estimated_cost_inr
        low_ratio = 0.35 if (prefer_cheapest_now and subtype in ("lamp", "wall_decor", "bedside_table")) else 0.45
        best, reason = _pick_best_validated_candidate(
            candidates,
            expected_subtype=subtype,
            target_cost_inr=target_for_match,
            allowed_units=allowed_units,
            min_ratio=low_ratio,
            max_ratio=1.80,
            prefer_cheapest=prefer_cheapest_now,
        )
        if best is None:
            if reason:
                notes.append(f"Kept indicative estimate for '{cur.item}': {reason}.")
            continue

        unit_p = round(float(getattr(best, "price_inr")), 2)
        new_total = float(round(cur.quantity * unit_p, 0))
        src_name = getattr(best, "brand", None) or getattr(best, "source_name")
        prod_name = getattr(best, "name", None) or getattr(best, "item_name")
        prod_spec = (
            getattr(best, "specification", None)
            or " · ".join(
                p
                for p in (
                    getattr(best, "material_and_finish", None),
                    getattr(best, "dimensions", None),
                )
                if p
            )
            or cur.specification
        )
        display_item = f"{prod_name} ({cur.item})" if cur.category in ("furniture", "lighting") else prod_name
        meta = _rec_meta(best)
        _prod_tier = getattr(best, "budget_tier", None)
        _mapped_item_tier = (
            "standard"
            if _prod_tier == "mid_range"
            else (_prod_tier if _prod_tier in ("economy", "standard", "premium") else cur.tier)
        )
        candidate_item = _build_cost_item(
            category=cur.category,
            item=display_item[:140],
            estimated_cost_inr=new_total,
            basis_note=f"Published online price from {src_name} (matched subtype '{subtype}'; not a supplier quotation)",
            specification=prod_spec,
            tier=_mapped_item_tier,
            is_optional=cur.is_optional,
            is_upgrade=cur.is_upgrade,
            quantity=cur.quantity,
            unit=cur.unit,
            unit_price_inr=unit_p,
            price_source=_source_from_rec(best),
            **meta,
        )
        trial = accepted_items[:work_idx] + [candidate_item] + accepted_items[work_idx + 1 :]
        if base_was_compliant and _items_total(_recalculate_overheads(trial, tier, size_factor)) > budget_inr:
            notes.append(
                f"Skipped '{prod_name}' from {src_name} (Rs. {new_total:,.0f}) to stay within Rs. {budget_inr:,.0f}."
            )
            continue

        accepted_items = trial
        applied_count += 1
        notes.append(
            f"Validated '{subtype}' from {src_name}: '{prod_name}' "
            f"(Rs. {unit_p:,.2f}/{cur.unit} × {cur.quantity:g} {cur.unit} = Rs. {new_total:,.0f})."
        )

    if applied_count > 0:
        return _recalculate_overheads(accepted_items, tier, size_factor), applied_count, notes
    return items, 0, notes


def _find_cheapest_verified(
    researched_prices: Optional[Dict[str, object]],
    keys: List[str],
    expected_subtype: str,
    exclude_name_tokens: Tuple[str, ...] = (),
) -> Optional[object]:
    """Return the lowest-priced verified catalog product matching subtype (never invents prices)."""
    if not researched_prices:
        return None
    matches: List[object] = []
    for k in keys:
        for rec in _as_candidate_list(researched_prices.get(k)):
            status = getattr(rec, "verification_status", "unverified")
            src_url = getattr(rec, "source_url", None)
            price = getattr(rec, "price_inr", None)
            rec_sub = str(getattr(rec, "item_subtype", "") or "").lower()
            name = str(getattr(rec, "name", None) or getattr(rec, "item_name", "") or "").lower()
            if status == "unverified" or not src_url or price is None or float(price) <= 0:
                continue
            if rec_sub and rec_sub != expected_subtype:
                continue
            if exclude_name_tokens and any(tok in name for tok in exclude_name_tokens):
                continue
            matches.append(rec)
    if not matches:
        return None
    matches.sort(key=lambda r: float(getattr(r, "price_inr")))
    return matches[0]


def _build_phased_makeover_option(
    *,
    room_key: str,
    dimensions: RoomDimensions,
    budget_inr: float,
    researched_prices: Optional[Dict[str, object]],
    include_wardrobe_or_storage: bool,
    include_flooring_replacement: bool,
) -> PhasedMakeoverOption:
    """Build an honest Phase 1 Essential Refresh option when a full renovation exceeds budget.

    Explicitly retains existing heavy furniture & flooring and lists every exclusion.
    Never fabricates product prices or claims compliance if even the refresh exceeds budget.
    """
    floor_sqft = dimensions.floor_area_sqft
    wall_sqft = dimensions.wall_area_sqft
    paintable_sqft = round(wall_sqft + floor_sqft, 1)
    size_factor = max(0.75, min(1.8, floor_sqft / 120.0))
    items: List[CostBreakdownItem] = []

    def _verified_item(cat: str, rec: object, display_suffix: str, fallback_unit: str = "piece") -> CostBreakdownItem:
        unit_p = round(float(getattr(rec, "price_inr")), 2)
        src_name = getattr(rec, "brand", None) or getattr(rec, "source_name", None) or "Verified retailer"
        prod_name = getattr(rec, "name", None) or getattr(rec, "item_name", None) or display_suffix
        spec = getattr(rec, "specification", None) or getattr(rec, "material_and_finish", None) or prod_name
        return _build_cost_item(
            category=cat,
            item=f"{prod_name} ({display_suffix})",
            estimated_cost_inr=float(round(unit_p, 0)),
            basis_note=f"Published online MRP from {src_name} (GST incl.; not a supplier quote)",
            specification=spec,
            tier="essential",
            quantity=1.0,
            unit=str(getattr(rec, "unit", fallback_unit) or fallback_unit),
            unit_price_inr=unit_p,
            product_id=getattr(rec, "product_id", None),
            brand=src_name,
            dimensions=getattr(rec, "dimensions", None),
            material_and_finish=getattr(rec, "material_and_finish", None),
            gst_included_in_mrp=bool(getattr(rec, "gst_included_in_mrp", True)),
            gst_rate_pct=getattr(rec, "gst_rate_pct", None),
            is_price_verified=True,
            price_source=PriceSourceInfo(
                supplier_name=src_name,
                product_reference=prod_name,
                source_url=getattr(rec, "source_url", None),
                verification_status="published_online_price",
                last_verified_date=getattr(rec, "verification_date", None) or getattr(rec, "date_researched", None),
                applicable_location=getattr(rec, "city_availability", None) or getattr(rec, "location", None),
            ),
        )

    # 1. Economy distemper wall & ceiling refresh (materials only)
    paint_rate, paint_desc = PAINT_RATE_PER_SQFT_INR["ultra_budget"]
    paint_cost = float(round(paintable_sqft * paint_rate, -2))
    items.append(
        _build_cost_item(
            category="painting_and_wall_treatments",
            item=paint_desc,
            estimated_cost_inr=paint_cost,
            basis_note=f"~Rs. {paint_rate:.0f}/sq ft x {paintable_sqft:.1f} sq ft (materials only)",
            specification=f"{paint_desc} for {paintable_sqft:.1f} sq ft paintable walls + ceiling",
            tier="essential",
            quantity=paintable_sqft,
            unit="sqft",
            unit_price_inr=paint_rate,
        )
    )

    # 2. Existing floor retained
    items.append(
        _build_cost_item(
            category="flooring",
            item="Retain existing flooring; deep clean only",
            estimated_cost_inr=0.0,
            basis_note="Excluded from Phase 1 replacement to protect budget",
            specification=f"Existing floor retained ({floor_sqft:.1f} sq ft); no replacement cost",
            tier="essential",
            quantity=round(floor_sqft, 1),
            unit="sqft",
            unit_price_inr=0.0,
        )
    )

    # 3. Verified curtain (1 set) + indicative rod/putty sundries
    curtain_rec = _find_cheapest_verified(researched_prices, ["curtains_and_furnishings"], "curtain")
    if curtain_rec is not None:
        items.append(_verified_item("materials", curtain_rec, "window curtains, 1 set", "set"))
    else:
        items.append(
            _build_cost_item(
                category="materials",
                item="Basic ready-made cotton/net curtains (1 set)",
                estimated_cost_inr=1200.0,
                basis_note="Indicative low-cost curtain allowance",
                tier="essential",
                quantity=1.0,
                unit="set",
                unit_price_inr=1200.0,
            )
        )
    items.append(
        _build_cost_item(
            category="materials",
            item="Curtain rod, brackets, fasteners & wall putty touch-ups",
            estimated_cost_inr=1500.0,
            basis_note="Indicative mounting hardware & surface prep allowance",
            tier="essential",
            quantity=1.0,
            unit="package",
            unit_price_inr=1500.0,
        )
    )

    # 4. Verified low-budget lamp
    lamp_rec = _find_cheapest_verified(researched_prices, ["lighting"], "lamp")
    if lamp_rec is not None:
        items.append(_verified_item("lighting", lamp_rec, "accent/task lighting"))
    else:
        items.append(
            _build_cost_item(
                category="lighting",
                item="Warm LED batten & compact bedside LED lamp",
                estimated_cost_inr=1400.0,
                basis_note="Indicative basic lighting allowance",
                tier="essential",
                quantity=1.0,
                unit="set",
                unit_price_inr=1400.0,
            )
        )

    # 5. Verified woven area rug (over existing floor)
    rug_rec = _find_cheapest_verified(researched_prices, ["curtains_and_furnishings"], "rug")
    if rug_rec is not None:
        items.append(_verified_item("materials", rug_rec, "woven floor rug"))

    # 6. Verified minimal wall decor (skip adhesive hook-only items)
    decor_rec = _find_cheapest_verified(
        researched_prices,
        ["decor"],
        "wall_decor",
        exclude_name_tokens=("hook", "alfta"),
    )
    if decor_rec is not None:
        items.append(_verified_item("materials", decor_rec, "minimal decor accent"))

    # 7. Optional low-cost bedside table (bedroom) or compact wall shelf if room fits within budget
    recomputed_base = _recalculate_overheads(items, "ultra_budget", size_factor)
    if room_key == "bedroom":
        side_rec = _find_cheapest_verified(researched_prices, ["furniture"], "bedside_table")
        if side_rec is not None:
            candidate = _recalculate_overheads(
                items + [_verified_item("furniture", side_rec, "compact bedside table")],
                "ultra_budget",
                size_factor,
            )
            if _items_total(candidate) <= budget_inr:
                items = items + [_verified_item("furniture", side_rec, "compact bedside table")]
                recomputed_base = candidate

    # Final overheads & totals
    final_items = recomputed_base
    # If room has high wall area and slight overrun on optional rug/decor, trim ONLY optional rug/decor honestly
    if _items_total(final_items) > budget_inr:
        trimmed = [i for i in items if "woven floor rug" not in i.item and "minimal decor accent" not in i.item]
        trimmed_overheads = _recalculate_overheads(trimmed, "ultra_budget", size_factor)
        if _items_total(trimmed_overheads) < _items_total(final_items):
            final_items = trimmed_overheads

    phased_total = _items_total(final_items)
    verified_sum = round(sum(i.estimated_cost_inr for i in final_items if i.is_price_verified), 2)
    indicative_sum = round(sum(i.estimated_cost_inr for i in final_items if not i.is_price_verified), 2)
    fits = phased_total <= budget_inr

    excluded_by_room: Dict[str, List[str]] = {
        "bedroom": [
            "New bed frame (Phase 2 — retain existing bed)",
            "New mattress (not included in furniture-frame estimates)",
            "New wardrobe / enclosed storage (Phase 2 — retain existing storage)",
            "Flooring replacement (existing floor retained & cleaned)",
            "False ceiling, POP, wall paneling & designer fixtures",
        ],
        "living room": [
            "New sofa / sectional seating (Phase 2 — retain existing sofa)",
            "New coffee table & TV entertainment unit (Phase 2)",
            "Flooring replacement (existing floor retained & cleaned)",
            "False ceiling, wall paneling & chandelier lighting",
        ],
        "kitchen": [
            "Modular base & wall cabinetry (Phase 2)",
            "Countertop replacement (quartz/granite)",
            "Appliances, chimney & plumbing fixtures",
            "Flooring & backsplash tile replacement",
        ],
        "study room": [
            "New study desk & ergonomic chair (Phase 2)",
            "Full-height bookcase / enclosed storage",
            "Flooring replacement & acoustic paneling",
        ],
        "dining room": [
            "New dining table & chairs set (Phase 2)",
            "Crockery sideboard / bar console",
            "Flooring replacement & pendant chandelier",
        ],
    }
    excluded = list(
        excluded_by_room.get(
            room_key,
            [
                "Major new furniture pieces (Phase 2)",
                "Flooring replacement (existing floor retained)",
                "False ceiling & custom carpentry",
            ],
        )
    )
    if include_flooring_replacement and not any("Flooring" in e for e in excluded):
        excluded.append("Flooring replacement (deferred to Phase 2)")
    if include_wardrobe_or_storage and room_key == "bedroom" and not any("wardrobe" in e.lower() for e in excluded):
        excluded.append("New wardrobe / enclosed storage (deferred to Phase 2)")

    return PhasedMakeoverOption(
        title="Phase 1: Essential Room Refresh (Keep Existing Heavy Furniture)",
        description=(
            "A realistic phased makeover focused on wall paint, curtains, warm lighting, rug, and minimal "
            "accent upgrades while retaining your existing bed/sofa, wardrobe, and flooring."
        ),
        estimated_cost_inr=phased_total,
        remaining_budget_inr=round(budget_inr - phased_total, 2),
        fits_budget=fits,
        verified_products_total_inr=verified_sum,
        indicative_total_inr=indicative_sum,
        items=final_items,
        excluded_items=excluded,
        rationale=(
            f"Full renovation with new furniture exceeds Rs. {budget_inr:,.0f}. "
            + (
                f"This Phase 1 refresh genuinely fits within Rs. {budget_inr:,.0f} "
                f"(estimated Rs. {phased_total:,.0f}, leaving Rs. {budget_inr - phased_total:,.0f} buffer) "
                "using published online MRPs where available plus indicative paint, labour, delivery, and 8% reserve."
                if fits
                else f"Even this stripped-back Phase 1 refresh (Rs. {phased_total:,.0f}) exceeds Rs. {budget_inr:,.0f}; "
                "consider DIY painting or increasing budget."
            )
        ),
    )


def estimate_renovation_budget(
    room_type: str,
    dimensions: RoomDimensions,
    budget_inr: float,
    include_flooring_replacement: bool = False,
    include_wardrobe_or_storage: bool = True,
    furniture_preferences: Optional[List[str]] = None,
    additional_instructions: Optional[str] = None,
    use_remaining_budget: bool = False,
    location_city: Optional[str] = None,
    researched_prices: Optional[Dict[str, object]] = None,
    live_verification_status: str = "not_requested",
    live_verification_message: Optional[str] = None,
    can_retry_verification: bool = False,
) -> BudgetEvaluationResult:
    """Compute an approximate INR renovation estimate, revise overruns, and optionally apply upgrades/city research."""
    room_key = _normalize_room_key(room_type)
    requested_tier = determine_budget_tier(
        budget_inr,
        dimensions.floor_area_sqft,
        room_type=room_type,
        include_flooring_replacement=include_flooring_replacement,
        include_wardrobe_or_storage=include_wardrobe_or_storage,
    )
    current_tier: BudgetTier = requested_tier
    revision_notes: List[str] = []
    size_factor = max(0.75, min(1.8, dimensions.floor_area_sqft / 120.0))

    initial_items = _compute_items_for_tier(
        room_key=room_key,
        dimensions=dimensions,
        tier=current_tier,
        include_optional=True,
        include_flooring_replacement=include_flooring_replacement,
        include_wardrobe_or_storage=include_wardrobe_or_storage,
    )
    initial_total = _items_total(initial_items)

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
        trimmed_total = _items_total(trimmed)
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
        cand_total = _items_total(candidate)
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
        cand_total = _items_total(candidate)
        if cand_total < best_total:
            was_revised = True
            revision_notes.append(
                f"Deferred flooring replacement to retain existing floor (new estimate: Rs. {cand_total:,.0f})."
            )
            best_items, best_total = candidate, cand_total

    is_compliant = best_total <= budget_inr
    pre_upgrade_total: Optional[float] = None
    remaining_used = 0.0
    upgrade_notes: List[str] = []
    can_use_remaining = False
    final_tier: BudgetTier = current_tier

    # Step 4: Check / apply customer-aligned upgrades using remaining budget (NEVER exceeds budget_inr!)
    if is_compliant and (budget_inr - best_total) >= 1500:
        preview_items, preview_notes, preview_tier = _run_remaining_budget_upgrades(
            room_key=room_key,
            dimensions=dimensions,
            base_tier=current_tier,
            base_items=best_items,
            budget_inr=budget_inr,
            include_wardrobe_or_storage=include_wardrobe_or_storage,
            furniture_preferences=furniture_preferences,
            additional_instructions=additional_instructions,
        )
        if preview_notes:
            can_use_remaining = True
            if use_remaining_budget:
                pre_upgrade_total = best_total
                best_items = preview_items
                best_total = _items_total(preview_items)
                remaining_used = round(best_total - pre_upgrade_total, 2)
                upgrade_notes = preview_notes
                final_tier = preview_tier
                was_revised = True
                revision_notes.append(
                    f"Reinvested Rs. {remaining_used:,.0f} of the remaining budget into "
                    f"{len(upgrade_notes)} customer-aligned upgrade(s), keeping total within Rs. {budget_inr:,.0f}."
                )

    # Step 5: Deterministically overlay grounded published prices / catalog products (if available)
    # Use `current_tier` (same overhead/labour tier as Step 4) so swapping a verified product
    # never jumps overhead % mid-trial and falsely skips affordable catalog matches.
    researched_applied = 0
    if researched_prices:
        best_items, researched_applied, res_notes = _apply_researched_prices(
            best_items,
            researched_prices,
            current_tier,
            size_factor,
            budget_inr=budget_inr,
        )
        if researched_applied > 0:
            best_total = _items_total(best_items)
            is_compliant = best_total <= budget_inr
            revision_notes.extend(res_notes)
            if not is_compliant:
                was_revised = True

    # Step 5b: Derive final design-quality tier honestly from ACTUAL selected items when compliant
    if is_compliant:
        # For kitchens, if we stayed on the originally requested tier without stepping down,
        # keep the honest cabinet/material tier (do not let paint/lighting averages silently downgrade
        # a ₹1L premium or ₹60K mid-range kitchen!).
        if room_key == "kitchen" and current_tier == requested_tier:
            final_tier = requested_tier
        else:
            final_tier = _infer_effective_tier(best_items, final_tier)
        if researched_applied > 0 and budget_inr >= 95_000 and final_tier == "economy":
            # Only promote to mid_range when actual selected items support mid-range quality
            if sum(1 for i in best_items if i.tier in ("standard", "premium")) >= 2:
                final_tier = "mid_range"

    if is_compliant and not was_revised:
        validation_status = "within_budget"
    elif is_compliant and was_revised:
        validation_status = "revised_to_fit"
    else:
        validation_status = "insufficient_budget"
        shortfall = round(best_total - budget_inr, 2)
        revision_notes.append(
            f"Even at minimum essential scope ({final_tier.replace('_', ' ')}), estimated cost "
            f"(Rs. {best_total:,.0f}) exceeds your budget (Rs. {budget_inr:,.0f}) by Rs. {shortfall:,.0f}. "
            "Consider phasing the work (e.g., paint & lighting first) or increasing the budget."
        )

    line_sum = _items_total(best_items)
    sum_matches = abs(line_sum - best_total) < 0.01
    verified_total = round(sum(i.estimated_cost_inr for i in best_items if i.is_price_verified), 2)
    indicative_labour_total = round(
        sum(i.estimated_cost_inr for i in best_items if not i.is_price_verified and i.category == "labour"),
        2,
    )
    indicative_delivery_install_total = round(
        sum(i.estimated_cost_inr for i in best_items if not i.is_price_verified and i.category == "other_expenses"),
        2,
    )
    unverified_expenses_total = round(
        sum(
            i.estimated_cost_inr
            for i in best_items
            if not i.is_price_verified and i.category not in ("labour", "other_expenses")
        ),
        2,
    )
    estimated_total = round(
        indicative_labour_total + indicative_delivery_install_total + unverified_expenses_total, 2
    )
    indicative_count = sum(
        1 for i in best_items if i.price_source.verification_status == "indicative_estimate"
    )
    mrp_total = round(
        sum(i.estimated_cost_inr for i in best_items if i.is_price_verified and i.gst_included_in_mrp),
        2,
    )
    taxes_included_note = (
        f"Rs. {mrp_total:,.0f} of verified online retail MRPs already includes applicable GST "
        "(exact GST % is not guessed when unpublished by the retailer; zero double-counting). "
        f"Remaining Rs. {estimated_total:,.0f} are pre-quote indicative allowances "
        f"(labour Rs. {indicative_labour_total:,.0f}, delivery/sundries Rs. {indicative_delivery_install_total:,.0f}, "
        f"unverified materials/reserve Rs. {unverified_expenses_total:,.0f})."
        if mrp_total > 0
        else (
            f"No GST-inclusive retail MRPs matched; all Rs. {estimated_total:,.0f} are pre-quote indicative allowances "
            f"(labour Rs. {indicative_labour_total:,.0f}, delivery/sundries Rs. {indicative_delivery_install_total:,.0f}, "
            f"unverified materials/reserve Rs. {unverified_expenses_total:,.0f})."
        )
    )
    tax_note = taxes_included_note
    planning_notice = (
        "PLANNING ESTIMATE — NOT A CONFIRMED QUOTATION: Published online MRPs reflect retailer "
        "list prices as researched (delivery & assembly excluded by retailer). Labour, painting, "
        "hardware, and contingency are indicative Indian market assumptions. Verify local site quotes before purchase."
    )
    phased_option: Optional[PhasedMakeoverOption] = None
    if not is_compliant:
        phased_option = _build_phased_makeover_option(
            room_key=room_key,
            dimensions=dimensions,
            budget_inr=budget_inr,
            researched_prices=researched_prices,
            include_wardrobe_or_storage=include_wardrobe_or_storage,
            include_flooring_replacement=include_flooring_replacement,
        )

    tier_basis = (
        f"Tier '{final_tier.replace('_', ' ')}' assigned from Rs. {budget_inr:,.0f} budget, "
        f"{dimensions.floor_area_sqft:.0f} sq ft {room_key}, scope "
        f"(wardrobe={'yes' if include_wardrobe_or_storage else 'no'}, "
        f"flooring={'yes' if include_flooring_replacement else 'no'}), and actual selected item quality "
        f"({researched_applied} verified catalog product(s), {indicative_count} indicative allowance(s))."
    )
    summary_msg = (
        f"{researched_applied} verified catalog product(s) matched (Rs. {verified_total:,.0f} published MRP); "
        f"{indicative_count} item(s) retained as indicative estimates (Rs. {estimated_total:,.0f})."
        if researched_applied > 0
        else f"0 online listings passed subtype/price-band checks; all {indicative_count} item(s) use deterministic indicative estimates."
    )

    return BudgetEvaluationResult(
        currency="INR",
        user_budget_inr=round(budget_inr, 2),
        budget_tier=final_tier,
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
        use_remaining_budget=use_remaining_budget,
        pre_upgrade_estimated_cost_inr=pre_upgrade_total,
        remaining_budget_used_inr=remaining_used,
        can_use_remaining_budget=can_use_remaining,
        upgrade_notes=upgrade_notes,
        location_city=location_city.strip() if location_city and location_city.strip() else None,
        researched_prices_applied=researched_applied,
        indicative_items_count=indicative_count,
        verified_total_inr=verified_total,
        estimated_total_inr=estimated_total,
        verified_products_total_inr=verified_total,
        indicative_labour_total_inr=indicative_labour_total,
        indicative_delivery_install_total_inr=indicative_delivery_install_total,
        unverified_expenses_total_inr=unverified_expenses_total,
        taxes_included_note=taxes_included_note,
        planning_vs_quote_notice=planning_notice,
        phased_makeover_option=phased_option,
        tax_and_delivery_note=tax_note,
        can_generate_image=is_compliant,
        budget_tier_basis=tier_basis,
        source_validation_summary=summary_msg,
        line_items_sum_matches_total=sum_matches,
        live_verification_status=live_verification_status,  # type: ignore[arg-type]
        live_verification_message=live_verification_message,
        can_retry_verification=can_retry_verification,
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
