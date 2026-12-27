"""MongoDB document builder and Pydantic schema for verified interior product catalog."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

ProductVerificationStatus = Literal[
    "verified_supplier_quotation",
    "verified_published_price",
    "published_online_price",
    "government_reference_rate",
    "unverified",
]


class ProductRecord(BaseModel):
    """Structured product record stored in MongoDB `products` collection."""

    product_id: str
    name: str
    category: str
    item_subtype: str
    brand: Optional[str] = None
    price_inr: float = Field(..., gt=0)
    unit: str = "piece"
    quantity_basis: str = "per_piece"
    dimensions: Optional[str] = None
    material_and_finish: Optional[str] = None
    image_url: Optional[str] = None
    source_url: Optional[str] = None
    city_availability: Optional[str] = None
    gst_included_in_mrp: bool = False
    gst_rate_pct: Optional[float] = None
    delivery_cost_inr: Optional[float] = None
    installation_cost_inr: Optional[float] = None
    budget_tier: Literal["ultra_budget", "economy", "mid_range", "premium"] = "economy"
    style_tags: List[str] = Field(default_factory=list)
    room_types: List[str] = Field(default_factory=list)
    verification_date: Optional[str] = None
    verification_status: ProductVerificationStatus = "unverified"
    source_notes: Optional[str] = None


def build_product_document(record: ProductRecord) -> Dict[str, Any]:
    """Serialize a ProductRecord into a MongoDB document."""
    now = datetime.now(timezone.utc)
    doc = record.model_dump()
    doc["updated_at"] = now
    return doc
