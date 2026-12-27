"""Pydantic schemas for manual room dimensions, INR budgets, and renovation cost estimation."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field

FT_PER_METER = 3.28084
SQFT_PER_SQM = FT_PER_METER * FT_PER_METER

BudgetTier = Literal["ultra_budget", "economy", "mid_range", "premium"]
BudgetValidationStatus = Literal["within_budget", "revised_to_fit", "insufficient_budget"]
CostItemTier = Literal["essential", "economy", "standard", "premium"]
PriceVerificationStatus = Literal[
    "verified_supplier_quotation",
    "verified_published_price",
    "published_online_price",
    "government_reference_rate",
    "researched_published_price",
    "indicative_estimate",
]

LiveVerificationStatus = Literal[
    "grounded",
    "crawl4ai_published",
    "cached_grounded",
    "grounding_quota_exceeded",
    "not_configured",
    "unavailable",
    "not_requested",
]


class PriceSourceInfo(BaseModel):
    """Transparent pricing source and verification evidence (never fabricated)."""

    supplier_name: Optional[str] = None
    product_reference: Optional[str] = None
    source_url: Optional[str] = None
    verification_status: PriceVerificationStatus = "indicative_estimate"
    last_verified_date: Optional[str] = None
    applicable_location: Optional[str] = None


class RoomDimensions(BaseModel):
    """Manually entered room dimensions (never auto-estimated from images)."""

    length: float = Field(..., gt=0, le=500, description="Manual room length")
    width: float = Field(..., gt=0, le=500, description="Manual room width")
    height: Optional[float] = Field(default=None, gt=0, le=100, description="Manual ceiling height")
    unit: Literal["ft", "m"] = Field(default="ft", description="Measurement unit: 'ft' or 'm'")

    @property
    def length_ft(self) -> float:
        return self.length * FT_PER_METER if self.unit == "m" else self.length

    @property
    def width_ft(self) -> float:
        return self.width * FT_PER_METER if self.unit == "m" else self.width

    @property
    def height_ft(self) -> float:
        raw = self.height if self.height is not None else (2.75 if self.unit == "m" else 9.0)
        return raw * FT_PER_METER if self.unit == "m" else raw

    @property
    def floor_area_sqft(self) -> float:
        return round(self.length_ft * self.width_ft, 2)

    @property
    def floor_area_sqm(self) -> float:
        return round(self.floor_area_sqft / SQFT_PER_SQM, 2)

    @property
    def wall_area_sqft(self) -> float:
        """Gross 4-wall area minus a typical ~20% allowance for doors/windows."""
        gross = 2.0 * (self.length_ft + self.width_ft) * self.height_ft
        return round(gross * 0.80, 2)

    def format_summary(self) -> str:
        h_part = f" x {self.height}{self.unit} (H)" if self.height is not None else ""
        return (
            f"{self.length}{self.unit} (L) x {self.width}{self.unit} (W){h_part} "
            f"[floor area: {self.floor_area_sqft:.1f} sq ft / {self.floor_area_sqm:.1f} sq m]"
        )


class CostBreakdownItem(BaseModel):
    """Single item in the approximate INR renovation cost breakdown."""

    category: Literal[
        "furniture",
        "materials",
        "painting_and_wall_treatments",
        "flooring",
        "lighting",
        "labour",
        "other_expenses",
        "contingency",
    ]
    item: str
    estimated_cost_inr: float = Field(..., ge=0)
    basis_note: str
    tier: CostItemTier = "economy"
    is_optional: bool = False
    is_upgrade: bool = False
    specification: Optional[str] = None
    quantity: float = Field(default=1.0, gt=0)
    unit: str = "piece"
    unit_price_inr: Optional[float] = Field(default=None, ge=0)
    additional_cost_inr: float = Field(default=0.0, ge=0)
    tax_or_delivery_inr: float = Field(default=0.0, ge=0)
    rounding_adjustment_inr: float = 0.0
    calculation_formula: Optional[str] = None
    product_id: Optional[str] = None
    brand: Optional[str] = None
    dimensions: Optional[str] = None
    material_and_finish: Optional[str] = None
    image_url: Optional[str] = None
    gst_included_in_mrp: bool = False
    gst_rate_pct: Optional[float] = None
    delivery_cost_inr: Optional[float] = None
    installation_cost_inr: Optional[float] = None
    is_price_verified: bool = False
    price_source: PriceSourceInfo = Field(default_factory=PriceSourceInfo)


class BudgetAllocationItem(BaseModel):
    """Target allocation vs. estimated spend per cost category."""

    category: str
    allocated_percentage: float
    allocated_amount_inr: float
    estimated_amount_inr: float
    variance_inr: float


class PhasedMakeoverOption(BaseModel):
    """Defined phased/basic makeover alternative when full renovation exceeds budget."""

    title: str
    description: str
    estimated_cost_inr: float = Field(..., ge=0)
    remaining_budget_inr: float
    fits_budget: bool
    verified_products_total_inr: float = 0.0
    indicative_total_inr: float = 0.0
    items: List[CostBreakdownItem] = Field(default_factory=list)
    excluded_items: List[str] = Field(default_factory=list)
    rationale: str


class BudgetEvaluationResult(BaseModel):
    """Full approximate INR renovation cost estimate and budget compliance check."""

    currency: str = "INR"
    user_budget_inr: float = Field(..., gt=0)
    budget_tier: BudgetTier
    floor_area_sqft: float
    wall_area_sqft: float
    item_breakdown: List[CostBreakdownItem] = Field(default_factory=list)
    category_allocation: List[BudgetAllocationItem] = Field(default_factory=list)
    initial_estimated_cost_inr: float = Field(..., ge=0)
    total_estimated_cost_inr: float = Field(..., ge=0)
    remaining_budget_inr: float
    budget_validation_status: BudgetValidationStatus
    was_revised: bool = False
    revision_notes: List[str] = Field(default_factory=list)
    use_remaining_budget: bool = False
    pre_upgrade_estimated_cost_inr: Optional[float] = None
    remaining_budget_used_inr: float = 0.0
    can_use_remaining_budget: bool = False
    upgrade_notes: List[str] = Field(default_factory=list)
    location_city: Optional[str] = None
    researched_prices_applied: int = 0
    indicative_items_count: int = 0
    verified_total_inr: float = 0.0
    estimated_total_inr: float = 0.0
    # Phase 1.1 explicit 5-bucket cost transparency breakdown
    verified_products_total_inr: float = 0.0
    indicative_labour_total_inr: float = 0.0
    indicative_delivery_install_total_inr: float = 0.0
    unverified_expenses_total_inr: float = 0.0
    taxes_included_note: Optional[str] = None
    planning_vs_quote_notice: str = (
        "PLANNING ESTIMATE (NOT A CONFIRMED QUOTATION): Published online MRPs reflect retailer "
        "list prices (GST included where noted); labour, delivery, painting, and reserve lines "
        "are indicative planning allowances. Confirm site quotes before purchase."
    )
    phased_makeover_option: Optional[PhasedMakeoverOption] = None
    tax_and_delivery_note: Optional[str] = None
    can_generate_image: bool = True
    budget_tier_basis: Optional[str] = None
    source_validation_summary: Optional[str] = None
    line_items_sum_matches_total: bool = True
    live_verification_status: LiveVerificationStatus = "not_requested"
    live_verification_message: Optional[str] = None
    can_retry_verification: bool = False
    is_budget_compliant: bool
    assumptions_disclaimer: str


class BudgetEstimateRequest(BaseModel):
    """Standalone request for deterministic INR renovation cost estimation."""

    room_type: str = Field(..., min_length=2, max_length=80)
    dimensions: RoomDimensions
    budget_inr: float = Field(..., gt=0, le=50_000_000)
    design_style: Optional[str] = Field(default=None, min_length=2, max_length=80)
    location_city: Optional[str] = Field(default=None, min_length=2, max_length=80)
    include_flooring_replacement: bool = False
    include_wardrobe_or_storage: bool = True
    furniture_preferences: List[str] = Field(default_factory=list, max_length=20)
    additional_instructions: Optional[str] = Field(default=None, max_length=1000)
    use_remaining_budget: bool = Field(
        default=False,
        description="When true, intelligently reinvest remaining budget into customer-aligned upgrades without exceeding budget_inr.",
    )
    use_researched_prices: bool = Field(
        default=True,
        description="When true, automatically use cached or live Google Search-grounded published prices for location_city.",
    )
    auto_research_prices: bool = Field(
        default=True,
        description="When true, automatically attempt Gemini Google Search grounding if no fresh city records are cached.",
    )
    force_retry_research: bool = Field(
        default=False,
        description="When true, bypass the short cooldown after a quota error to retry live price verification.",
    )
