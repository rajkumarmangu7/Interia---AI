"""Free, self-hosted Crawl4AI renovation price research service (robots.txt compliant).

Compliance, validation & honesty rules:
- Strictly respects robots.txt (both pre-check via urllib.robotparser and Crawl4AI check_robots_txt=True).
- Never bypasses CAPTCHAs, anti-bot challenges, login walls, or HTTP 403/429/503 blocks.
- Does NOT use stealth spoofing or paid proxy/scraping services.
- Validates BOTH semantic category/subtype (rejecting off-category cross-sell cards like
  a side table scraped from a lighting page or a tray scraped from a bed page) AND INR
  price sanity bounds BEFORE saving.
- Deduplicates cleanly in MongoDB Atlas `interia_ai.pricing_research` via upsert on
  (city_normalized, category, source_url).
- Labels all fetched online prices honestly as 'published_online_price' (never 'verified_supplier_quotation').
"""

import asyncio
import json
import math
import re
import urllib.robotparser
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
try:
    from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig
    CRAWL4AI_AVAILABLE = True
except ImportError:  # Lightweight cloud deployments (e.g. Render Free 512 MB)
    AsyncWebCrawler = Any  # type: ignore[misc,assignment]
    BrowserConfig = None  # type: ignore[misc,assignment]
    CacheMode = None  # type: ignore[misc,assignment]
    CrawlerRunConfig = None  # type: ignore[misc,assignment]
    CRAWL4AI_AVAILABLE = False
from pymongo.database import Database

from app.database.mongodb import get_pricing_research_collection
from app.schemas.pricing_schema import (
    ALL_RESEARCH_CATEGORIES,
    ResearchCategory,
    ResearchedPriceRecord,
)
from app.utils.logger import get_logger
from app.utils.tls import inject_system_truststore

logger = get_logger(__name__)

RESEARCH_USER_AGENT = "InteriaAI-PriceResearch/1.0 (+https://github.com/rajkumarmangu7/Interia---AI)"

# Publicly accessible Indian interior retailer / brand catalog pages (robots.txt allowed).
SEED_CATALOG_SOURCES: Dict[str, List[Dict[str, str]]] = {
    "furniture": [
        {
            "source_name": "IKEA India",
            "url": "https://www.ikea.com/in/en/cat/beds-bm003/",
            "default_unit": "piece",
            "expected_subtype": "bed",
            "room_hint": "bedroom",
        },
        {
            "source_name": "IKEA India",
            "url": "https://www.ikea.com/in/en/cat/sofas-fu003/",
            "default_unit": "piece",
            "expected_subtype": "sofa",
            "room_hint": "living room",
        },
        {
            "source_name": "IKEA India",
            "url": "https://www.ikea.com/in/en/cat/desks-computer-desks-20649/",
            "default_unit": "piece",
            "expected_subtype": "desk",
            "room_hint": "study room",
        },
        {
            "source_name": "IKEA India",
            "url": "https://www.ikea.com/in/en/cat/dining-sets-19145/",
            "default_unit": "piece",
            "expected_subtype": "dining_set",
            "room_hint": "dining room",
        },
        {
            "source_name": "IKEA India",
            "url": "https://www.ikea.com/in/en/cat/shelving-units-10398/",
            "default_unit": "piece",
            "expected_subtype": "shelving",
            "room_hint": "kitchen",
        },
    ],
    "wardrobes_and_storage": [
        {
            "source_name": "IKEA India",
            "url": "https://www.ikea.com/in/en/cat/wardrobes-19053/",
            "default_unit": "piece",
            "expected_subtype": "wardrobe",
            "room_hint": "bedroom",
        },
    ],
    "curtains_and_furnishings": [
        {
            "source_name": "IKEA India",
            "url": "https://www.ikea.com/in/en/cat/curtains-10700/",
            "default_unit": "set",
            "expected_subtype": "curtain",
            "room_hint": "any",
        },
        {
            "source_name": "IKEA India",
            "url": "https://www.ikea.com/in/en/cat/rugs-10653/",
            "default_unit": "piece",
            "expected_subtype": "rug",
            "room_hint": "any",
        },
    ],
    "lighting": [
        {
            "source_name": "IKEA India",
            "url": "https://www.ikea.com/in/en/cat/lighting-li001/",
            "default_unit": "piece",
            "expected_subtype": "lamp",
            "room_hint": "any",
        },
    ],
    "decor": [
        {
            "source_name": "IKEA India",
            "url": "https://www.ikea.com/in/en/cat/decoration-de001/",
            "default_unit": "piece",
            "expected_subtype": "wall_decor",
            "room_hint": "any",
        },
    ],
    "paint_and_wall_treatments": [
        {
            "source_name": "Asian Paints",
            "url": "https://www.asianpaints.com/products/paints-and-textures/interior-walls.html",
            "default_unit": "litre",
            "expected_subtype": "paint",
            "room_hint": "any",
        },
        {
            "source_name": "Berger Paints",
            "url": "https://www.bergerpaints.com/products/interior-wall-coatings",
            "default_unit": "litre",
            "expected_subtype": "paint",
            "room_hint": "any",
        },
    ],
    "flooring": [
        {
            "source_name": "Orientbell Tiles",
            "url": "https://www.orientbell.com/tiles/vitrified-tiles",
            "default_unit": "sqft",
            "expected_subtype": "flooring",
            "room_hint": "any",
        },
        {
            "source_name": "Orientbell Tiles",
            "url": "https://www.orientbell.com/tiles/floor-tiles",
            "default_unit": "sqft",
            "expected_subtype": "flooring",
            "room_hint": "any",
        },
    ],
}

# Strict semantic keyword validation to prevent cross-sell contamination
# (e.g. rejects "FRÖTORP Side table" from lighting, "APOTEKARE" box from beds).
SUBTYPE_REQUIRED_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "bed": ("bed frame", "queen bed", "king bed", "double bed", "single bed", "bed with", "ottoman bed", "divan", "daybed", "bed,"),
    "sofa": ("sofa", "couch", "loveseat", "sectional", "chaise", "armchair", "settee", "3-seat", "2-seat"),
    "tv_unit": ("tv bench", "tv unit", "media unit", "tv stand", "tv cabinet"),
    "bedside_table": ("bedside table", "nightstand", "chest of 2 drawers"),
    "desk": ("desk", "workstation", "study table", "computer table"),
    "dining_set": ("dining", "table and", "table +", "4-seat", "6-seat"),
    "shelving": ("shelf", "shelving", "rack", "bookcase", "storage unit", "trolley", "clothes rack", "cabinet"),
    "wardrobe": ("wardrobe", "closet", "almirah", "pax", "kleppstad", "nodeland", "brimnes", "armoire"),
    "curtain": ("curtain", "drape", "sheer", "block-out", "blackout", "blind"),
    "rug": ("rug", "carpet", "mat", "dhurrie", "runner"),
    "lamp": ("lamp", "light", "led", "pendant", "bulb", "sconce", "lantern", "chandelier", "ceiling", "spotlight", "shade"),
    "wall_decor": ("frame", "vase", "mirror", "poster", "art", "plant", "planter", "pot", "candle", "clock", "cushion", "decor"),
    "paint": ("paint", "emulsion", "distemper", "enamel", "primer", "putty", "finish", "coat"),
    "flooring": ("tile", "pgvt", "dgvt", "gvt", "vitrified", "ceramic", "plank", "vinyl", "spc", "laminate", "floor", "wood", "marble", "softpunch"),
}

SUBTYPE_EXCLUDED_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "bed": ("mattress only", "sheet", "pillow", "quilt", "cover", "tray", "box", "lamp", "side table", "coffee table", "wardrobe", "bedside table", "headboard only", "slatted bed base", "bed pocket", "bed tent", "bed canopy", "bed curtain", "cot"),
    "sofa": ("cover", "cushion only", "slipcover", "footstool only", "throw", "side table", "coffee table"),
    "tv_unit": ("bracket", "mount", "cable", "door only", "leg only"),
    "bedside_table": ("lamp", "tray only", "knob", "handle"),
    "desk": ("chair only", "lamp", "mat", "organizer", "pad", "drawer insert", "cable"),
    "dining_set": ("chair only", "placemat", "runner", "tablecloth", "napkin"),
    "shelving": ("box", "basket", "tray", "hook", "corner fitting", "extra shelf", "lid", "knob", "handle", "glass door", "door,"),
    "wardrobe": ("hanger", "lighting strip", "drawer divider", "box", "handle", "knob", "lid"),
    "curtain": ("rod", "ring", "hook", "tie-back", "bracket", "track"),
    "rug": ("anti-slip", "underlay", "gripper"),
    "lamp": ("side table", "coffee table", "chair", "sofa", "wardrobe", "bed frame", "desk", "shelf"),
    "wall_decor": ("wardrobe", "bed frame", "sofa", "table"),
}

# Sanity bounds (INR) per subtype
SUBTYPE_PRICE_BOUNDS: Dict[str, Tuple[float, float]] = {
    "bed": (4_000.0, 180_000.0),
    "sofa": (8_000.0, 220_000.0),
    "tv_unit": (2_500.0, 80_000.0),
    "bedside_table": (699.0, 25_000.0),
    "desk": (2_500.0, 80_000.0),
    "dining_set": (6_000.0, 180_000.0),
    "shelving": (499.0, 45_000.0),
    "wardrobe": (5_000.0, 180_000.0),
    "curtain": (499.0, 25_000.0),
    "rug": (799.0, 40_000.0),
    "lamp": (299.0, 40_000.0),
    "wall_decor": (149.0, 15_000.0),
    "paint": (5.0, 20_000.0),
    "flooring": (30.0, 600.0),
}

CATEGORY_PRICE_BOUNDS: Dict[str, Tuple[float, float]] = {
    "furniture": (1_500.0, 300_000.0),
    "wardrobes_and_storage": (5_000.0, 250_000.0),
    "paint_and_wall_treatments": (5.0, 25_000.0),
    "flooring": (15.0, 600.0),
    "lighting": (299.0, 80_000.0),
    "curtains_and_furnishings": (499.0, 80_000.0),
    "decor": (149.0, 50_000.0),
    "labour_and_installation": (5.0, 100_000.0),
    "transport_and_other_expenses": (200.0, 50_000.0),
}

_BLOCK_SIGNALS = (
    "verify you are human",
    "cf-turnstile",
    "hcaptcha",
    "recaptcha",
    "access denied",
    "attention required! | cloudflare",
    "pardon our interruption",
)

_robots_cache: Dict[str, Tuple[bool, Optional[urllib.robotparser.RobotFileParser]]] = {}


def _is_valid_http_url(url: Optional[str]) -> bool:
    if not isinstance(url, str) or not url.strip():
        return False
    p = urlparse(url.strip())
    return p.scheme.lower() in ("http", "https") and bool(p.netloc)


def _check_robots_allowed(url: str) -> bool:
    """Strictly check robots.txt for the target URL. Fails closed on explicit Disallow."""
    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    if origin not in _robots_cache:
        robots_url = f"{origin}/robots.txt"
        inject_system_truststore()
        try:
            resp = httpx.get(
                robots_url,
                timeout=8.0,
                follow_redirects=True,
                headers={"User-Agent": RESEARCH_USER_AGENT},
            )
            if resp.status_code == 200:
                rp = urllib.robotparser.RobotFileParser()
                rp.parse(resp.text.splitlines())
                _robots_cache[origin] = (True, rp)
            elif resp.status_code in (401, 403):
                _robots_cache[origin] = (False, None)
            else:
                _robots_cache[origin] = (True, None)
        except Exception as exc:
            logger.warning("robots.txt check failed for %s: %s", origin, type(exc).__name__)
            return False

    ok, rp = _robots_cache[origin]
    if not ok:
        return False
    if rp is None:
        return True
    return bool(rp.can_fetch(RESEARCH_USER_AGENT, url) and rp.can_fetch("*", url))


def _parse_inr_number(raw: Any) -> Optional[float]:
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        val = float(raw)
        return round(val, 2) if math.isfinite(val) and val > 0 else None
    if isinstance(raw, str):
        cleaned = raw.replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").replace("INR", "").strip()
        m = re.search(r"(\d+(?:\.\d{1,2})?)", cleaned)
        if not m:
            return None
        val = float(m.group(1))
        return round(val, 2) if math.isfinite(val) and val > 0 else None
    return None


def _within_bounds(category: str, price_inr: float, subtype: Optional[str] = None) -> bool:
    if subtype and subtype in SUBTYPE_PRICE_BOUNDS:
        low, high = SUBTYPE_PRICE_BOUNDS[subtype]
        return low <= price_inr <= high
    low, high = CATEGORY_PRICE_BOUNDS.get(category, (10.0, 500_000.0))
    return low <= price_inr <= high


def classify_and_validate_product(
    name: str,
    specification: str,
    category: str,
    price_inr: float,
    expected_subtype: Optional[str] = None,
) -> Optional[str]:
    """Validate that an extracted product genuinely belongs to its category/subtype and price band.

    Returns the validated item_subtype string, or None if the item is off-category/cross-sell noise.
    """
    combined = f"{name or ''} {specification or ''}".strip().lower()
    if not combined:
        return None

    def _matches(subtype: str) -> bool:
        req = SUBTYPE_REQUIRED_KEYWORDS.get(subtype, ())
        excl = SUBTYPE_EXCLUDED_KEYWORDS.get(subtype, ())
        if excl and any(k in combined for k in excl):
            return False
        if req and not any(k in combined for k in req):
            # Also accept bare "bed" carefully for beds when clearly a frame
            if subtype == "bed" and re.search(r"\bbed\b", combined) and not any(
                w in combined for w in ("bedside", "bedding", "bedsheet", "bedspread")
            ):
                pass
            else:
                return False
        return _within_bounds(category, price_inr, subtype)

    if expected_subtype:
        return expected_subtype if _matches(expected_subtype) else None

    # Infer subtype within category if no expected_subtype provided
    cat_subtypes = {
        "furniture": ("bed", "sofa", "desk", "dining_set", "shelving"),
        "wardrobes_and_storage": ("wardrobe",),
        "curtains_and_furnishings": ("curtain", "rug"),
        "lighting": ("lamp",),
        "decor": ("wall_decor",),
        "paint_and_wall_treatments": ("paint",),
        "flooring": ("flooring",),
    }
    for st in cat_subtypes.get(category, ()):
        if _matches(st):
            return st
    return None


def _is_blocked_page(status_code: Optional[int], html: str) -> bool:
    if status_code is not None and status_code >= 400:
        return True
    lower = (html or "")[:12000].lower()
    return any(sig in lower for sig in _BLOCK_SIGNALS)


def _extract_jsonld_products(
    html: str,
    page_url: str,
    source_name: str,
    category: str,
    default_unit: str,
    expected_subtype: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Deterministically extract & semantically validate schema.org Product/Offer INR entries."""
    results: List[Dict[str, Any]] = []
    soup = BeautifulSoup(html or "", "lxml")
    scripts = soup.find_all("script", attrs={"type": re.compile(r"application/ld\+json", re.I)})

    def visit(node: Any) -> None:
        if isinstance(node, list):
            for el in node:
                visit(el)
            return
        if not isinstance(node, dict):
            return
        node_type = str(node.get("@type") or "").lower()
        if node_type == "itemlist" and isinstance(node.get("itemListElement"), list):
            for entry in node["itemListElement"]:
                visit((entry.get("item") or entry) if isinstance(entry, dict) else entry)
            return
        if "product" in node_type:
            name = str(node.get("name") or "").strip()[:140]
            offers = node.get("offers")
            offer_dict = offers[0] if isinstance(offers, list) and offers else (offers if isinstance(offers, dict) else {})
            currency = str(offer_dict.get("priceCurrency") or "").upper()
            raw_price = offer_dict.get("price") or offer_dict.get("lowPrice")
            price = _parse_inr_number(raw_price)
            desc = str(node.get("description") or "").strip()[:220]
            if name and price is not None and currency in ("", "INR"):
                subtype = classify_and_validate_product(name, desc, category, price, expected_subtype)
                if subtype:
                    prod_url = offer_dict.get("url") or node.get("url") or page_url
                    if isinstance(prod_url, str) and not prod_url.startswith("http"):
                        prod_url = urljoin(page_url, prod_url)
                    if not _is_valid_http_url(prod_url):
                        prod_url = page_url
                    results.append(
                        {
                            "item_name": name,
                            "item_subtype": subtype,
                            "specification": desc or f"Listed online by {source_name}",
                            "price_inr": price,
                            "unit": default_unit,
                            "source_name": source_name,
                            "source_url": prod_url,
                            "extraction_method": "json_ld",
                        }
                    )
            return
        for v in node.values():
            if isinstance(v, (dict, list)):
                visit(v)

    for sc in scripts:
        raw = sc.string or sc.get_text() or ""
        if not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            continue
        visit(data)
    return results


def _extract_dom_product_cards(
    html: str,
    page_url: str,
    source_name: str,
    category: str,
    default_unit: str,
    expected_subtype: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Extract & semantically validate real product cards containing title + link + INR price."""
    results: List[Dict[str, Any]] = []
    soup = BeautifulSoup(html or "", "lxml")
    seen_urls = set()

    ikea_cards = soup.select("[data-testid='plp-product-card'], .plp-fragment-wrapper")
    for card in ikea_cards:
        title_el = card.select_one(
            ".plp-price-module__product-name, .pip-header-section__title--big, [class*='product-name']"
        )
        desc_el = card.select_one(
            ".plp-price-module__description, [class*='product-description']"
        )
        price_el = card.select_one(
            ".plp-price__integer, [data-testid='plp-product-price'], .plp-price-module__current-price"
        )
        link_el = card.select_one("a[href*='/p/']") or card.select_one("a[href]")
        if not title_el or not price_el:
            continue
        title = title_el.get_text(" ", strip=True)
        desc = desc_el.get_text(" ", strip=True) if desc_el else ""
        price = _parse_inr_number(price_el.get_text(" ", strip=True))
        if not title or price is None:
            continue
        subtype = classify_and_validate_product(title, desc, category, price, expected_subtype)
        if not subtype:
            continue
        href = urljoin(page_url, link_el["href"]) if link_el and link_el.get("href") else page_url
        if not _is_valid_http_url(href) or href in seen_urls:
            continue
        seen_urls.add(href)
        results.append(
            {
                "item_name": title[:140],
                "item_subtype": subtype,
                "specification": desc[:220] or f"Listed online by {source_name}",
                "price_inr": price,
                "unit": default_unit,
                "source_name": source_name,
                "source_url": href,
                "extraction_method": "dom_card",
            }
        )
        if len(results) >= 12:
            return results

    if not results and "orientbell.com" in page_url:
        # Dedicated Orientbell per-sqft MRP parser (e.g. "PGVT Calacutta Super White MRP ₹ 145 /- Sq.ft Size 600x1200 mm")
        ob_re = re.compile(
            r"([A-Za-z0-9][A-Za-z0-9\s\-&/().]{3,80}?)\s+MRP\s*₹\s*([\d,]+(?:\.\d{1,2})?)\s*/?\-?\s*Sq\.?\s*ft(?:\s+.*?Size\s*([0-9xX\s]+mm))?",
            re.I,
        )
        for el in soup.find_all(["div", "li", "article"], limit=8000):
            text = el.get_text(" ", strip=True)
            if "₹" not in text or "sq.ft" not in text.lower() or len(text) < 25 or len(text) > 280:
                continue
            m = ob_re.search(text)
            if not m:
                continue
            raw_name = re.sub(
                r"^(?:Previous|Next|Find Similar|Try in my room|\s)+",
                "",
                m.group(1),
                flags=re.I,
            ).strip()[:100]
            price = _parse_inr_number(m.group(2))
            size_txt = (m.group(3) or "").strip()
            if not raw_name or price is None or not _within_bounds(category, price, "flooring"):
                continue
            link_el = el.find("a", href=True)
            href = urljoin(page_url, link_el["href"]) if link_el and link_el.get("href") else page_url
            if not _is_valid_http_url(href) or href in seen_urls:
                continue
            seen_urls.add(href)
            spec = f"Vitrified/floor tile, {size_txt}" if size_txt else "Published per-sqft MRP tile listing"
            results.append(
                {
                    "item_name": raw_name,
                    "item_subtype": "flooring",
                    "specification": spec,
                    "price_inr": price,
                    "unit": "sqft",
                    "source_name": source_name,
                    "source_url": href,
                    "extraction_method": "dom_orientbell_sqft",
                }
            )
            if len(results) >= 12:
                return results

    if not results:
        price_re = re.compile(r"(?:₹|Rs\.?\s*)\s*([\d,]+(?:\.\d{1,2})?)")
        for block in soup.select("article, [class*='product'], [class*='card']"):
            text = block.get_text(" ", strip=True)
            if len(text) < 15 or len(text) > 500:
                continue
            m = price_re.search(text)
            if not m:
                continue
            price = _parse_inr_number(m.group(1))
            if price is None:
                continue
            link_el = block.select_one("a[href]")
            title_el = block.select_one("h2, h3, h4, [class*='title'], [class*='name']") or link_el
            if not title_el:
                continue
            name = title_el.get_text(" ", strip=True)[:120]
            if not name or len(name) < 3 or name.lower().startswith(("rs", "₹")):
                continue
            subtype = classify_and_validate_product(name, text, category, price, expected_subtype)
            if not subtype:
                continue
            href = urljoin(page_url, link_el["href"]) if link_el and link_el.get("href") else page_url
            if not _is_valid_http_url(href) or href in seen_urls:
                continue
            seen_urls.add(href)
            unit = default_unit
            lower_t = text.lower()
            if "per sq" in lower_t or "/sq" in lower_t:
                unit = "sqft"
            elif "per l" in lower_t or "/l" in lower_t or "1 l" in lower_t or "litre" in lower_t:
                unit = "litre"
            results.append(
                {
                    "item_name": name,
                    "item_subtype": subtype,
                    "specification": f"Extracted from public listing on {source_name}",
                    "price_inr": price,
                    "unit": unit,
                    "source_name": source_name,
                    "source_url": href,
                    "extraction_method": "dom_generic",
                }
            )
            if len(results) >= 12:
                break

    return results


def _select_sources(category: str, room_type: str) -> List[Dict[str, str]]:
    candidates = SEED_CATALOG_SOURCES.get(category, [])
    if not candidates:
        return []
    room_norm = (room_type or "").strip().lower()
    matched = [c for c in candidates if c.get("room_hint") in (room_norm, "any")]
    return matched if matched else candidates[:2]


def _pick_tier_spread(items: List[Dict[str, Any]], max_items: int = 4) -> List[Dict[str, Any]]:
    """Keep budget, mid, and higher-tier real listings so every budget tier can match cleanly."""
    if len(items) <= max_items:
        return sorted(items, key=lambda x: x["price_inr"])
    s = sorted(items, key=lambda x: x["price_inr"])
    indices = sorted({int(round(i * (len(s) - 1) / (max_items - 1))) for i in range(max_items)})
    return [s[idx] for idx in indices]


def _serialize_doc(doc: Dict[str, Any]) -> ResearchedPriceRecord:
    return ResearchedPriceRecord(
        id=str(doc["_id"]) if doc.get("_id") is not None else None,
        category=doc["category"],
        item_subtype=doc.get("item_subtype"),
        item_name=doc["item_name"],
        specification=doc.get("specification") or "",
        price_inr=doc.get("price_inr"),
        unit=doc.get("unit") or "piece",
        source_name=doc.get("source_name"),
        source_url=doc.get("source_url"),
        grounded_url_confirmed=bool(doc.get("grounded_url_confirmed", False)),
        location=doc.get("location") or "",
        date_researched=doc.get("date_researched") or "",
        verification_status=doc.get("verification_status") or "indicative_estimate",
        research_model=doc.get("research_model"),
        notes=doc.get("notes"),
        created_at=doc.get("created_at"),
    )


class Crawl4AIPricingService:
    """Free, self-hosted, robots.txt-compliant Indian retailer price scraper using Crawl4AI."""

    async def _crawl_single_page(
        self,
        crawler: AsyncWebCrawler,
        url: str,
        timeout_ms: int = 25000,
    ) -> Tuple[Optional[int], str, str, Optional[str]]:
        if not _check_robots_allowed(url):
            return None, "", "", "robots.txt disallows automated access"

        run_cfg = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS,
            check_robots_txt=True,
            page_timeout=timeout_ms,
            delay_before_return_html=4.0,
            user_agent=RESEARCH_USER_AGENT,
            word_count_threshold=5,
        )
        try:
            result = await crawler.arun(url=url, config=run_cfg)
        except Exception as exc:
            logger.warning("Crawl4AI fetch failed for %s: %s", url, type(exc).__name__)
            return None, "", "", f"fetch error ({type(exc).__name__})"

        if not getattr(result, "success", False):
            err = str(getattr(result, "error_message", "fetch unsuccessful"))[:160]
            return getattr(result, "status_code", None), "", "", err

        status_code = getattr(result, "status_code", None)
        html = getattr(result, "html", "") or ""
        md = getattr(result, "markdown", "") or ""
        if _is_blocked_page(status_code, html):
            return status_code, "", "", f"blocked or bot-challenge detected (HTTP {status_code})"
        return status_code, html, str(md), None

    async def research_city_prices_async(
        self,
        *,
        city: str,
        room_type: str = "bedroom",
        categories: Optional[List[ResearchCategory]] = None,
        user_id: str = "auto_crawl4ai",
        db: Optional[Database] = None,
        max_per_source: int = 4,
    ) -> Dict[str, Any]:
        """Crawl robots.txt-allowed pages, semantically validate items, and upsert to Atlas."""
        if not CRAWL4AI_AVAILABLE:
            logger.info("Crawl4AI is not installed in this environment; skipping live scrape.")
            return {
                "city": (city or "India").strip(),
                "total_records": 0,
                "saved_records": [],
                "crawled_urls": [],
                "skipped_pages": [{"reason": "crawl4ai not installed on this deployment"}],
                "fetch_method": "crawl4ai_unavailable",
            }
        city_clean = (city or "India").strip()
        city_norm = city_clean.lower()
        target_cats = list(categories) if categories else list(SEED_CATALOG_SOURCES.keys())
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        now_dt = datetime.now(timezone.utc)

        browser_cfg = BrowserConfig(
            headless=True,
            verbose=False,
            user_agent=RESEARCH_USER_AGENT,
        )

        saved_records: List[ResearchedPriceRecord] = []
        skipped_pages: List[Dict[str, str]] = []
        crawled_urls: List[str] = []

        async with AsyncWebCrawler(config=browser_cfg) as crawler:
            for cat in target_cats:
                if cat not in ALL_RESEARCH_CATEGORIES:
                    continue
                sources = _select_sources(cat, room_type)

                for src in sources:
                    url = src["url"]
                    src_name = src["source_name"]
                    default_unit = src["default_unit"]
                    expected_subtype = src.get("expected_subtype")

                    status_code, html, _md, skip_reason = await self._crawl_single_page(crawler, url)
                    if skip_reason:
                        skipped_pages.append({"category": cat, "url": url, "reason": skip_reason})
                        logger.info("Crawl4AI skipped %s (%s): %s", url, cat, skip_reason)
                        continue

                    crawled_urls.append(url)
                    extracted = _extract_jsonld_products(
                        html, url, src_name, cat, default_unit, expected_subtype
                    )
                    if not extracted:
                        extracted = _extract_dom_product_cards(
                            html, url, src_name, cat, default_unit, expected_subtype
                        )

                    if not extracted:
                        skipped_pages.append(
                            {
                                "category": cat,
                                "url": url,
                                "reason": "no semantically valid INR product/price elements found",
                            }
                        )
                        continue

                    chosen = _pick_tier_spread(extracted, max_items=max_per_source)
                    logger.info(
                        "Crawl4AI validated %d/%d item(s) for %s/%s from %s (HTTP %s)",
                        len(chosen),
                        len(extracted),
                        cat,
                        expected_subtype,
                        src_name,
                        status_code,
                    )

                    for item in chosen:
                        doc_fields: Dict[str, Any] = {
                            "city": city_clean,
                            "city_normalized": city_norm,
                            "category": cat,
                            "item_subtype": item.get("item_subtype") or expected_subtype,
                            "item_name": item["item_name"],
                            "specification": item["specification"],
                            "price_inr": item["price_inr"],
                            "unit": item["unit"],
                            "source_name": item["source_name"],
                            "source_url": item["source_url"],
                            "grounded_url_confirmed": True,
                            "location": f"{city_clean}, India (online India catalog price)",
                            "date_researched": date_str,
                            "verification_status": "published_online_price",
                            "research_model": "crawl4ai-0.9.6",
                            "fetch_method": "crawl4ai",
                            "extraction_method": item.get("extraction_method"),
                            "robots_checked": True,
                            "notes": (
                                f"Semantically validated public listing from {item['source_name']} via Crawl4AI "
                                f"(robots.txt allowed). Published online India price — not a supplier quotation."
                            ),
                            "created_by_user_id": user_id,
                            "created_at": now_dt,
                        }
                        if db is not None:
                            coll = get_pricing_research_collection(db)
                            # Upsert by (city_normalized, category, source_url) — ZERO duplicates!
                            coll.update_one(
                                {
                                    "city_normalized": city_norm,
                                    "category": cat,
                                    "source_url": item["source_url"],
                                },
                                {"$set": doc_fields},
                                upsert=True,
                            )
                            stored_doc = coll.find_one(
                                {
                                    "city_normalized": city_norm,
                                    "category": cat,
                                    "source_url": item["source_url"],
                                }
                            )
                            if stored_doc:
                                saved_records.append(_serialize_doc(stored_doc))
                        else:
                            saved_records.append(_serialize_doc(doc_fields))

        return {
            "city": city_clean,
            "date_researched": date_str,
            "fetch_method": "crawl4ai",
            "total_records": len(saved_records),
            "crawled_urls": crawled_urls,
            "skipped_pages": skipped_pages,
            "records": saved_records,
        }

    def research_city_prices(
        self,
        *,
        city: str,
        room_type: str = "bedroom",
        categories: Optional[List[ResearchCategory]] = None,
        user_id: str = "auto_crawl4ai",
        db: Optional[Database] = None,
        max_per_source: int = 4,
    ) -> Dict[str, Any]:
        coro = self.research_city_prices_async(
            city=city,
            room_type=room_type,
            categories=categories,
            user_id=user_id,
            db=db,
            max_per_source=max_per_source,
        )
        try:
            asyncio.get_running_loop()
            import concurrent.futures

            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(asyncio.run, coro).result(timeout=180)
        except RuntimeError:
            return asyncio.run(coro)


crawl4ai_pricing_service = Crawl4AIPricingService()
