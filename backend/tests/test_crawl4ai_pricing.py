"""Unit tests for Crawl4AI price extraction, robots.txt enforcement, and validation."""

from app.services.crawl4ai_pricing_service import (
    _extract_dom_product_cards,
    _extract_jsonld_products,
    _is_blocked_page,
    _within_bounds,
)


def test_crawl4ai_extracts_jsonld_inr_products_and_rejects_bad_currency():
    html = """
    <html><head>
      <script type="application/ld+json">
      {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "itemListElement": [
          {
            "@type": "Product",
            "name": "SLATTUM Upholstered bed frame",
            "description": "Queen 160x200 cm, Vissle dark grey",
            "url": "/in/en/p/slattum-bed-123/",
            "offers": {"@type": "Offer", "price": "11990", "priceCurrency": "INR"}
          },
          {
            "@type": "Product",
            "name": "US Bed",
            "offers": {"@type": "Offer", "price": "299", "priceCurrency": "USD"}
          },
          {
            "@type": "Product",
            "name": "Bogus 1 Rupee Bed",
            "offers": {"@type": "Offer", "price": "1", "priceCurrency": "INR"}
          }
        ]
      }
      </script>
    </head><body></body></html>
    """
    items = _extract_jsonld_products(
        html,
        "https://www.ikea.com/in/en/cat/beds-bm003/",
        "IKEA India",
        "furniture",
        "piece",
    )
    assert len(items) == 1
    assert items[0]["item_name"] == "SLATTUM Upholstered bed frame"
    assert items[0]["price_inr"] == 11990.0
    assert items[0]["unit"] == "piece"
    assert items[0]["source_url"] == "https://www.ikea.com/in/en/p/slattum-bed-123/"


def test_crawl4ai_extracts_dom_product_cards():
    html = """
    <div data-testid="plp-product-card">
      <a href="/in/en/p/songesand-wardrobe-456/">
        <span class="plp-price-module__product-name">SONGESAND</span>
        <span class="plp-price-module__description">Wardrobe, white, 120x60x191 cm</span>
        <span class="plp-price__integer">19,990</span>
      </a>
    </div>
    """
    items = _extract_dom_product_cards(
        html,
        "https://www.ikea.com/in/en/cat/wardrobes-19053/",
        "IKEA India",
        "wardrobes_and_storage",
        "piece",
    )
    assert len(items) == 1
    assert items[0]["item_name"] == "SONGESAND"
    assert items[0]["price_inr"] == 19990.0
    assert items[0]["source_url"] == "https://www.ikea.com/in/en/p/songesand-wardrobe-456/"


def test_crawl4ai_detects_blocked_pages_and_enforces_bounds():
    assert _is_blocked_page(403, "<html>Forbidden</html>") is True
    assert _is_blocked_page(429, "<html>Too many requests</html>") is True
    assert _is_blocked_page(200, "<html>Please verify you are human (cf-turnstile)</html>") is True
    assert _is_blocked_page(200, "<html>Normal catalog page</html>") is False

    assert _within_bounds("furniture", 11990.0) is True
    assert _within_bounds("furniture", 10.0) is False
    assert _within_bounds("flooring", 85.0) is True
    assert _within_bounds("flooring", 5000.0) is False


def test_crawl4ai_rejects_cross_sell_contamination_and_validates_subtypes():
    from app.schemas.budget_schema import RoomDimensions
    from app.schemas.pricing_schema import ResearchedPriceRecord
    from app.services.cost_estimation_service import estimate_renovation_budget
    from app.services.crawl4ai_pricing_service import classify_and_validate_product

    # Side table on lighting page MUST be rejected!
    assert classify_and_validate_product("FRÖTORP Side table", "black glass", "lighting", 7990.0, "lamp") is None
    # Tray/box on bed page MUST be rejected!
    assert classify_and_validate_product("APOTEKARE", "storage tray", "furniture", 1990.0, "bed") is None
    # Genuine bed frame & wardrobe & pendant lamp MUST pass!
    assert classify_and_validate_product("SLATTUM", "Upholstered bed frame, 160x200 cm", "furniture", 11990.0, "bed") == "bed"
    assert classify_and_validate_product("KLEPPSTAD", "Wardrobe with 3 doors, white", "wardrobes_and_storage", 12990.0, "wardrobe") == "wardrobe"
    assert classify_and_validate_product("VINDKAST Pendant lamp", "white 50 cm", "lighting", 4490.0, "lamp") == "lamp"
    assert classify_and_validate_product("PGVT Calacutta Super White", "600x1200 mm tile", "flooring", 145.0, "flooring") == "flooring"
    assert classify_and_validate_product("MICKE", "Desk, white, 142x50 cm", "furniture", 8990.0, "desk") == "desk"

    # Subtype isolation & price-band guard in cost estimator
    candidates = {
        "furniture": [
            ResearchedPriceRecord(
                category="furniture", item_subtype="bed", item_name="SLATTUM bed frame",
                specification="Queen upholstered", price_inr=11990.0, unit="piece",
                source_name="IKEA India", source_url="https://www.ikea.com/in/en/p/slattum/",
                grounded_url_confirmed=True, location="Bengaluru, India",
                date_researched="2026-12-26", verification_status="published_online_price",
            ),
            ResearchedPriceRecord(
                category="furniture", item_subtype="bed", item_name="SONGESAND bed frame",
                specification="Queen with storage", price_inr=19990.0, unit="piece",
                source_name="IKEA India", source_url="https://www.ikea.com/in/en/p/songesand/",
                grounded_url_confirmed=True, location="Bengaluru, India",
                date_researched="2026-12-26", verification_status="published_online_price",
            ),
            ResearchedPriceRecord(
                category="furniture", item_subtype="bed", item_name="APOTEKARE tray",
                specification="box", price_inr=1990.0, unit="piece",
                source_name="IKEA India", source_url="https://www.ikea.com/in/en/p/apotekare/",
                grounded_url_confirmed=True, location="Bengaluru, India",
                date_researched="2026-12-26", verification_status="published_online_price",
            ),
        ],
        "wardrobes_and_storage": [
            ResearchedPriceRecord(
                category="wardrobes_and_storage", item_subtype="wardrobe", item_name="KLEPPSTAD Wardrobe",
                specification="3 doors white", price_inr=12990.0, unit="piece",
                source_name="IKEA India", source_url="https://www.ikea.com/in/en/p/kleppstad/",
                grounded_url_confirmed=True, location="Bengaluru, India",
                date_researched="2026-12-26", verification_status="published_online_price",
            ),
        ],
        "curtains_and_furnishings": [
            ResearchedPriceRecord(
                category="curtains_and_furnishings", item_subtype="curtain", item_name="BENGTA Curtain",
                specification="Block-out 210x250 cm", price_inr=999.0, unit="set",
                source_name="IKEA India", source_url="https://www.ikea.com/in/en/p/bengta/",
                grounded_url_confirmed=True, location="Bengaluru, India",
                date_researched="2026-12-26", verification_status="published_online_price",
            ),
        ],
    }

    dims = RoomDimensions(length=12, width=10, height=9, unit="ft")

    # Bedroom Rs. 60k (base ultra_budget/economy) -> splits BENGTA curtains while preserving hardware/putty remainder,
    # NEVER substitutes APOTEKARE (1,990) into a bed slot!
    bed_est = estimate_renovation_budget(
        "bedroom", dims, 60000, location_city="Bengaluru",
        researched_prices=candidates, use_remaining_budget=False,
    )
    assert bed_est.line_items_sum_matches_total is True
    assert bed_est.total_estimated_cost_inr <= 60000
    all_names = " | ".join(i.item for i in bed_est.item_breakdown)
    assert "APOTEKARE" not in all_names
    assert "hardware" in all_names.lower()
    assert any("BENGTA" in i.item for i in bed_est.item_breakdown)

    # Upgraded Bedroom Rs. 60k -> picks SLATTUM (11,990), NEVER APOTEKARE (1,990)!
    bed_up = estimate_renovation_budget(
        "bedroom", dims, 60000, location_city="Bengaluru",
        researched_prices=candidates, use_remaining_budget=True,
    )
    assert bed_up.line_items_sum_matches_total is True
    assert bed_up.total_estimated_cost_inr <= 60000
    assert "APOTEKARE" not in " | ".join(i.item for i in bed_up.item_breakdown)

    # Kitchen MUST NEVER receive a bed!
    kit_est = estimate_renovation_budget(
        "kitchen", dims, 60000, location_city="Bengaluru",
        researched_prices=candidates, use_remaining_budget=True,
    )
    assert kit_est.line_items_sum_matches_total is True
    kit_names = " | ".join(i.item for i in kit_est.item_breakdown)
    assert "SLATTUM" not in kit_names
    assert "SONGESAND" not in kit_names
    assert "APOTEKARE" not in kit_names
