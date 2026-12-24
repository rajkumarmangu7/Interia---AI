"""Pydantic schemas for manual room dimensions, INR budgets, and renovation cost estimation."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field

FT_PER_METER = 3.28084
SQFT_PER_SQM = FT_PER_METER * FT_PER_METER

BudgetTier = Literal["ultra_budget", "economy", "mid_range", "premium"]
BudgetValidationStatus = Literal["within_budget", "revised_to_fit", "insufficient_budget"]
CostItemTier = Literal["essential", "economy", "standard", "premium"]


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


class BudgetAllocationItem(BaseModel):
    """Target allocation vs. estimated spend per cost category."""

    category: str
    allocated_percentage: float
    allocated_amount_inr: float
    estimated_amount_inr: float
    variance_inr: float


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
    is_budget_compliant: bool
    assumptions_disclaimer: str


class BudgetEstimateRequest(BaseModel):
    """Standalone request for deterministic INR renovation cost estimation."""

    room_type: str = Field(..., min_length=2, max_length=80)
    dimensions: RoomDimensions
    budget_inr: float = Field(..., gt=0, le=50_000_000)
    design_style: Optional[str] = Field(default=None, min_length=2, max_length=80)
    include_flooring_replacement: bool = False
    include_wardrobe_or_storage: bool = True
