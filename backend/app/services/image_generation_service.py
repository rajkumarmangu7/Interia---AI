"""Free-tier cloud image-to-image AI generation service (Cloudflare Workers AI).

IMPORTANT:
- Groq is NOT used for image generation.
- Stability AI and deprecated Stable Diffusion v1.5 models have been removed.
- No paid providers or automatic fallbacks are configured.
- Uses verified Cloudflare Workers AI free-tier FLUX.2 [klein] model:
  @cf/black-forest-labs/flux-2-klein-4b (default)
- Free allowance: 10,000 Neurons/day on Workers Free plan (resets 00:00 UTC).
- Hard-stops with HTTP 429 (CLOUDFLARE_FREE_LIMIT_EXCEEDED) on quota exhaustion
  (HTTP 429 or Cloudflare error codes 4006 / 3036) with NO automatic retries.
- If credentials are missing, raises ServiceUnavailableError (HTTP 503) and
  never returns fake or placeholder images.
"""

import base64
import io
import re
from pathlib import Path
from typing import Any, List, Optional, Tuple

import httpx
from PIL import Image

from app.config.settings import get_settings
from app.schemas.analysis_schema import (
    DetectedElement,
    RoomAnalysisResult,
    compute_furniture_counts,
)
from app.schemas.image_generation_schema import (
    ImageGenerationRequest,
    ImageGenerationStatusResponse,
)
from app.services.cost_estimation_service import (
    build_budget_prompt_constraints,
    determine_budget_tier,
)
from app.services.preservation_map_service import (
    build_preservation_map,
    format_preservation_map_prompt,
)
from app.utils.exceptions import ExternalServiceError, ServiceUnavailableError
from app.utils.file_handler import save_generated_image
from app.utils.logger import get_logger
from app.utils.tls import inject_system_truststore as _inject_system_truststore

logger = get_logger(__name__)

VERIFIED_CLOUDFLARE_FREE_MODEL = "@cf/black-forest-labs/flux-2-klein-4b"
SUPPORTED_CLOUDFLARE_MODELS = {VERIFIED_CLOUDFLARE_FREE_MODEL}
FREE_LIMIT_ERROR_CODES = {4006, 3036}
DEPRECATED_ERROR_CODES = {5028}
INVALID_ROUTE_ERROR_CODES = {7003}
MAX_INPUT_IMAGE_DIMENSION = 511
_ACCOUNT_ID_RE = re.compile(r"^[0-9a-fA-F]{32}$")

# Style-specific visual cues so FLUX.2 produces unmistakably distinct redesigns
# of the exact same room when the user switches styles.
STYLE_VISUAL_GUIDES = {
    "modern": (
        "clean geometric silhouettes, smooth matte neutral walls with one bold charcoal or muted-accent wall, "
        "sleek straight-lined furniture, matte black or brushed metal hardware, minimalist pendant or track lighting"
    ),
    "contemporary": (
        "soft curved furniture edges, layered warm taupe/greige/ivory tones, subtle textured fabrics, "
        "sleek modern lighting fixtures, crisp balanced styling with a focal artwork"
    ),
    "minimalist": (
        "uncluttered serene space, crisp warm white or soft alabaster walls, low-profile handleless furniture, "
        "hidden storage, plain monochrome linen/cotton textiles, restrained single focal decor piece"
    ),
    "scandinavian": (
        "bright airy chalk-white and pale grey walls, light natural oak/birch timber furniture with tapered legs, "
        "cozy pale linen and knit throws, soft woven neutral rug, gentle diffused daylight and leafy plant"
    ),
    "industrial": (
        "moody concrete-grey or limewash accent wall, dark charcoal steel frames paired with raw distressed timber, "
        "exposed matte black bulb/track fixtures, dark olive/tan/rust textiles, rugged utilitarian charm"
    ),
    "traditional indian": (
        "warm terracotta/cream/ochre Indian palette, carved dark teak or sheesham wood furniture accents, "
        "handloom block-printed cotton cushions and curtains, brass diya/pendant lamp warmth, dhurrie rug"
    ),
    "modern indian": (
        "contemporary Indian home warmth: earthy sage/terracotta/warm ivory walls, sleek teak-toned wood with "
        "woven cane accents, handloom cotton drapery and cushions, warm brass-finish lighting, potted indoor plant"
    ),
    "japandi": (
        "calm fusion of Japanese and Nordic design: warm greige/stone plaster walls, low-profile natural oak/ash "
        "furniture, slatted wood touches, muted beige/charcoal linen textiles, warm paper/dome lantern glow"
    ),
    "bohemian": (
        "relaxed layered textures, warm earthy ivory and terracotta tones, rattan/cane accents, macrame or woven "
        "wall hangings, patterned cotton cushions, cozy layered rug, abundant potted indoor plants"
    ),
    "rustic": (
        "warm textured limewash or cream plaster walls, natural reclaimed wood grain furniture, rough-woven jute "
        "and linen fabrics, matte iron accents, earthy brown/olive/sand tones, cozy warm lighting"
    ),
    "mid-century modern": (
        "clean tapered wooden legs, walnut-toned low-profile furniture, warm mustard/olive/teal accents against "
        "crisp off-white walls, retro geometric pendant or tripod floor lamp, bold framed graphic art"
    ),
    "art deco": (
        "refined symmetrical lines, deep emerald/navy/charcoal accent against warm ivory walls, subtle brushed "
        "brass trim, velvet or tailored upholstered textures, sculpted frosted-globe pendant lighting"
    ),
    "coastal": (
        "breezy sunlit white and soft sand walls, muted ocean-blue and sage cotton textiles, light bleached wood "
        "and woven cane seating, airy sheer white curtains, natural jute rug, relaxed uncluttered feel"
    ),
}

BUDGET_VISUAL_FINISH_GUIDES = {
    "ultra_budget": (
        "Ultra-Budget / Essentials Only interior finish (Rs. 20,000 level): basic matte distemper or plain emulsion paint "
        "on existing walls, economical flat-pack engineered wood or slim steel-frame furniture (e.g., simple metal bed frame), "
        "plain single-layer cotton/net curtains, basic warm table lamp or LED bulb fixture, retain existing usable flooring "
        "cleaned neatly, minimal clutter-free decor. Keep all walls, doors, windows, ceiling, and room geometry identical"
    ),
    "economy": (
        "Economy / Value-Focused interior finish (Rs. 60,000 level): fresh washable emulsion paint with one clean accent wall "
        "on the existing wall plane, practical laminate furniture and coordinated bedside/storage pieces, ready-made cotton/linen "
        "curtains, simple table or pendant light fixture, clean area rug over existing floor, 1-2 framed prints or simple accents. "
        "Keep all walls, doors, windows, ceiling, and room geometry identical"
    ),
    "mid_range": (
        "Mid-Range / Balanced interior finish (Rs. 1,00,000 level): rich matte emulsion paint on existing walls with a subtle "
        "accent colour, quality upholstered or modular laminate furniture, sheer or layered curtains on existing window rods, "
        "refined warm pendant or task lighting using existing ceiling/wall points, coordinated rug, and curated wall mirror or art. "
        "Keep all walls, doors, windows, ceiling, and room geometry identical — NO false ceiling, NO cove lighting soffit, NO wall extensions"
    ),
    "premium": (
        "Premium / High-Finish interior styling strictly inside the existing room shell: designer smooth emulsion finish "
        "on existing walls, refined hardwood or tailored upholstered furniture and textiles, floor-length tailored drapery "
        "on existing window openings, statement pendant or lamp fixtures on existing electrical points, high-quality rug, "
        "and curated focal artwork. Strictly NO false ceiling, NO added cove soffit, NO altered windows/doors, NO unrequested wall partitions"
    ),
}

# Strict room-identity locks so FLUX.2 NEVER turns a kitchen into a bedroom,
# a bedroom into a living room, or a living room into a kitchen/bedroom.
ROOM_TYPE_LOCK_RULES = {
    "kitchen": {
        "canonical": "kitchen",
        "keep": "strictly a working kitchen with the exact countertop layout, stove/hob position, sink, plumbing wall, chimney/hood, backsplash zone, base cabinets, and wall cabinets",
        "replace": "cabinet shutter laminates/colours, cabinet handles, backsplash tiles, wall paint, countertop surface finish, under-cabinet/ceiling lighting, and neat kitchen counter styling",
        "forbidden": "bed, mattress, pillows, bedding, bedroom, wardrobe, sofa, couch, sectional, TV lounge, living room seating, coffee table",
    },
    "bedroom": {
        "canonical": "bedroom",
        "keep": "strictly a bedroom sleeping space with the exact bed zone, wardrobe wall, door frame, windows, ceiling height, and camera perspective",
        "replace": "wall paint colours, bed frame and headboard styling, bedding/sheets/cushions, wardrobe shutter finish, curtains, bedside lighting/ceiling fixtures, rug, and minimal bedroom wall decor",
        "forbidden": "kitchen cabinets, stove, gas hob, sink, backsplash, countertop, chimney, sofa set, living room sectional, TV lounge hall, dining hall",
    },
    "living room": {
        "canonical": "living room",
        "keep": "strictly a living room lounge area with the exact seating zone, TV/media wall, door frame, windows, ceiling height, and camera perspective",
        "replace": "wall paint colours, sofa upholstery and cushions, coffee table, media console finish, curtains, rug, ceiling/floor/pendant lighting, and minimal wall decor",
        "forbidden": "bed, mattress, pillows, bedding, bedroom, wardrobe, kitchen cabinets, stove, gas hob, sink, backsplash, countertop, chimney",
    },
    "study room": {
        "canonical": "study room",
        "keep": "strictly a home study/work room with the exact desk wall, window position, door frame, ceiling height, and camera perspective",
        "replace": "wall paint colours, study desk and ergonomic chair, wall shelving/bookcase finish, task and ceiling lighting, window blinds/curtains, and tidy desk styling",
        "forbidden": "bed, mattress, bedding, bedroom, sofa set, living room lounge, kitchen cabinets, stove, gas hob, sink, countertop",
    },
    "dining room": {
        "canonical": "dining room",
        "keep": "strictly a dining room with the exact dining table zone, crockery/sideboard wall, door frame, windows, ceiling height, and camera perspective",
        "replace": "wall paint colours, dining table and chairs, sideboard/crockery unit finish, pendant/ceiling lighting, curtains, and minimal table styling",
        "forbidden": "bed, mattress, bedding, bedroom, sofa set, sectional couch, TV lounge, kitchen stove, gas hob, sink, wardrobe",
    },
    "bathroom": {
        "canonical": "bathroom",
        "keep": "strictly a bathroom with the exact vanity/sink, mirror wall, shower/wet zone, toilet position, door, window, and camera perspective",
        "replace": "wall and floor tiles, vanity cabinet finish, mirror frame, warm mirror/ceiling lighting, fittings, and neat bathroom accessories",
        "forbidden": "bed, mattress, bedroom, sofa, couch, living room, kitchen cabinets, stove, gas hob, dining table, wardrobe",
    },
    "office": {
        "canonical": "office",
        "keep": "strictly a home office/workspace with the exact desk zone, storage wall, window position, door frame, ceiling height, and camera perspective",
        "replace": "wall paint colours, work desk and ergonomic chair, modular filing/shelving finishes, task and ceiling lighting, window blinds/curtains, and tidy office accessories",
        "forbidden": "bed, mattress, bedding, bedroom, sofa set, living room sectional, kitchen cabinets, stove, gas hob, sink, dining table",
    },
}


def _resolve_room_lock(room_type: str) -> dict:
    rt = (room_type or "").strip().lower()
    if "kitchen" in rt:
        return ROOM_TYPE_LOCK_RULES["kitchen"]
    if any(k in rt for k in ("bath", "washroom", "restroom", "toilet", "shower", "wc")):
        return ROOM_TYPE_LOCK_RULES["bathroom"]
    if "dining" in rt:
        return ROOM_TYPE_LOCK_RULES["dining room"]
    if any(k in rt for k in ("bed", "dormitory", "dorm")):
        return ROOM_TYPE_LOCK_RULES["bedroom"]
    if any(k in rt for k in ("office", "workspace", "workstation")):
        return ROOM_TYPE_LOCK_RULES["office"]
    if any(k in rt for k in ("study", "library")):
        return ROOM_TYPE_LOCK_RULES["study room"]
    if any(k in rt for k in ("living", "hall", "lounge", "parlor", "parlour", "sitting")):
        return ROOM_TYPE_LOCK_RULES["living room"]
    label = rt if rt and rt not in ("unknown", "uncertain", "other") else "room"
    return {
        "canonical": label,
        "keep": f"strictly the exact same {label} function, fixture placement, walls, doors, windows, ceiling height, and camera perspective",
        "replace": f"wall paint colours, finishes, lighting fixtures, textiles, and {label}-appropriate furnishings",
        "forbidden": "converting this space into a different room type, wrong-room furniture, unrelated appliances",
    }


KITCHEN_BUDGET_VISUAL_FINISH_GUIDES = {
    "ultra_budget": (
        "Ultra-Budget / Basic Kitchen Finish (Rs. 20,000 level): simple repainted or economical plain laminate base cabinet shutters "
        "with basic steel bar handles, retain the existing dark/basic countertop cleaned neatly, plain white ceramic backsplash tiles "
        "(no luxury marble or designer tiling), simple exposed warm LED tube/batten ceiling light, open stainless-steel wall rack for "
        "everyday jars/plates, plain matte painted walls, minimal clutter-free styling. Keep exact kitchen walls, window, door, ceiling, "
        "sink, stove/hob position, plumbing, and camera perspective unchanged"
    ),
    "economy": (
        "Economy / Value Kitchen Finish (Rs. 35,000-50,000 level): fresh washable emulsion paint, upgraded solid-colour matte laminate "
        "cabinet shutters with clean brushed-steel handles, tidy granite countertop polish, clean standard ceramic backsplash tiles, "
        "simple LED ceiling panel plus basic task bulb, neat countertop organizer. Keep exact kitchen walls, window, door, ceiling, "
        "sink, stove/hob position, and camera perspective unchanged"
    ),
    "mid_range": (
        "Mid-Range Kitchen Makeover (Rs. 60,000 level): clearly upgraded TWO-TONE modular kitchen cabinetry (warm oak/wood-grain lower "
        "laminate cabinets paired with matte cream/sage/white upper cabinets), sleek matte-black or brushed-steel pulls, refined dark "
        "granite or light quartz-look countertop, modern glossy subway or subtle geometric ceramic backsplash tiles, warm under-cabinet "
        "LED strip lighting plus modern ceiling fixture, organized glass-jar spice rack and neat wall storage. Keep exact kitchen walls, "
        "window, door, ceiling, sink, stove/hob position, and camera perspective unchanged — NO false ceiling, NO cove soffit"
    ),
    "premium": (
        "Premium Modular Kitchen Transformation (Rs. 1,00,000 level): unmistakable high-end look with HANDLELESS matte acrylic or "
        "fluted-front modular cabinetry (rich deep navy/charcoal/taupe or warm walnut lower cabinets paired with crisp satin-ivory uppers "
        "and framed fluted-glass display upper cabinet doors where uppers exist), gleaming VEINED WHITE QUARTZ countertop, full-height "
        "designer marble-look or herringbone glossy backsplash, brushed-brass or matte-black premium faucet and hardware, layered warm "
        "under-cabinet LED task lighting + refined pendant or flush architectural fixture on the existing ceiling point, neatly styled "
        "wooden cutting boards, ceramic canisters, and herb pot. Keep exact kitchen walls, window, door, ceiling height, sink, stove/hob "
        "position, and camera perspective unchanged — strictly NO false ceiling, NO cove soffit, NO wall extensions"
    ),
}


ROOM_BUDGET_VISUAL_FINISH_GUIDES: dict[str, dict[str, str]] = {
    "living room": {
        "ultra_budget": "Ultra-Budget living room (Rs. 20,000): plain emulsion paint, basic fabric sofa slipcover or simple seating, compact laminate table, plain cotton curtains, warm LED batten/lamp, existing floor cleaned.",
        "economy": "Economy living room (Rs. 60,000): washable emulsion paint with one accent wall, neat fabric sofa with cushions, engineered-wood coffee table, simple media console, ready-made curtains, woven area rug, framed prints.",
        "mid_range": "Mid-Range living room (Rs. 1,00,000): matte emulsion walls, tailored fabric sofa with layered cushions & throw, solid-wood/metal coffee table, sleek laminate TV unit, sheer + blackout curtains, textured rug, warm pendant/floor lamp.",
        "premium": "Premium living room: designer matte walls, refined upholstered sectional seating, marble-look or solid walnut coffee table, fluted/matte media console, floor-length tailored drapery, plush rug, layered warm lighting, curated focal art.",
    },
    "dining room": {
        "ultra_budget": "Ultra-Budget dining room: plain painted walls, simple compact dining table & chairs, basic ceiling light, minimal tabletop runner, existing floor retained.",
        "economy": "Economy dining room: fresh washable walls, 4-seater engineered-wood dining set, simple curtains, warm pendant/ceiling light, minimal wall print.",
        "mid_range": "Mid-Range dining room: matte emulsion walls, sturdy wood/upholstered dining set, compact crockery sideboard, warm linear/dome pendant light, sheer curtains, styled centerpiece.",
        "premium": "Premium dining room: refined matte walls, stone-top or solid hardwood dining suite, sleek sideboard/crockery unit, sculptural brass/glass pendant light, tailored drapery, curated ceramic centerpiece.",
    },
    "study room": {
        "ultra_budget": "Ultra-Budget study room: plain emulsion walls, compact engineered-wood desk, basic mesh chair, simple wall shelf, warm LED desk lamp.",
        "economy": "Economy study room: fresh washable walls, laminate desk with drawer, ergonomic mid-back chair, compact open bookcase, tidy desk lamp and pinboard.",
        "mid_range": "Mid-Range study room: matte walls, spacious modular desk with tidy cable management, high-back ergonomic chair, sleek bookcase/shelving, warm task + ceiling light, minimal art.",
        "premium": "Premium study room: refined matte walls, rich walnut/wood-grain desk & credenza, flagship ergonomic chair, closed + open shelving unit, layered warm task & accent lighting, curated decor.",
    },
    "office": {
        "ultra_budget": "Ultra-Budget office: clean plain walls, simple rectangular work desk, basic mesh task chair, wall shelf organizer, neutral LED task light.",
        "economy": "Economy office: washable neutral walls, modular desk with drawer pedestal, ergonomic mid-back chair, compact filing cabinet, clean window blinds, desk lamp.",
        "mid_range": "Mid-Range office: refined matte walls, wide executive laminate desk, ergonomic high-back chair, closed filing/storage cabinet, layered warm task + overhead lighting, minimalist framed art.",
        "premium": "Premium office: designer matte walls, rich wood/veneer executive desk & credenza, flagship ergonomic chair, sleek modular cabinetry, architectural pendant + warm task lamp, curated accessories.",
    },
    "bathroom": {
        "ultra_budget": "Ultra-Budget bathroom: freshly cleaned/regrouted existing tiles, plain white wall refresh, simple mirror and stainless accessory shelf, basic warm LED bulb.",
        "economy": "Economy bathroom: clean ceramic wall/floor tile refresh, moisture-resistant laminate vanity cabinet, framed mirror, brushed-steel fittings, warm mirror light.",
        "mid_range": "Mid-Range bathroom: modern large-format matte ceramic tiles, floating laminate vanity with ceramic basin, backlit LED mirror, matte-black/chrome modern fittings.",
        "premium": "Premium bathroom: spa-inspired veined marble-look tiles, fluted wood/stone-top floating vanity, backlit framed mirror, brushed-brass/matte-black fixtures, warm layered moisture-rated lighting.",
    },
}


def _resolve_visual_budget_band(budget_inr: Optional[float], effective_tier: Optional[str]) -> str:
    """Map user INR budget strictly into 3 unmistakable visual richness bands: basic_20k < mid_60k < premium_100k.

    Prevents ₹20,000 rooms from inheriting ₹60k/₹1L designer cues (accent walls, pendants, glossy laminates, rugs, gallery art).
    """
    if budget_inr is not None:
        if budget_inr <= 35_000:
            return "basic_20k"
        if budget_inr < 85_000:
            return "mid_60k"
        return "premium_100k"
    if effective_tier == "ultra_budget":
        return "basic_20k"
    if effective_tier == "economy":
        return "mid_60k"
    return "premium_100k"


# Stark, unmistakably separated real-world Indian-home visuals for ALL 7 room types.
# Keyed by visual band so ₹20k < ₹60k < ₹1L is obvious at a single glance on EVERY room type!
STRICT_BUDGET_ROOM_VISUALS: dict[str, dict[str, str]] = {
    "bedroom": {
        "basic_20k": (
            "REAL Rs. 20,000 INDIAN BUDGET BEDROOM REFRESH (very basic, humble, rental-grade — NOT a showroom!): "
            "plain flat off-white or pale cream distemper paint on ALL walls (NO dark accent wall), retain existing bare floor wiped clean (NO plush rug), "
            "basic exposed white LED tube light/batten on ceiling or simple bulb holder (NO pendant light, NO bedside designer lamp), "
            "simple thin steel-frame cot or basic low-cost particle-board bed with plain solid/printed cotton bedsheet and ordinary pillow (NO upholstered luxury headboard), "
            "keep existing or plain basic steel/matte wood almirah/wardrobe, thin plain cotton curtain on simple rod, completely bare uncluttered walls (NO framed art gallery, NO decorative pillows or staging)"
        ),
        "mid_60k": (
            "Rs. 60,000 MID-RANGE INDIAN BEDROOM MAKEOVER (noticeably nicer than Rs. 20k, clean and practical): "
            "fresh washable matte emulsion paint with one soft muted accent wall, neat engineered-wood or laminate bed frame with simple headboard and coordinated cotton bedding + 2 cushions, "
            "clean matte-laminate hinged wardrobe, ready-made plain cotton/linen curtains, simple ceiling LED flush panel + 1 modest table lamp, "
            "compact flatwoven cotton rug over existing floor, 1-2 simple framed prints"
        ),
        "premium_100k": (
            "Rs. 1,00,000+ PREMIUM INDIAN BEDROOM TRANSFORMATION (unmistakably richer than Rs. 60k, refined — NO false ceiling): "
            "rich designer matte emulsion walls with tasteful contrast wall finish, tailored UPHOLSTERED fabric or rich walnut wood bed with layered premium linen bedding, throw blanket, and plump cushions, "
            "sleek full-height matte-laminate or wood-grain modern wardrobe with brushed metal handles, floor-length tailored sheer + blackout double drapery, "
            "layered warm lighting (refined pendant or wall sconces + bedside lamps on existing points), textured plush area rug, curated focal framed art and neat ceramic bedside styling"
        ),
    },
    "kitchen": {
        "basic_20k": (
            "REAL Rs. 20,000 INDIAN BUDGET KITCHEN REFRESH (very basic, economical — NOT a modular showroom!): "
            "plain white/cream ordinary painted walls, simple repainted or plain flat budget laminate base cabinet doors with basic steel bar handles (NO glossy acrylic, NO upper modular cabinet wall redesign), "
            "existing dark/basic granite countertop kept cleaned neatly, simple plain white square ceramic backsplash tiles, basic exposed white LED tubelight/batten on ceiling, "
            "simple open stainless-steel wall dish rack and everyday jars, ordinary cleaned floor — ZERO luxury staging, ZERO under-cabinet LED strips, ZERO designer pendant"
        ),
        "mid_60k": (
            "Rs. 60,000 MID-RANGE INDIAN KITCHEN MAKEOVER (noticeably better than Rs. 20k): "
            "upgraded two-tone matte laminate modular cabinet shutters (warm light wood-grain lower cabinets paired with matte cream/off-white upper cabinets) with clean matte-black or brushed-steel handles, "
            "polished dark granite or clean light stone-look countertop, modern glossy rectangular subway backsplash tiles, clean LED ceiling flush panel + modest under-cabinet task strip light, "
            "neat spice jars and practical countertop organizer, cleaned/refreshed tiled floor"
        ),
        "premium_100k": (
            "Rs. 1,00,000+ PREMIUM INDIAN MODULAR KITCHEN (unmistakably richer than Rs. 60k — NO false ceiling): "
            "sleek HANDLELESS matte acrylic or fluted-front modular cabinetry (rich deep navy/charcoal/walnut lower cabinets with crisp satin-ivory uppers and framed fluted-glass display shutter where uppers exist), "
            "gleaming VEINED WHITE QUARTZ countertop, full-height glossy herringbone or marble-look backsplash, brushed-brass or matte-black modern faucet, "
            "layered warm under-cabinet LED task strips + refined architectural ceiling fixture, curated wooden boards, ceramic canisters, and herb pot"
        ),
    },
    "living room": {
        "basic_20k": (
            "REAL Rs. 20,000 INDIAN BUDGET LIVING ROOM REFRESH (humble, basic, rental-grade — NOT a showroom!): "
            "plain flat off-white/cream distemper paint on ALL walls (NO dark charcoal accent wall), existing bare floor kept clean (NO plush rug), "
            "basic exposed white LED tubelight/batten (NO pendant or track light), existing or simple plain budget fabric sofa/slipcover with 1-2 plain cushions (NO designer sectional), "
            "simple basic wooden/metal center table, thin plain cotton curtains, bare walls (NO gallery wall, NO luxury throw blankets, NO potted showroom trees)"
        ),
        "mid_60k": (
            "Rs. 60,000 MID-RANGE INDIAN LIVING ROOM MAKEOVER (noticeably nicer than Rs. 20k): "
            "fresh washable matte emulsion paint with one muted accent wall, neat coordinated fabric sofas with matching cushions and light cotton throw, "
            "clean engineered-wood coffee table with matte-black metal legs, ready-made linen/cotton curtains, modest flatwoven area rug, "
            "clean flush ceiling LED + 1 simple floor/table lamp, 1-2 tasteful framed prints"
        ),
        "premium_100k": (
            "Rs. 1,00,000+ PREMIUM INDIAN LIVING ROOM TRANSFORMATION (unmistakably richer than Rs. 60k — NO false ceiling): "
            "designer smooth matte walls with refined contrast tone, plush tailored upholstered sofas with layered textured cushions and knit throw, "
            "solid walnut or marble-look coffee table, sleek fluted/matte media console (where present), floor-length tailored sheer + blackout double drapery, "
            "large plush textured area rug, layered warm pendant/floor lighting on existing points, curated focal artwork and refined indoor planter"
        ),
    },
    "dining room": {
        "basic_20k": (
            "REAL Rs. 20,000 INDIAN BUDGET DINING ROOM REFRESH (simple, basic — NOT a cafe/showroom!): "
            "plain off-white/cream distemper paint on ALL walls (NO accent wall), bare cleaned existing floor, simple exposed LED tubelight/batten (NO designer pendant cluster), "
            "plain basic wooden or metal-frame dining table and ordinary simple chairs, bare tabletop or simple cotton runner, thin plain curtain if window exists, bare uncluttered walls"
        ),
        "mid_60k": (
            "Rs. 60,000 MID-RANGE INDIAN DINING ROOM MAKEOVER (noticeably better than Rs. 20k): "
            "fresh washable matte paint with soft warm tone, sturdy engineered-wood/laminate dining table with neat cushioned chairs, simple practical dome pendant light over table, "
            "ready-made neutral curtains if window exists, modest centerpiece tray, 1-2 simple framed prints"
        ),
        "premium_100k": (
            "Rs. 1,00,000+ PREMIUM INDIAN DINING ROOM TRANSFORMATION (unmistakably richer than Rs. 60k — NO false ceiling): "
            "refined designer matte walls, rich solid-wood or veined stone-top dining suite with tailored upholstered chairs, sculptural brass/matte-black linear or dome pendant light, "
            "floor-length tailored double drapery (if windows exist), curated ceramic vase centerpiece, polished flooring refresh and gallery-quality framed art"
        ),
    },
    "study room": {
        "basic_20k": (
            "REAL Rs. 20,000 INDIAN BUDGET STUDY ROOM REFRESH (simple, plain, practical — NOT a Pinterest office!): "
            "plain off-white/cream distemper paint on ALL walls (NO dark accent wall), bare existing floor (NO plush geometric rug), "
            "ordinary white LED tubelight/batten + basic inexpensive plastic/metal table lamp (NO track lighting), simple flat rectangular wooden/metal desk, "
            "ordinary mesh or plastic/wood chair, basic plain open wall shelves with neatly stacked everyday books, bare uncluttered walls"
        ),
        "mid_60k": (
            "Rs. 60,000 MID-RANGE INDIAN STUDY ROOM MAKEOVER (noticeably nicer than Rs. 20k): "
            "fresh washable matte neutral paint with subtle muted accent wall, clean laminate desk with storage drawer, comfortable mid-back ergonomic mesh chair, "
            "tidy uniform painted/laminate bookshelves, practical ceiling LED flush light + clean matte metal desk lamp, simple window blind/curtain, modest flatwoven rug"
        ),
        "premium_100k": (
            "Rs. 1,00,000+ PREMIUM INDIAN STUDY ROOM TRANSFORMATION (unmistakably richer than Rs. 60k — NO false ceiling): "
            "designer matte walls, rich walnut or premium matte modular desk with sleek cable management and drawers, high-back ergonomic executive chair, "
            "refined full-height walnut/matte-lacquer bookcase styling with subtle warm shelf lighting, layered architectural track/pendant + articulated designer task lamp, "
            "tailored blinds, plush textured rug, and curated framed prints"
        ),
    },
    "office": {
        "basic_20k": (
            "REAL Rs. 20,000 INDIAN BUDGET OFFICE REFRESH (simple, utilitarian): "
            "plain white/cream distemper walls, existing bare floor, white LED tubelight/batten, simple rectangular laminate/steel work desk, basic mesh task chair, ordinary plain shelf organizer, bare walls"
        ),
        "mid_60k": (
            "Rs. 60,000 MID-RANGE INDIAN OFFICE MAKEOVER (noticeably better than Rs. 20k): "
            "fresh washable matte walls, neat modular desk with drawer pedestal, mid-back ergonomic chair, tidy laminate storage cabinet, simple clean blinds, flush LED + practical desk lamp, 1 simple print"
        ),
        "premium_100k": (
            "Rs. 1,00,000+ PREMIUM INDIAN OFFICE TRANSFORMATION (unmistakably richer than Rs. 60k — NO false ceiling): "
            "refined matte walls, rich wood-veneer executive desk and credenza, flagship high-back ergonomic chair, sleek closed modular cabinetry, layered warm task + pendant lighting, tailored blinds, textured rug, curated art"
        ),
    },
    "bathroom": {
        "basic_20k": (
            "REAL Rs. 20,000 INDIAN BUDGET BATHROOM REFRESH (humble, basic): "
            "existing square ceramic wall/floor tiles scrubbed and freshly regrouted, plain white ordinary ceiling/upper-wall paint refresh, simple frameless rectangular mirror, basic stainless-steel corner shelf, plain white bulb/batten light, simple standard taps"
        ),
        "mid_60k": (
            "Rs. 60,000 MID-RANGE INDIAN BATHROOM MAKEOVER (noticeably nicer than Rs. 20k): "
            "clean modern matte ceramic tiles, compact moisture-resistant laminate floating vanity with white ceramic basin, neat framed mirror with warm LED mirror light, clean brushed-steel/chrome fittings"
        ),
        "premium_100k": (
            "Rs. 1,00,000+ PREMIUM INDIAN BATHROOM TRANSFORMATION (unmistakably richer than Rs. 60k — NO false ceiling): "
            "spa-inspired large-format veined marble-look tiles, fluted walnut/stone-top floating vanity, backlit framed designer mirror, brushed-brass or matte-black modern faucet and shower fittings, warm layered moisture-rated lighting"
        ),
    },
}


def _resolve_budget_visual_guide(tier: str, room_type: str, budget_inr: Optional[float] = None) -> str:
    band = _resolve_visual_budget_band(budget_inr, tier)
    canon = _resolve_room_lock(room_type)["canonical"]
    room_key = canon if canon in STRICT_BUDGET_ROOM_VISUALS else "bedroom"
    return STRICT_BUDGET_ROOM_VISUALS[room_key][band]


def _resolve_budget_style_cue(design_style: str, budget_band: str, canon: str) -> str:
    """Gate STYLE_VISUAL_GUIDES strictly by budget so ₹20k never inherits luxury designer words."""
    style_key = design_style.strip().lower()
    if budget_band == "basic_20k":
        return (
            f"Subtle budget-friendly {design_style} colour hint ONLY for this {canon} "
            "(plain light neutral paint, simple straight ordinary shapes, NO accent wall, NO designer lighting, NO luxury materials, NO staged showroom look)"
        )
    if budget_band == "mid_60k":
        return (
            f"Practical mid-range {design_style} feel for this {canon} "
            "(clean coordinated neutral tones, modest matte laminate/wood-grain textures, simple practical lighting and cotton/linen fabrics — NO luxury brass, NO fluted designer panels, NO expensive marble)"
        )
    style_guide = STYLE_VISUAL_GUIDES.get(style_key)
    if style_guide:
        return f"Full {design_style} visual direction applied richly to this {canon}: {style_guide}"
    return (
        f"Full {design_style} visual direction applied richly to this {canon}: distinctive "
        f"{design_style} upgraded finishes, refined {canon}-appropriate furniture, layered warm lighting, and polished styling"
    )


def _format_structural_elements(label: str, elements: List[DetectedElement], max_items: int = 4) -> Optional[str]:
    """Summarize visible architectural elements and optional positions/shapes without inventing details."""
    snippets: List[str] = []
    for el in elements[:max_items]:
        if not el or not el.name:
            continue
        details: List[str] = []
        if el.position:
            details.append(f"at {el.position}")
        if el.shape:
            details.append(f"shape: {el.shape}")
        if el.approx_size_note:
            details.append(f"size: {el.approx_size_note}")
        if el.bounds_norm is not None:
            b = el.bounds_norm
            details.append(f"region [{b.x_min:.2f},{b.y_min:.2f}-{b.x_max:.2f},{b.y_max:.2f}]")
        if el.confidence and el.confidence.lower() in ("low", "uncertain"):
            details.append("partially visible/uncertain")
        desc = f"{el.name} ({', '.join(details)})" if details else el.name
        snippets.append(desc)
    if not snippets:
        return None
    return f"{label}: {'; '.join(snippets)}"


def _build_structural_preservation_block(
    room_analysis: Optional[RoomAnalysisResult],
    allowed_removals: Optional[List[str]] = None,
) -> str:
    """Build explicit architectural lock instructions grounded in the internal preservation map."""
    base_lock = (
        "IMMUTABLE ARCHITECTURAL SHELL (treat the uploaded photo as the exact architectural reference): "
        "preserve every visible wall and wall boundary, door count/location/shape/dimensions, window count/location/shape/dimensions, "
        "wall mirrors (NEVER convert mirrors into windows!), interior glass panels, built-in shelving/bookcases, fixed appliances, "
        "ceiling architecture, fixed columns/beams/niches, floor boundaries, room proportions, and exact camera viewpoint/perspective/composition. "
        "Change ONLY movable furniture, surface finishes, wall paint colours, lighting fixtures on existing points, curtains, rugs, and decor. "
        "Do NOT add false ceilings, new cove ceilings, wall extensions, hallucinated windows or doors, altered openings, or unrequested partitions."
    )
    if room_analysis is None:
        return base_lock

    pmap = build_preservation_map(room_analysis, allowed_removals=allowed_removals)
    map_block = format_preservation_map_prompt(pmap)
    if not map_block:
        return base_lock
    return (
        f"{base_lock} {map_block} "
        "Do NOT let any furniture or decor recommendation move, cover, remove, merge, or reshape these protected elements."
    )


def _build_furniture_preservation_block(
    room_analysis: Optional[RoomAnalysisResult],
    allowed_removals: Optional[List[str]] = None,
    budget_band: str = "mid_60k",
) -> Optional[str]:
    """Lock the exact individual count & approximate position of visible movable furniture."""
    if room_analysis is None or not room_analysis.furniture:
        return None

    counts = room_analysis.furniture_counts or compute_furniture_counts(room_analysis)
    allowed_norm = {a.strip().lower() for a in (allowed_removals or []) if a and a.strip()}
    count_parts = [f"{cnt} {ftype}(s)" for ftype, cnt in sorted(counts.items())]

    item_lines: List[str] = []
    for idx, el in enumerate(room_analysis.furniture[:10], start=1):
        label = el.element_id or f"item_{idx}"
        desc_parts: List[str] = []
        if el.position:
            desc_parts.append(f"at {el.position}")
        if el.approx_size_note:
            desc_parts.append(f"scale: {el.approx_size_note}")
        if el.bounds_norm is not None:
            b = el.bounds_norm
            desc_parts.append(f"region [{b.x_min:.2f},{b.y_min:.2f}-{b.x_max:.2f},{b.y_max:.2f}]")
        if el.confidence and el.confidence.lower() in ("low", "uncertain"):
            desc_parts.append("partially visible")
        meta = f" ({', '.join(desc_parts)})" if desc_parts else ""
        item_lines.append(f"{label}: {el.name}{meta}")

    removal_clause = (
        f" ONLY these explicitly approved removals are allowed: {', '.join(sorted(allowed_norm))}."
        if allowed_norm
        else " NO furniture removals, merges, or consolidations are approved."
    )
    if budget_band == "basic_20k":
        refresh_clause = (
            "Keep each item as its simple existing/basic low-cost frame wiped clean with plain cotton sheet/cover — "
            "DO NOT replace with expensive upholstered, modular, or glossy designer furniture, "
        )
    elif budget_band == "mid_60k":
        refresh_clause = (
            "Refresh each item to clean, practical mid-range laminate/fabric Indian-apartment quality (noticeably better than Rs. 20k, NOT luxury), "
        )
    else:
        refresh_clause = (
            "Upgrade each item to unmistakably richer premium wood/upholstered/modular quality matching Rs. 1,00,000+ budget, "
        )
    return (
        f"FURNITURE COUNT & POSITION LOCK: Original photo contains {', '.join(count_parts)}. "
        f"Keep EVERY individual item in its approximate original spot — {'; '.join(item_lines)}. "
        f"{refresh_clause}"
        "and do NOT merge two beds into one, do NOT drop a second wardrobe, do NOT duplicate items, and do NOT relocate furniture."
        f"{removal_clause}"
    )


def _strength_edit_instruction(strength: float, design_style: str, room_type: str, budget_band: str = "mid_60k") -> str:
    """Translate prompt-level restyling preference into a strict, room-locked, budget-honest edit instruction.

    NOTE: Cloudflare FLUX.2 [klein] 4B has no native denoising strength parameter;
    this affects prompt phrasing ONLY.
    """
    lock = _resolve_room_lock(room_type)
    canon = lock["canonical"]
    if budget_band == "basic_20k":
        return (
            f"Perform a VERY SIMPLE, low-cost Rs. 20,000 budget refresh of this EXACT uploaded {canon} photograph "
            f"(subtle {design_style} colour mood only): it MUST remain {lock['keep']}. "
            "Make ONLY minimal affordable updates — fresh plain distemper paint, basic cotton sheets/curtains, simple LED tubelight/batten, "
            "cleaned existing floor. It must look like a real ordinary Indian rental refresh, NOT a designer renovation."
        )
    if strength <= 0.35:
        return (
            f"Perform a subtle refresh of this EXACT uploaded {canon} photograph in {design_style} style: "
            f"it MUST remain {lock['keep']}. Keep existing layout, architecture, and main units in place, "
            f"and gently update {lock['replace']}."
        )
    if strength <= 0.70:
        return (
            f"Redesign and restyle the interior finishes and movable furnishings of this EXACT uploaded {canon} photograph "
            f"into {design_style} style: it MUST remain {lock['keep']}. Do NOT alter room geometry, camera angle, walls, doors, "
            f"windows, or ceiling. Visibly update {lock['replace']}."
        )
    return (
        f"Transform the movable furniture, wall colours, lighting fixtures, textiles, and decor of this EXACT uploaded {canon} "
        f"photograph into a cohesive {design_style} {canon}: it MUST remain {lock['keep']}. NEVER turn this {canon} into a "
        f"different room type and NEVER move walls, doors, windows, ceiling height, or camera perspective. "
        f"Replace ONLY {lock['replace']}."
    )


def build_redesign_prompt(payload: ImageGenerationRequest) -> str:
    """Compose a room-locked, budget-honest redesign prompt for Cloudflare FLUX.2 [klein].

    Enforces strict visual budget progression (₹20k < ₹60k < ₹1L) across every room type
    by gating style cues, furniture upgrade phrasing, closing realism instructions, and negatives.
    """
    lock = _resolve_room_lock(payload.room_type)
    canon = lock["canonical"]

    effective_tier: Optional[str] = None
    if payload.budget_evaluation is not None:
        effective_tier = payload.budget_evaluation.budget_tier
    elif payload.budget_inr is not None:
        area = payload.dimensions.floor_area_sqft if payload.dimensions else 120.0
        effective_tier = determine_budget_tier(payload.budget_inr, area, room_type=payload.room_type)
    budget_band = _resolve_visual_budget_band(payload.budget_inr, effective_tier)

    parts: List[str] = [
        _strength_edit_instruction(payload.strength, payload.design_style, payload.room_type, budget_band=budget_band),
        _build_structural_preservation_block(payload.room_analysis, payload.allowed_removals),
    ]
    furniture_lock = _build_furniture_preservation_block(
        payload.room_analysis,
        payload.allowed_removals,
        budget_band=budget_band,
    )
    if furniture_lock:
        parts.append(furniture_lock)

    parts.append(f"{_resolve_budget_style_cue(payload.design_style, budget_band, canon)}.")

    if payload.dimensions:
        parts.append(f"Room dimensions: {payload.dimensions.format_summary()}.")
    if payload.budget_inr is not None and effective_tier is not None:
        parts.append(
            f"Budget constraint: Rs. {payload.budget_inr:,.0f} INR ({_resolve_budget_visual_guide(effective_tier, payload.room_type, payload.budget_inr)})."
        )
    elif payload.budget_inr is not None or payload.budget_evaluation is not None or payload.dimensions is not None:
        budget_constraints = build_budget_prompt_constraints(
            budget_inr=payload.budget_inr,
            evaluation=payload.budget_evaluation,
            dimensions=payload.dimensions,
        )
        if budget_constraints:
            parts.append(budget_constraints)

    if payload.preferred_colours:
        parts.append(f"New colour palette to apply: {', '.join(payload.preferred_colours)}.")

    if payload.recommendations:
        rec = payload.recommendations
        if rec.wall_colours:
            wall_desc = ", ".join(f"{c.color_name} ({c.role})" for c in rec.wall_colours[:4])
            parts.append(f"Repaint walls to: {wall_desc}.")
        if rec.furniture:
            furn_desc = ", ".join(f.item for f in rec.furniture[:5])
            parts.append(f"Install practical {canon}-sized units/furniture: {furn_desc}.")
        if rec.lighting:
            light_desc = ", ".join(item.item for item in rec.lighting[:3])
            parts.append(f"Update lighting to: {light_desc}.")
        if rec.curtains and canon != "kitchen":
            curtain_desc = ", ".join(c.item for c in rec.curtains[:2])
            parts.append(f"Replace curtains with: {curtain_desc}.")
        if rec.flooring:
            floor_desc = ", ".join(f.item for f in rec.flooring[:2])
            parts.append(f"Floor finish: {floor_desc}.")
        if rec.decorations:
            decor_desc = ", ".join(d.item for d in rec.decorations[:3])
            parts.append(f"Add minimal {canon}-safe decor: {decor_desc}.")

    if payload.custom_prompt:
        parts.append(f"Specific user request: {payload.custom_prompt.strip()}")

    if budget_band == "basic_20k":
        parts.append(
            f"CRITICAL BUDGET HONESTY: Keep this photo unmistakably the EXACT same {canon} (same camera angle, walls, windows, doors) "
            "after a real, humble Rs. 20,000 Indian budget refresh — plain flat walls, simple ordinary lighting, basic affordable furniture, "
            "bare cleaned existing floor, NO designer staging, NO luxury finish."
        )
    elif budget_band == "mid_60k":
        parts.append(
            f"CRITICAL: Keep this photo unmistakably the EXACT same {canon} (same camera angle, walls, windows, doors). "
            "Make it look like a clean, practical Rs. 60,000 mid-range Indian apartment makeover — noticeably better than a Rs. 20,000 refresh, "
            "without looking like a luxury showroom."
        )
    else:
        parts.append(
            f"CRITICAL: Keep this photo unmistakably the EXACT same {canon} (same camera angle, walls, windows, doors). "
            "Make it look like an unmistakable, refined Rs. 1,00,000+ post-renovation photograph — clearly richer in materials, "
            "furniture, modular finishes, and layered lighting than a Rs. 60,000 makeover."
        )

    neg_parts = [
        lock["forbidden"],
        "false ceiling",
        "added cove ceiling",
        "moved doors or windows",
        "mirror turned into window",
        "glass panel turned into window",
        "door turned into refrigerator",
        "hallucinated windows",
        "removed built-in shelves",
        "changed camera angle",
        "wall partitions",
        "new architectural openings",
        "merged beds",
        "merged wardrobes",
        "missing wardrobe",
        "duplicated furniture",
    ]
    if payload.negative_prompt:
        neg_parts.append(payload.negative_prompt.strip())
    if budget_band == "basic_20k":
        neg_parts.append(
            "accent wall, dark charcoal wall, pendant light, track lighting, recessed spotlights, "
            "upholstered luxury headboard, glossy acrylic modular cabinets, fluted panels, quartz countertop, "
            "herringbone backsplash, plush geometric rug, framed gallery wall, curated decor staging, "
            "brass trim, velvet furniture, showroom interior, magazine photoshoot, luxury Italian marble, crystal chandelier"
        )
    elif budget_band == "mid_60k":
        neg_parts.append(
            "luxury Italian marble, crystal chandelier, fluted glass cabinets, brass trim, "
            "bespoke velvet sofa, sculptural designer pendant, luxury showroom staging"
        )
    if neg_parts:
        parts.append(f"Avoid: {', '.join(neg_parts)}.")

    if budget_band == "basic_20k":
        parts.append("Candid ordinary smartphone-style interior photo, flat everyday Indian home lighting, realistic budget materials.")
    elif budget_band == "mid_60k":
        parts.append("Natural balanced everyday interior photograph, crisp realistic mid-range laminate and cotton textures, ordinary Indian home proportions.")
    else:
        parts.append("High-clarity photorealistic interior renovation photograph, rich warm layered lighting, crisp premium textures, ordinary Indian home proportions.")
    return " ".join(parts)


def compute_output_dimensions(
    source_w: int,
    source_h: int,
    max_dim: int = 1024,
    min_dim: int = 256,
) -> Tuple[int, int]:
    """Compute Cloudflare FLUX.2 output dimensions preserving source aspect ratio.

    - Reads source dimensions and matches aspect ratio instead of forcing square 768x768.
    - Rounds both width and height to multiples of 64 within [min_dim, max_dim].
    - Never blindly upscales small images beyond their original size (clamped to min_dim floor).
    - Chooses the valid multiple-of-64 pair minimizing aspect-ratio distortion.
    """
    if source_w <= 0 or source_h <= 0:
        return (768, 768)

    orig_ar = source_w / source_h
    longest = max(source_w, source_h)
    target_long = min(max_dim, max(min_dim, longest))
    scale = target_long / longest
    ideal_w = max(min_dim, min(max_dim, source_w * scale))
    ideal_h = max(min_dim, min(max_dim, source_h * scale))

    def _candidates(val: float) -> List[int]:
        lo = max(min_dim, min(max_dim, (int(val) // 64) * 64))
        hi = max(min_dim, min(max_dim, lo + 64))
        return list(dict.fromkeys([lo, hi]))

    best_pair: Optional[Tuple[int, int]] = None
    best_cost = float("inf")
    for w in _candidates(ideal_w):
        for h in _candidates(ideal_h):
            cand_ar = w / h
            ar_err = abs(cand_ar - orig_ar) / max(orig_ar, 1e-6)
            size_err = (abs(w - ideal_w) + abs(h - ideal_h)) / max(target_long, 1.0)
            cost = ar_err * 10.0 + size_err
            if cost < best_cost:
                best_cost = cost
                best_pair = (w, h)
    return best_pair if best_pair is not None else (_round_dim_to_64(int(ideal_w)), _round_dim_to_64(int(ideal_h)))


def prepare_cloudflare_input_image(source_image_path: Path) -> Tuple[bytes, str, str, int, int]:
    """Resize source image in memory to fit <=512x512 for FLUX.2 input_image_0 without touching the original file.

    Returns (png_bytes, filename, mime_type, out_width, out_height).
    """
    with Image.open(source_image_path) as img:
        rgb = img.convert("RGB")
        orig_w, orig_h = rgb.size
        # Keep input strictly <= 512x512 as required by Cloudflare FLUX.2 [klein]
        scale = min(1.0, MAX_INPUT_IMAGE_DIMENSION / max(orig_w, orig_h))
        new_w = max(64, int(round(orig_w * scale)))
        new_h = max(64, int(round(orig_h * scale)))
        if (new_w, new_h) != (orig_w, orig_h):
            rgb = rgb.resize((new_w, new_h), Image.Resampling.LANCZOS)

        buf = io.BytesIO()
        rgb.save(buf, format="PNG")
        return buf.getvalue(), "input_image_0.png", "image/png", new_w, new_h


def get_image_dimensions(image_path: Path) -> Tuple[int, int]:
    """Read (width, height) of an image file without modifying it."""
    with Image.open(image_path) as img:
        return img.size


def _round_dim_to_64(value: int, low: int = 256, high: int = 1024) -> int:
    clamped = max(low, min(high, value))
    return max(low, min(high, (clamped // 64) * 64))


def _parse_cloudflare_errors(response: httpx.Response) -> Tuple[List[int], str]:
    """Safely extract numeric error codes and summary message from a Cloudflare JSON error body."""
    codes: List[int] = []
    messages: List[str] = []
    try:
        data: Any = response.json()
    except ValueError:
        return codes, response.text[:300].strip()

    if isinstance(data, dict):
        errors = data.get("errors")
        if isinstance(errors, list):
            for err in errors:
                if isinstance(err, dict):
                    code = err.get("code")
                    if isinstance(code, int):
                        codes.append(code)
                    msg = err.get("message")
                    if msg:
                        messages.append(str(msg))
        if not messages and data.get("message"):
            messages.append(str(data["message"]))
    return codes, "; ".join(messages)[:400]


def _detect_image_extension(image_bytes: bytes) -> str:
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return ".webp"
    return ".png"


class ImageGenerationService:
    """Cloudflare Workers AI free-tier image-to-image redesign service."""

    def get_status(self) -> ImageGenerationStatusResponse:
        """Report whether Cloudflare Workers AI free-tier credentials are configured."""
        settings = get_settings()
        provider = settings.image_gen_provider

        if provider != "cloudflare":
            return ImageGenerationStatusResponse(
                provider=provider,
                configured=False,
                required_env_vars=[
                    "IMAGE_GEN_PROVIDER=cloudflare",
                    "CLOUDFLARE_ACCOUNT_ID",
                    "CLOUDFLARE_API_TOKEN",
                ],
                message=(
                    f"Provider '{provider}' is disabled (no Stability AI or paid fallback allowed). "
                    "Set IMAGE_GEN_PROVIDER=cloudflare, CLOUDFLARE_ACCOUNT_ID, and CLOUDFLARE_API_TOKEN "
                    "in backend/.env to use the verified free-tier Cloudflare Workers AI model "
                    f"({VERIFIED_CLOUDFLARE_FREE_MODEL})."
                ),
            )

        model = settings.cloudflare_img2img_model or VERIFIED_CLOUDFLARE_FREE_MODEL
        if model not in SUPPORTED_CLOUDFLARE_MODELS:
            return ImageGenerationStatusResponse(
                provider="cloudflare",
                configured=False,
                required_env_vars=[f"CLOUDFLARE_IMG2IMG_MODEL={VERIFIED_CLOUDFLARE_FREE_MODEL}"],
                message=(
                    f"Model '{model}' is not approved or is deprecated (no SD v1.5 fallback allowed). "
                    f"Set CLOUDFLARE_IMG2IMG_MODEL={VERIFIED_CLOUDFLARE_FREE_MODEL}."
                ),
            )

        required: List[str] = []
        if not settings.cloudflare_account_id:
            required.append("CLOUDFLARE_ACCOUNT_ID")
        if not settings.cloudflare_api_token:
            required.append("CLOUDFLARE_API_TOKEN")

        if required:
            return ImageGenerationStatusResponse(
                provider="cloudflare",
                configured=False,
                required_env_vars=required,
                message=(
                    f"Cloudflare Workers AI ({model}) requires environment variable(s): "
                    f"{', '.join(required)}. Free allowance: 10,000 Neurons/day (resets 00:00 UTC)."
                ),
            )

        if not _ACCOUNT_ID_RE.fullmatch(settings.cloudflare_account_id):
            return ImageGenerationStatusResponse(
                provider="cloudflare",
                configured=False,
                required_env_vars=["CLOUDFLARE_ACCOUNT_ID"],
                message=(
                    "CLOUDFLARE_ACCOUNT_ID must be a 32-character hexadecimal Cloudflare Account ID."
                ),
            )

        return ImageGenerationStatusResponse(
            provider="cloudflare",
            configured=True,
            required_env_vars=["CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"],
            message=(
                f"Cloudflare Workers AI ({model}) is configured. "
                "Free tier limit: 10,000 Neurons/day; requests stop on quota exhaustion with no paid fallback."
            ),
        )

    async def generate_redesign(
        self,
        source_image_path: Path,
        mime_type: str,
        payload: ImageGenerationRequest,
    ) -> Tuple[str, str, str, str]:
        """Generate a redesigned room image via Cloudflare Workers AI and save under uploads/generated/.

        Returns (provider_name, prompt_used, stored_filename, relative_path).
        """
        _ = mime_type  # Input is normalized in-memory to PNG <=512x512 for FLUX.2
        status = self.get_status()
        if not status.configured:
            raise ServiceUnavailableError(
                f"Image-to-image generation is not configured. {status.message}",
                error_code="IMAGE_GEN_NOT_CONFIGURED",
            )

        prompt = build_redesign_prompt(payload)
        logger.info(
            "Generating redesigned image using provider=cloudflare model=%s source=%s",
            get_settings().cloudflare_img2img_model,
            source_image_path.name,
        )
        image_bytes, ext = await self._call_cloudflare(source_image_path, prompt)
        stored_filename, relative_path, _ = save_generated_image(image_bytes, extension=ext)
        return "cloudflare", prompt, stored_filename, relative_path

    async def _call_cloudflare(
        self,
        source_image_path: Path,
        prompt: str,
    ) -> Tuple[bytes, str]:
        settings = get_settings()
        model = settings.cloudflare_img2img_model
        if model not in SUPPORTED_CLOUDFLARE_MODELS:
            raise ServiceUnavailableError(
                f"Model '{model}' is disabled. Only {VERIFIED_CLOUDFLARE_FREE_MODEL} is permitted.",
                error_code="CLOUDFLARE_MODEL_NOT_ALLOWED",
            )

        input_bytes, input_name, input_mime, _, _ = prepare_cloudflare_input_image(source_image_path)
        src_w, src_h = get_image_dimensions(source_image_path)
        width, height = compute_output_dimensions(src_w, src_h, max_dim=1024, min_dim=256)
        logger.info(
            "Cloudflare FLUX.2 dimensions matched to source aspect ratio: source=%dx%d output=%dx%d",
            src_w,
            src_h,
            width,
            height,
        )

        url = f"{settings.cloudflare_api_base_url}/accounts/{settings.cloudflare_account_id}/ai/run/{model}"
        headers = {"Authorization": f"Bearer {settings.cloudflare_api_token}"}
        form_data = {
            "prompt": prompt,
            "width": str(width),
            "height": str(height),
        }
        files = {
            "input_image_0": (input_name, input_bytes, input_mime),
        }

        _inject_system_truststore()
        try:
            async with httpx.AsyncClient(timeout=float(settings.image_gen_timeout_seconds)) as client:
                response = await client.post(url, headers=headers, data=form_data, files=files)
        except httpx.TimeoutException as exc:
            logger.error("Cloudflare Workers AI timed out (model=%s): %s", model, type(exc).__name__)
            raise ExternalServiceError(
                "Cloudflare Workers AI request timed out. No automatic retry was performed.",
                error_code="CLOUDFLARE_TIMEOUT",
            ) from exc
        except httpx.HTTPError as exc:
            logger.error("Cloudflare Workers AI connection error (model=%s): %s", model, type(exc).__name__)
            raise ExternalServiceError(
                "Unable to reach Cloudflare Workers AI service.",
                error_code="CLOUDFLARE_CONNECTION_ERROR",
            ) from exc

        if response.status_code >= 400:
            err_codes, err_msg = _parse_cloudflare_errors(response)
            safe_msg = err_msg.replace(settings.cloudflare_account_id, "<REDACTED_ACCOUNT_ID>").replace(
                settings.cloudflare_api_token, "<REDACTED_TOKEN>"
            )
            logger.error(
                "Cloudflare Workers AI error (status=%d codes=%s model=%s): %s",
                response.status_code,
                err_codes,
                model,
                safe_msg,
            )
            # Free-tier exhaustion safeguard: hard-stop immediately, NO retries, NO paid fallback.
            is_daily_exhausted = (
                any(c in FREE_LIMIT_ERROR_CODES for c in err_codes)
                or ("neuron" in err_msg.lower() and "limit" in err_msg.lower())
            )
            if is_daily_exhausted:
                raise ExternalServiceError(
                    (
                        "Cloudflare Workers AI free daily allowance (10,000 Neurons/day) has been reached. "
                        "Generation stopped without switching to a paid provider. Try again after 00:00 UTC."
                    ),
                    status_code=429,
                    error_code="CLOUDFLARE_FREE_LIMIT_EXCEEDED",
                )
            if response.status_code == 429:
                raise ExternalServiceError(
                    (
                        "Cloudflare Workers AI temporary rate limit hit (too many requests in a short window; "
                        "your daily 10k Neuron counter may still have remaining balance). Wait 30–60 seconds and retry."
                    ),
                    status_code=429,
                    error_code="CLOUDFLARE_RATE_LIMITED",
                )
            if response.status_code == 410 or any(c in DEPRECATED_ERROR_CODES for c in err_codes):
                raise ExternalServiceError(
                    f"Cloudflare Workers AI model '{model}' has been deprecated or retired.",
                    error_code="CLOUDFLARE_MODEL_DEPRECATED",
                )
            if response.status_code == 404 or any(c in INVALID_ROUTE_ERROR_CODES for c in err_codes):
                raise ExternalServiceError(
                    "Cloudflare Workers AI endpoint or model was not found (HTTP 404). "
                    "Verify CLOUDFLARE_ACCOUNT_ID (32-char hex) and model availability.",
                    error_code="CLOUDFLARE_ROUTE_NOT_FOUND",
                )
            if response.status_code in (401, 403):
                raise ExternalServiceError(
                    "Cloudflare Workers AI authentication failed. Verify CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN (Workers AI permission).",
                    error_code="CLOUDFLARE_AUTH_FAILED",
                )
            raise ExternalServiceError(
                f"Cloudflare Workers AI image generation failed (HTTP {response.status_code}).",
                error_code="CLOUDFLARE_API_ERROR",
            )

        content_type = (response.headers.get("content-type") or "").lower()
        if "application/json" in content_type:
            try:
                body = response.json()
            except ValueError as exc:
                raise ExternalServiceError(
                    "Cloudflare Workers AI returned invalid JSON.",
                    error_code="CLOUDFLARE_INVALID_RESPONSE",
                ) from exc

            if not isinstance(body, dict) or body.get("success") is False:
                err_codes, err_msg = _parse_cloudflare_errors(response)
                logger.error("Cloudflare Workers AI unsuccessful body (codes=%s): %s", err_codes, err_msg)
                if any(c in FREE_LIMIT_ERROR_CODES for c in err_codes):
                    raise ExternalServiceError(
                        "Cloudflare Workers AI free daily allowance reached. No paid fallback used.",
                        status_code=429,
                        error_code="CLOUDFLARE_FREE_LIMIT_EXCEEDED",
                    )
                raise ExternalServiceError(
                    "Cloudflare Workers AI reported an unsuccessful response.",
                    error_code="CLOUDFLARE_API_ERROR",
                )

            result = body.get("result") if isinstance(body.get("result"), dict) else {}
            image_b64 = result.get("image")
            if not isinstance(image_b64, str) or not image_b64:
                raise ExternalServiceError(
                    "Cloudflare Workers AI response did not include a base64 image.",
                    error_code="CLOUDFLARE_INVALID_OUTPUT",
                )
            if image_b64.startswith("data:") and "," in image_b64:
                image_b64 = image_b64.split(",", 1)[1]
            try:
                image_bytes = base64.b64decode(image_b64)
            except (ValueError, TypeError) as exc:
                raise ExternalServiceError(
                    "Failed to decode base64 image returned by Cloudflare Workers AI.",
                    error_code="CLOUDFLARE_INVALID_OUTPUT",
                ) from exc
            if not image_bytes:
                raise ExternalServiceError(
                    "Cloudflare Workers AI returned empty image data.",
                    error_code="CLOUDFLARE_INVALID_OUTPUT",
                )
            return image_bytes, _detect_image_extension(image_bytes)

        # Fallback only if Cloudflare ever streams raw image bytes for FLUX.2
        if "image/" in content_type and response.content:
            return response.content, _detect_image_extension(response.content)

        raise ExternalServiceError(
            "Cloudflare Workers AI returned an unexpected response format.",
            error_code="CLOUDFLARE_INVALID_OUTPUT",
        )


image_generation_service = ImageGenerationService()
