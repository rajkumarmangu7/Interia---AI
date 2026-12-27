"""Structured product catalog service backed by MongoDB `products` collection.

Strict honesty rules:
- NEVER invents brands, SKUs, prices, dimensions, images, GST rates, or URLs.
- Syncs genuine verified listings from `interia_ai.pricing_research` idempotently.
- Flags records with suspicious/incompatible units (e.g. bouquet with unit='litre') as
  'unverified' so they are never used as confirmed market prices.
- MRP listings from IKEA India / Orientbell Tiles are inclusive of applicable GST;
  we set gst_included_in_mrp=True and gst_rate_pct=None (never guess tax % if not published).
"""

import hashlib
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pymongo.database import Database

from app.database.mongodb import get_pricing_research_collection, get_products_collection
from app.models.product_model import ProductRecord, build_product_document
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Subtype price thresholds (INR) for classifying genuine products into design tiers.
SUBTYPE_TIER_BANDS: Dict[str, tuple[float, float, float]] = {
    # (ultra_max, economy_max, mid_max); above mid_max -> premium
    "bed": (7_500, 22_000, 42_000),
    "sofa": (15_000, 30_000, 55_000),
    "tv_unit": (6_000, 15_000, 30_000),
    "bedside_table": (1_600, 3_500, 7_000),
    "shelving": (3_500, 9_000, 20_000),
    "desk": (6_000, 12_000, 20_000),
    "dining_set": (10_000, 20_000, 35_000),
    "wardrobe": (9_000, 20_000, 45_000),
    "curtain": (1_100, 2_200, 4_500),
    "rug": (1_500, 6_000, 12_000),
    "lamp": (1_250, 2_500, 6_500),
    "wall_decor": (600, 1_600, 3_500),
    "flooring": (65, 115, 190),  # per sq ft
    "paint": (14, 24, 38),  # per sq ft
}

SUBTYPE_ALLOWED_UNITS: Dict[str, set[str]] = {
    "bed": {"piece"},
    "sofa": {"piece"},
    "tv_unit": {"piece"},
    "bedside_table": {"piece"},
    "desk": {"piece"},
    "dining_set": {"piece"},
    "wardrobe": {"piece"},
    "shelving": {"piece"},
    "curtain": {"set", "piece", "package"},
    "rug": {"piece"},
    "lamp": {"piece", "set"},
    "wall_decor": {"piece", "set"},
    "flooring": {"sqft"},
    "paint": {"sqft"},
}

SUBTYPE_ROOM_TYPES: Dict[str, List[str]] = {
    "bed": ["bedroom"],
    "bedside_table": ["bedroom"],
    "wardrobe": ["bedroom", "other"],
    "shelving": ["bedroom", "living room", "study room", "kitchen", "other"],
    "sofa": ["living room"],
    "tv_unit": ["living room", "bedroom"],
    "desk": ["study room", "bedroom"],
    "dining_set": ["dining room", "kitchen"],
    "curtain": ["bedroom", "living room", "study room", "dining room"],
    "rug": ["bedroom", "living room", "study room", "dining room"],
    "lamp": ["bedroom", "living room", "study room", "dining room", "kitchen"],
    "wall_decor": ["bedroom", "living room", "study room", "dining room"],
    "flooring": ["bedroom", "living room", "study room", "dining room", "kitchen"],
    "paint": ["bedroom", "living room", "study room", "dining room", "kitchen"],
}

MRP_RETAILERS = {"ikea india", "orientbell tiles", "asian paints", "berger paints"}


def _deterministic_product_id(brand: Optional[str], source_url: Optional[str], name: str, subtype: str) -> str:
    seed = f"{(brand or 'unknown').lower()}|{(source_url or name).lower()}|{subtype}"
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]
    slug_base = re.sub(r"[^a-z0-9]+", "-", (brand or "prod").lower()).strip("-")[:12]
    return f"{slug_base}_{subtype}_{digest}"


def _classify_product_tier(subtype: str, price_inr: float) -> str:
    bands = SUBTYPE_TIER_BANDS.get(subtype)
    if not bands:
        return "economy"
    u_max, e_max, m_max = bands
    if price_inr <= u_max:
        return "ultra_budget"
    if price_inr <= e_max:
        return "economy"
    if price_inr <= m_max:
        return "mid_range"
    return "premium"


def _extract_dimensions(text: str) -> Optional[str]:
    if not text:
        return None
    m = re.search(
        r"\b\d{2,4}(?:/\d{2,4})?\s*x\s*\d{2,4}(?:\s*x\s*\d{2,4})?\s*(?:cm|mm|m|in|ft)\b",
        text,
        flags=re.IGNORECASE,
    )
    return m.group(0) if m else None


def _extract_material_and_finish(name: str, spec: str) -> Optional[str]:
    combined = f"{name} {spec}".strip()
    keywords = (
        "upholstered",
        "vitrified",
        "softpunch",
        "pgvt",
        "flatwoven",
        "handmade",
        "sheer",
        "block-out",
        "blackout",
        "net curtains",
        "acacia",
        "glass/brass-plated",
        "brass-plated",
        "oak effect",
        "stained oak",
        "marble",
        "led",
        "cotton",
        "linen",
        "artificial",
        "white",
        "dark grey",
        "dark blue",
        "black-brown",
        "beige",
        "gold-colour",
        "turquoise",
    )
    found = [kw for kw in keywords if kw in combined.lower()]
    if not found:
        return None
    # Deduplicate keeping readable order
    unique = list(dict.fromkeys(found))[:4]
    return ", ".join(s.title() for s in unique)


def _derive_style_tags(name: str, spec: str, brand: Optional[str]) -> List[str]:
    combined = f"{name} {spec}".lower()
    tags: List[str] = []
    if any(k in combined for k in ("white", "beige", "oak", "light")):
        tags.append("scandinavian")
        tags.append("minimalist")
    if any(k in combined for k in ("brass", "gold", "marble")):
        tags.append("contemporary")
    if any(k in combined for k in ("black", "anthracite", "grey", "graphite")):
        tags.append("modern")
    if any(k in combined for k in ("acacia", "handmade", "natural", "rattan", "wood")):
        tags.append("warm_natural")
    if brand and "ikea" in brand.lower() and "modern" not in tags:
        tags.append("modern")
    return list(dict.fromkeys(tags))[:4]


def _quantity_basis(unit: str) -> str:
    return f"per_{unit.lower().replace(' ', '_')}" if unit else "per_piece"


def _doc_to_product_record(doc: Dict[str, Any]) -> ProductRecord:
    """Convert a MongoDB `products` document into a ProductRecord."""
    return ProductRecord(
        product_id=doc["product_id"],
        name=doc["name"],
        category=doc["category"],
        item_subtype=doc["item_subtype"],
        brand=doc.get("brand"),
        price_inr=float(doc["price_inr"]),
        unit=doc.get("unit", "piece"),
        quantity_basis=doc.get("quantity_basis", "per_piece"),
        dimensions=doc.get("dimensions"),
        material_and_finish=doc.get("material_and_finish"),
        image_url=doc.get("image_url"),
        source_url=doc.get("source_url"),
        city_availability=doc.get("city_availability"),
        gst_included_in_mrp=bool(doc.get("gst_included_in_mrp", False)),
        gst_rate_pct=doc.get("gst_rate_pct"),
        delivery_cost_inr=doc.get("delivery_cost_inr"),
        installation_cost_inr=doc.get("installation_cost_inr"),
        budget_tier=doc.get("budget_tier", "economy"),
        style_tags=list(doc.get("style_tags") or []),
        room_types=list(doc.get("room_types") or []),
        verification_date=doc.get("verification_date"),
        verification_status=doc.get("verification_status", "unverified"),
        source_notes=doc.get("source_notes"),
    )


def sync_products_from_pricing_research(db: Database) -> Dict[str, int]:
    """Idempotently populate/update `products` collection from verified `pricing_research` docs.

    Never drops or deletes existing products. Marks incompatible-unit entries as 'unverified'.
    """
    src_coll = get_pricing_research_collection(db)
    prod_coll = get_products_collection(db)

    cursor = src_coll.find(
        {"price_inr": {"$gt": 0}, "source_url": {"$exists": True, "$ne": None}}
    )
    synced = 0
    unverified_count = 0
    now = datetime.now(timezone.utc)

    for doc in cursor:
        name = str(doc.get("item_name") or "").strip()
        category = str(doc.get("category") or "").strip()
        subtype = str(doc.get("item_subtype") or "").strip().lower()
        brand = str(doc.get("source_name") or "").strip() or None
        source_url = str(doc.get("source_url") or "").strip() or None
        price = float(doc.get("price_inr") or 0.0)
        unit = str(doc.get("unit") or "piece").strip().lower()
        spec = str(doc.get("specification") or "").strip()

        if not name or not category or not subtype or price <= 0:
            continue

        allowed_units = SUBTYPE_ALLOWED_UNITS.get(subtype, {unit})
        grounded_ok = bool(doc.get("grounded_url_confirmed")) and bool(source_url)
        unit_ok = unit in allowed_units

        if grounded_ok and unit_ok:
            v_status = doc.get("verification_status") or "published_online_price"
            if v_status not in (
                "verified_supplier_quotation",
                "verified_published_price",
                "published_online_price",
                "government_reference_rate",
            ):
                v_status = "published_online_price"
            note = (
                f"Synced from pricing_research ({doc.get('fetch_method', 'verified')}). "
                "Published online MRP — not a supplier quotation."
            )
        else:
            v_status = "unverified"
            unverified_count += 1
            reason = f"unit '{unit}' incompatible with subtype '{subtype}'" if not unit_ok else "source URL not confirmed"
            note = f"Flagged unverified during catalog sync: {reason}."

        is_mrp = bool(brand and brand.lower() in MRP_RETAILERS)
        pid = _deterministic_product_id(brand, source_url, name, subtype)
        record = ProductRecord(
            product_id=pid,
            name=name,
            category=category,
            item_subtype=subtype,
            brand=brand,
            price_inr=round(price, 2),
            unit=unit,
            quantity_basis=_quantity_basis(unit),
            dimensions=_extract_dimensions(f"{name} {spec}"),
            material_and_finish=_extract_material_and_finish(name, spec),
            image_url=None,  # Never fabricate image URLs
            source_url=source_url,
            city_availability=doc.get("location") or None,
            gst_included_in_mrp=is_mrp,
            gst_rate_pct=None,  # Do not guess GST rate when not separately published
            delivery_cost_inr=None,  # Kept transparently in separate estimate allowance
            installation_cost_inr=None,  # Kept transparently in labour allowance
            budget_tier=_classify_product_tier(subtype, price),
            style_tags=_derive_style_tags(name, spec, brand),
            room_types=SUBTYPE_ROOM_TYPES.get(subtype, ["other"]),
            verification_date=doc.get("date_researched") if v_status != "unverified" else None,
            verification_status=v_status,  # type: ignore[arg-type]
            source_notes=note,
        )

        payload = build_product_document(record)
        prod_coll.update_one(
            {"product_id": pid},
            {"$set": payload, "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        synced += 1

    logger.info("Synced %d product(s) into MongoDB `products` (%d flagged unverified).", synced, unverified_count)
    return {"synced": synced, "unverified": unverified_count}


def list_catalog_products(
    db: Optional[Database],
    *,
    category: Optional[str] = None,
    item_subtype: Optional[str] = None,
    budget_tier: Optional[str] = None,
    max_price_inr: Optional[float] = None,
    verified_only: bool = False,
    limit: int = 100,
) -> List[ProductRecord]:
    """Query the MongoDB `products` collection with optional filters."""
    if db is None:
        return []
    query: Dict[str, Any] = {}
    if category:
        query["category"] = category
    if item_subtype:
        query["item_subtype"] = item_subtype.strip().lower()
    if budget_tier:
        query["budget_tier"] = budget_tier
    if max_price_inr is not None and max_price_inr > 0:
        query["price_inr"] = {"$lte": float(max_price_inr)}
    if verified_only:
        query["verification_status"] = {"$ne": "unverified"}

    cursor = get_products_collection(db).find(query).sort("price_inr", 1).limit(max(1, min(200, limit)))
    return [_doc_to_product_record(doc) for doc in cursor]


def get_verified_products_by_category(db: Optional[Database]) -> Dict[str, List[ProductRecord]]:
    """Load verified products from MongoDB `products`, grouped by category."""
    if db is None:
        return {}
    records = list_catalog_products(db, verified_only=True, limit=200)
    grouped: Dict[str, List[ProductRecord]] = {}
    for rec in records:
        grouped.setdefault(rec.category, []).append(rec)
    return grouped
