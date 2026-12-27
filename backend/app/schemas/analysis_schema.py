"""Pydantic schemas for Groq Vision room analysis."""

from typing import Any, Dict, List, Literal, Optional, Tuple

CanonicalRoomType = Literal[
    "bedroom",
    "kitchen",
    "living room",
    "dining room",
    "bathroom",
    "study room",
    "office",
    "other",
    "unknown",
]

ROOM_CONFIRMATION_CONFIDENCE_THRESHOLD = 0.65


def classify_canonical_room_type(raw_label: Optional[str]) -> Tuple[CanonicalRoomType, bool]:
    """Map free-text room labels to a canonical category without silently defaulting to bedroom/kitchen.

    Returns (canonical_room_type, is_recognized_specific_room).
    """
    rt = (raw_label or "").strip().lower()
    if not rt or rt in ("unknown", "uncertain", "none", "n/a", "room", "interior"):
        return "unknown", False
    if any(k in rt for k in ("kitchen", "kitchenette", "pantry")):
        return "kitchen", True
    if any(k in rt for k in ("bath", "washroom", "restroom", "toilet", "shower", "wc")):
        return "bathroom", True
    if any(k in rt for k in ("dining", "breakfast nook")):
        return "dining room", True
    if any(k in rt for k in ("bed", "dormitory", "dorm", "guest room", "master suite", "nursery")):
        return "bedroom", True
    if any(k in rt for k in ("home office", "office", "workspace", "cowork", "workstation", "cabin")):
        return "office", True
    if any(k in rt for k in ("study", "library", "reading room")):
        return "study room", True
    if any(k in rt for k in ("living", "lounge", "parlor", "parlour", "sitting room", "hall", "family room", "drawing room")):
        return "living room", True
    if rt == "other":
        return "other", False
    return "unknown", False

from pydantic import BaseModel, Field, field_validator, model_validator


class RoomAnalysisRequest(BaseModel):
    """Request to analyze a previously uploaded room image."""

    image_id: str = Field(..., min_length=1, description="ID returned by POST /api/uploads/room-image")
    additional_context: Optional[str] = Field(
        default=None,
        max_length=500,
        description="Optional context about the room photo to assist vision analysis.",
    )
    force_refresh: bool = Field(
        default=False,
        description="When true, bypass cached room_analysis on the uploaded image and call Vision again.",
    )


class NormalizedBounds(BaseModel):
    """Optional normalized bounding region in [0.0, 1.0] image coordinates.

    Accepts either {"x_min", "y_min", "x_max", "y_max"} dicts or 4-element
    [x_min, y_min, x_max, y_max] lists (returned by some Vision models such as Qwen).
    """

    x_min: float = Field(..., ge=0.0, le=1.0)
    y_min: float = Field(..., ge=0.0, le=1.0)
    x_max: float = Field(..., ge=0.0, le=1.0)
    y_max: float = Field(..., ge=0.0, le=1.0)

    @model_validator(mode="before")
    @classmethod
    def _coerce_list_bounds(cls, value: Any) -> Any:
        if isinstance(value, (list, tuple)) and len(value) == 4:
            return {
                "x_min": value[0],
                "y_min": value[1],
                "x_max": value[2],
                "y_max": value[3],
            }
        return value


class DetectedElement(BaseModel):
    """An interior element observed in the room photo."""

    name: str
    description: Optional[str] = None
    color: Optional[str] = None
    material: Optional[str] = None
    condition: Optional[str] = None
    confidence: str = Field(default="uncertain", description="high | medium | low | uncertain")
    # Optional Phase 2.4 individual furniture tracking fields
    element_id: Optional[str] = Field(
        default=None, description="Unique per-object ID, e.g. 'bed_1', 'wardrobe_2'"
    )
    object_type: Optional[str] = Field(
        default=None, description="Normalized category, e.g. 'bed', 'wardrobe', 'nightstand', 'table', 'chair'"
    )
    # Optional Phase 2.1 structural metadata (only populated when clearly visible)
    position: Optional[str] = Field(default=None, description="Relative image location, e.g. 'back wall left'")
    shape: Optional[str] = Field(default=None, description="Visible shape, e.g. 'rectangular', 'arched'")
    approx_size_note: Optional[str] = Field(
        default=None, description="Visual proportion only (never fabricated exact measurements)"
    )
    relationship: Optional[str] = Field(
        default=None, description="Spatial relationship to nearby elements, e.g. 'between bed_1 and bed_2'"
    )
    exterior_evidence: Optional[str] = Field(
        default=None,
        description="For windows only: concrete exterior proof (e.g. 'outdoor sky/trees, mullions, curtains'); never brightness alone.",
    )
    bounds_norm: Optional[NormalizedBounds] = None
    is_permanent: Optional[bool] = Field(
        default=None, description="True for architectural features, False for movable furniture/decor"
    )

    @field_validator("bounds_norm", mode="before")
    @classmethod
    def _drop_invalid_bounds(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, NormalizedBounds):
            return value
        if isinstance(value, dict) and {"x_min", "y_min", "x_max", "y_max"}.issubset(value.keys()):
            return value
        if isinstance(value, (list, tuple)) and len(value) == 4:
            try:
                nums = [float(v) for v in value]
                if all(0.0 <= n <= 1.0 for n in nums):
                    return {"x_min": nums[0], "y_min": nums[1], "x_max": nums[2], "y_max": nums[3]}
            except (TypeError, ValueError):
                return None
        return None


class RoomAnalysisResult(BaseModel):
    """Structured room analysis produced by Groq Vision."""

    room_type_estimate: str = "uncertain"
    room_type_canonical: CanonicalRoomType = "unknown"
    room_type_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    needs_room_confirmation: bool = True
    room_purpose_summary: Optional[str] = None
    overall_summary: str = ""
    furniture: List[DetectedElement] = Field(default_factory=list)
    flooring: List[DetectedElement] = Field(default_factory=list)
    walls: List[DetectedElement] = Field(default_factory=list)
    doors: List[DetectedElement] = Field(default_factory=list)
    windows: List[DetectedElement] = Field(default_factory=list)
    mirrors: List[DetectedElement] = Field(
        default_factory=list,
        description="Wall/standing mirrors tracked separately so they are NEVER misclassified or converted into windows.",
    )
    glass_panels: List[DetectedElement] = Field(
        default_factory=list,
        description="Interior glass partitions/panels tracked separately from exterior windows.",
    )
    lighting: List[DetectedElement] = Field(default_factory=list)
    decorations: List[DetectedElement] = Field(default_factory=list)
    # Optional Phase 2.1 structural preservation fields (backward compatible)
    ceiling: List[DetectedElement] = Field(default_factory=list)
    floor_boundaries: Optional[str] = None
    fixed_architectural_elements: List[DetectedElement] = Field(default_factory=list)
    built_in_structures: List[DetectedElement] = Field(
        default_factory=list,
        description="Built-in bookshelves, wall-mounted cabinetry, alcove units, and fixed storage.",
    )
    fixed_appliances: List[DetectedElement] = Field(
        default_factory=list,
        description="Fixed appliances such as stove/hob, sink, chimney, refrigerator, washing machine.",
    )
    camera_viewpoint: Optional[str] = None
    perspective_notes: Optional[str] = None
    permanent_elements_summary: List[str] = Field(default_factory=list)
    movable_elements_summary: List[str] = Field(default_factory=list)
    color_palette_observed: List[str] = Field(default_factory=list)
    furniture_counts: Dict[str, int] = Field(
        default_factory=dict,
        description="Per-type count of individually detected movable furniture items",
    )
    space_and_layout_notes: str = ""
    improvement_areas: List[str] = Field(default_factory=list)
    uncertainties: List[str] = Field(default_factory=list)


class ArchitecturalCompleteness(BaseModel):
    """Honest completeness check for architectural fields used in structure preservation."""

    walls_detected: bool = False
    doors_detected: bool = False
    windows_detected: bool = False
    ceiling_detected: bool = False
    camera_viewpoint_available: bool = False
    valid_bounds_count: int = 0
    missing_fields: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    is_complete: bool = False


class RoomAnalysisResponse(BaseModel):
    """API response wrapping Groq Vision analysis."""

    image_id: str
    image_url: str
    model: str
    analysis: RoomAnalysisResult
    architecture_check: Optional[ArchitecturalCompleteness] = None
    cache_hit: bool = False


class PreservationZone(BaseModel):
    """Normalized spatial region inside the internal architectural preservation map."""

    zone_id: str
    category: str
    object_type: str
    label: str
    zone_role: Literal["protected", "fixed_object", "movable_upgrade", "allowed_removal"]
    position: Optional[str] = None
    relationship: Optional[str] = None
    approx_size_note: Optional[str] = None
    bounds_norm: Optional[NormalizedBounds] = None
    confidence: str = "uncertain"
    lock_rule: str = ""


class ArchitecturalPreservationMap(BaseModel):
    """Internal spatial map built deterministically from Vision analysis before image generation."""

    room_type_canonical: CanonicalRoomType = "unknown"
    room_type_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    needs_room_confirmation: bool = True
    camera_viewpoint: Optional[str] = None
    perspective_notes: Optional[str] = None
    floor_boundaries: Optional[str] = None
    architectural_boundaries: List[PreservationZone] = Field(default_factory=list)
    mirrors_and_glass: List[PreservationZone] = Field(default_factory=list)
    fixed_objects: List[PreservationZone] = Field(default_factory=list)
    movable_objects: List[PreservationZone] = Field(default_factory=list)
    protected_zones: List[PreservationZone] = Field(default_factory=list)
    allowed_replacement_zones: List[PreservationZone] = Field(default_factory=list)
    misclassification_guards: List[str] = Field(default_factory=list)
    ambiguous_openings: List[str] = Field(default_factory=list)
    absent_features_locked: List[str] = Field(default_factory=list)
    summary_counts: Dict[str, int] = Field(default_factory=dict)


class ProtectedRegionAlignment(BaseModel):
    """Strict post-generation alignment result for one protected architectural region."""

    zone_id: str
    category: str
    label: str
    confidence: str = "uncertain"
    edge_similarity: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    border_edge_similarity: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    luminance_diff: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    status: Literal["aligned", "moderate_shift", "misaligned", "unavailable"] = "unavailable"
    safe_to_composite: bool = False
    reason: str = ""


class AlignmentValidationReport(BaseModel):
    """Internal strict alignment validation report (NEVER shown in customer UI)."""

    overall_status: Literal["aligned", "moderate_shift", "misaligned", "unavailable"] = "unavailable"
    safe_to_composite_any: bool = False
    aspect_ratio_diff_pct: Optional[float] = None
    camera_perspective_ok: bool = True
    regions_checked: int = 0
    aligned_count: int = 0
    misaligned_count: int = 0
    aborted_composite_zones: List[str] = Field(default_factory=list)
    hallucinated_or_shifted_warnings: List[str] = Field(default_factory=list)
    regions: List[ProtectedRegionAlignment] = Field(default_factory=list)
    disclaimer: str = (
        "Strict heuristic edge/boundary alignment check only (NOT proof of exact pixel identity). "
        "Compositing is automatically aborted whenever alignment is unreliable."
    )


def normalize_furniture_type(element: DetectedElement) -> str:
    """Map an individual element deterministically to a canonical object type."""
    raw = (element.object_type or element.name or "").strip().lower()
    if "mirror" in raw:
        return "mirror"
    if "glass panel" in raw or "glass partition" in raw:
        return "glass_panel"
    if any(k in raw for k in ("refrigerator", "fridge")):
        return "refrigerator"
    if any(k in raw for k in ("stove", "hob", "cooktop", "gas range", "oven")):
        return "stove"
    if "washing" in raw or "washer" in raw:
        return "washing_machine"
    if "sink" in raw and "washstand" not in raw:
        return "sink"
    if any(k in raw for k in ("wardrobe", "almirah", "armoire", "closet", "cupboard", "cabinet")):
        if "nightstand" not in raw and "bedside" not in raw and "built-in" not in raw and "built in" not in raw:
            return "wardrobe"
    if any(k in raw for k in ("bedside", "nightstand")):
        return "nightstand"
    if "bed" in raw and "bedding" not in raw and "bedspread" not in raw:
        return "bed"
    if "sofa" in raw or "couch" in raw or "sectional" in raw:
        return "sofa"
    if "armchair" in raw or "chair" in raw or "stool" in raw:
        return "chair"
    if "washstand" in raw or "vanity" in raw:
        return "washstand"
    if "desk" in raw:
        return "desk"
    if "table" in raw:
        return "table"
    if "bookcase" in raw or "bookshelf" in raw or "shelf" in raw or "shelving" in raw or "rack" in raw:
        return "shelf"
    if "tv" in raw or "television" in raw:
        return "tv"
    if "suitcase" in raw or "trunk" in raw:
        return "trunk"
    return raw.split()[0] if raw else "item"


def assign_stable_element_ids(analysis: RoomAnalysisResult) -> RoomAnalysisResult:
    """Ensure EVERY detected architectural, mirror/glass, built-in, appliance, and furniture object has a unique ID.

    Preserves valid existing unique IDs; deterministically assigns '<type>_<n>' when missing or duplicated.
    """
    seen: set[str] = set()

    def _assign_group(items: List[DetectedElement], default_prefix: str, permanent_default: bool) -> None:
        type_counters: Dict[str, int] = {}
        for el in items:
            if el.is_permanent is None:
                el.is_permanent = permanent_default
            prefix = default_prefix
            if default_prefix == "furniture":
                prefix = normalize_furniture_type(el)
                if not el.object_type:
                    el.object_type = prefix
            elif not el.object_type:
                el.object_type = default_prefix

            candidate = (el.element_id or "").strip().lower().replace(" ", "_")
            if not candidate or candidate in seen:
                idx = type_counters.get(prefix, 0) + 1
                while f"{prefix}_{idx}" in seen:
                    idx += 1
                type_counters[prefix] = idx
                candidate = f"{prefix}_{idx}"
            seen.add(candidate)
            el.element_id = candidate

    _assign_group(analysis.walls, "wall", True)
    _assign_group(analysis.doors, "door", True)
    _assign_group(analysis.windows, "window", True)
    _assign_group(analysis.mirrors, "mirror", True)
    _assign_group(analysis.glass_panels, "glass_panel", True)
    _assign_group(analysis.ceiling, "ceiling", True)
    _assign_group(analysis.fixed_architectural_elements, "fixed_feature", True)
    _assign_group(analysis.built_in_structures, "built_in", True)
    _assign_group(analysis.fixed_appliances, "appliance", True)
    _assign_group(analysis.furniture, "furniture", False)
    return analysis


_EXTERIOR_WINDOW_KEYWORDS = (
    "sky",
    "outdoor",
    "outside",
    "tree",
    "foliage",
    "building",
    "street",
    "daylight",
    "mullion",
    "pane",
    "grill",
    "grille",
    "blind",
    "curtain",
    "drape",
    "sill",
    "recessed",
    "exterior",
    "balcony",
    "garden",
    "road",
    "cloud",
    "sunlight",
)
_MIRROR_HINT_KEYWORDS = (
    "mirror",
    "reflect",
    "reflection",
    "indoor",
    "chandelier",
    "lamp",
    "ceiling",
    "flush",
    "decorative frame",
    "gold frame",
    "glare",
    "unclear",
    "uncertain",
    "unknown",
)


def has_clear_exterior_evidence(element: DetectedElement) -> bool:
    """Return True only when a window element carries real exterior/architectural evidence (not brightness alone)."""
    combined = " ".join(
        str(x or "") for x in (element.name, element.description, element.exterior_evidence, element.shape)
    ).lower()
    if any(k in combined for k in ("mirror", "indoor reflection", "reflects room", "reflection of")):
        return False
    if element.exterior_evidence:
        ev = element.exterior_evidence.strip().lower()
        if any(k in ev for k in _EXTERIOR_WINDOW_KEYWORDS) and not any(
            k in ev for k in ("mirror", "reflection only", "unclear", "none")
        ):
            return True
        return False
    return any(k in combined for k in _EXTERIOR_WINDOW_KEYWORDS)


def audit_ambiguous_windows(analysis: RoomAnalysisResult) -> List[str]:
    """Flag windows that lack clear exterior evidence or overlap mirrors — never guess from brightness alone."""
    warnings: List[str] = []
    for win in analysis.windows:
        wid = win.element_id or win.name
        combined = " ".join(
            str(x or "") for x in (win.name, win.description, win.exterior_evidence, win.position)
        ).lower()
        has_mirror_hint = any(k in combined for k in _MIRROR_HINT_KEYWORDS)
        has_ext = has_clear_exterior_evidence(win)
        overlaps_mirror = False
        if win.bounds_norm is not None:
            for mir in analysis.mirrors:
                if mir.bounds_norm is None:
                    continue
                ix0 = max(win.bounds_norm.x_min, mir.bounds_norm.x_min)
                iy0 = max(win.bounds_norm.y_min, mir.bounds_norm.y_min)
                ix1 = min(win.bounds_norm.x_max, mir.bounds_norm.x_max)
                iy1 = min(win.bounds_norm.y_max, mir.bounds_norm.y_max)
                if ix1 > ix0 and iy1 > iy0:
                    overlaps_mirror = True
                    break

        if overlaps_mirror or has_mirror_hint or (win.confidence or "").lower() in ("low", "uncertain") or (
            analysis.mirrors and not has_ext
        ):
            reason = (
                "overlaps mirror"
                if overlaps_mirror
                else "reflection/mirror cue present"
                if has_mirror_hint
                else "low confidence"
                if (win.confidence or "").lower() in ("low", "uncertain")
                else "no exterior proof in room with mirrors"
            )
            warnings.append(
                f"AMBIGUOUS OPENING {wid} ({reason}): treat as protected/uncertain — preserve original frame and surface appearance; DO NOT add curtains or invent an outdoor view."
            )
    return warnings


def compute_furniture_counts(analysis: RoomAnalysisResult) -> Dict[str, int]:
    """Deterministically count individually detected furniture objects by normalized type."""
    counts: Dict[str, int] = {}
    for el in analysis.furniture:
        key = normalize_furniture_type(el)
        counts[key] = counts.get(key, 0) + 1
    return counts


def evaluate_architectural_completeness(analysis: RoomAnalysisResult) -> ArchitecturalCompleteness:
    """Inspect Vision output honestly without fabricating missing architectural fields."""
    walls_ok = len(analysis.walls) > 0
    doors_ok = len(analysis.doors) > 0
    windows_ok = len(analysis.windows) > 0
    ceiling_ok = len(analysis.ceiling) > 0
    viewpoint_ok = bool(analysis.camera_viewpoint and analysis.camera_viewpoint.strip())

    all_els = [
        *analysis.walls,
        *analysis.doors,
        *analysis.windows,
        *analysis.mirrors,
        *analysis.glass_panels,
        *analysis.ceiling,
        *analysis.fixed_architectural_elements,
        *analysis.built_in_structures,
        *analysis.fixed_appliances,
        *analysis.furniture,
    ]
    valid_bounds = sum(1 for el in all_els if el.bounds_norm is not None)

    missing: List[str] = []
    warnings: List[str] = []
    if not walls_ok:
        missing.append("walls")
        warnings.append("Visible walls and wall corners were not reported by Vision analysis.")
    if not doors_ok:
        warnings.append("No doors reported (may be outside the frame or missed by Vision; not fabricated).")
    if not windows_ok:
        warnings.append("No windows reported (may be outside the frame or missed by Vision; not fabricated).")
    if not ceiling_ok:
        missing.append("ceiling")
        warnings.append("Ceiling structure/height was not reported by Vision analysis.")
    if not viewpoint_ok:
        missing.append("camera_viewpoint")
        warnings.append("Camera viewpoint/perspective was not reported by Vision analysis.")

    return ArchitecturalCompleteness(
        walls_detected=walls_ok,
        doors_detected=doors_ok,
        windows_detected=windows_ok,
        ceiling_detected=ceiling_ok,
        camera_viewpoint_available=viewpoint_ok,
        valid_bounds_count=valid_bounds,
        missing_fields=missing,
        warnings=warnings,
        is_complete=(walls_ok and ceiling_ok and viewpoint_ok),
    )
