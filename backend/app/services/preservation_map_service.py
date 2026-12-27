"""Internal architectural preservation map & lightweight mask/composite utilities.

Built purely from Groq Vision's validated `RoomAnalysisResult` using only Pillow + NumPy
(Render Free 512 MB safe, zero paid APIs, zero GPU dependencies).

Key responsibilities:
1. Classify every detected object into an explicit spatial role:
   - `architectural_boundaries`: walls, doors, windows, ceiling
   - `mirrors_and_glass`: mirrors & interior glass panels (NEVER converted into windows)
   - `fixed_objects`: built-in structures, permanent features, fixed appliances
   - `movable_objects`: individual furniture items (`upgrade_in_place` vs `allowed_removal`)
2. Emit explicit anti-misclassification guards and absent-feature locks so the
   image-generation prompt refuses to invent windows/doors, turn mirrors into windows,
   turn dark doorways into refrigerators, drop built-in shelves, or merge beds/wardrobes.
3. Render a clean monochrome preservation mask (`0` = protected, `255` = editable) for
   diagnostics or future inpainting-capable providers.
4. Provide an optional feather-blended selective composite helper (Pillow + NumPy only)
   for protected inner regions when source and generated alignment are high.
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from app.schemas.analysis_schema import (
    AlignmentValidationReport,
    ArchitecturalPreservationMap,
    DetectedElement,
    PreservationZone,
    ProtectedRegionAlignment,
    RoomAnalysisResult,
    assign_stable_element_ids,
    audit_ambiguous_windows,
    compute_furniture_counts,
    normalize_furniture_type,
)


def _to_zone(
    el: DetectedElement,
    category: str,
    zone_role: str,
    lock_rule: str,
) -> PreservationZone:
    return PreservationZone(
        zone_id=el.element_id or f"{category}_item",
        category=category,
        object_type=el.object_type or normalize_furniture_type(el),
        label=el.name,
        zone_role=zone_role,  # type: ignore[arg-type]
        position=el.position,
        relationship=el.relationship,
        approx_size_note=el.approx_size_note,
        bounds_norm=el.bounds_norm,
        confidence=el.confidence or "uncertain",
        lock_rule=lock_rule,
    )


def build_preservation_map(
    analysis: Optional[RoomAnalysisResult],
    allowed_removals: Optional[List[str]] = None,
) -> Optional[ArchitecturalPreservationMap]:
    """Deterministically build an internal ArchitecturalPreservationMap from Vision analysis."""
    if analysis is None:
        return None

    # Work on a shallow-copied model so we never unexpectedly mutate caller state
    data = analysis.model_copy(deep=True)
    assign_stable_element_ids(data)
    allowed_norm = {a.strip().lower() for a in (allowed_removals or []) if a and a.strip()}

    arch_boundaries: List[PreservationZone] = []
    mirrors_glass: List[PreservationZone] = []
    fixed_objs: List[PreservationZone] = []
    movable_objs: List[PreservationZone] = []
    protected_zones: List[PreservationZone] = []
    replacement_zones: List[PreservationZone] = []
    guards: List[str] = []
    absent_locks: List[str] = []

    for el in data.walls:
        z = _to_zone(el, "walls", "protected", "Keep wall plane, corners, and boundary exact; repaint surface only.")
        arch_boundaries.append(z)
        protected_zones.append(z)

    for el in data.doors:
        z = _to_zone(
            el,
            "doors",
            "protected",
            "Keep doorway/opening position, frame, and size exact; DO NOT convert into a refrigerator or cabinet.",
        )
        arch_boundaries.append(z)
        protected_zones.append(z)
        guards.append(f"KEEP {z.zone_id} as a door/opening — DO NOT turn it into a refrigerator, wardrobe, or wall.")

    for el in data.windows:
        z = _to_zone(
            el,
            "windows",
            "protected",
            "Keep exterior window count, mullion shape, sill, and exact position unchanged.",
        )
        arch_boundaries.append(z)
        protected_zones.append(z)

    for el in data.mirrors:
        z = _to_zone(
            el,
            "mirrors",
            "protected",
            "Keep as an indoor reflective WALL MIRROR in its frame; DO NOT convert into a window or add curtains.",
        )
        mirrors_glass.append(z)
        protected_zones.append(z)
        guards.append(
            f"KEEP {z.zone_id} as a framed WALL MIRROR (reflective glass on solid wall) — NEVER convert it into a window, outdoor view, or curtained opening."
        )

    for el in data.glass_panels:
        z = _to_zone(
            el,
            "glass_panels",
            "protected",
            "Keep as an interior glass panel/partition; DO NOT turn into an exterior window.",
        )
        mirrors_glass.append(z)
        protected_zones.append(z)
        guards.append(f"KEEP {z.zone_id} as an interior glass panel — DO NOT replace it with an exterior window.")

    for el in data.ceiling:
        z = _to_zone(el, "ceiling", "protected", "Keep ceiling height and structure exact; NO false ceiling or cove soffit.")
        arch_boundaries.append(z)
        protected_zones.append(z)

    for el in data.fixed_architectural_elements:
        z = _to_zone(el, "fixed_architectural_elements", "fixed_object", "Keep fixed architectural feature unchanged.")
        fixed_objs.append(z)
        protected_zones.append(z)

    for el in data.built_in_structures:
        z = _to_zone(
            el,
            "built_in_structures",
            "fixed_object",
            "Keep built-in shelf/bookcase/unit in exact position and extent; refresh finish/contents only.",
        )
        fixed_objs.append(z)
        protected_zones.append(z)
        guards.append(f"KEEP {z.zone_id} ({z.label}) intact — DO NOT remove, flatten, or shorten built-in shelving/storage.")

    for el in data.fixed_appliances:
        z = _to_zone(
            el,
            "fixed_appliances",
            "fixed_object",
            "Keep appliance type, scale, and wall location exact.",
        )
        fixed_objs.append(z)
        protected_zones.append(z)

    # Absent-feature locks stop hallucinating windows or doors that aren't in the photo!
    if not data.windows:
        absent_locks.append("NO windows exist in the source photo — DO NOT hallucinate or add any window.")
    if not data.doors:
        absent_locks.append("NO doors exist in the source photo — DO NOT hallucinate or add any door.")

    # Separate furniture handling (keep counts & positions exact unless explicitly allowed to remove)
    counts = compute_furniture_counts(data)
    for ftype, cnt in sorted(counts.items()):
        if cnt >= 2 and ftype not in allowed_norm:
            ids = [
                el.element_id or ftype
                for el in data.furniture
                if normalize_furniture_type(el) == ftype
            ]
            guards.append(
                f"KEEP ALL {cnt} {ftype}(s) SEPARATE ({', '.join(ids)}) — DO NOT merge them into one larger {ftype} or drop any."
            )

    for el in data.furniture:
        ftype = normalize_furniture_type(el)
        is_allowed_removal = (
            ftype in allowed_norm
            or (el.element_id or "").strip().lower() in allowed_norm
        )
        role = "allowed_removal" if is_allowed_removal else "movable_upgrade"
        rule = (
            "Explicitly approved for removal by selected budget plan."
            if is_allowed_removal
            else f"Upgrade finish/material in-place inside original footprint; preserve separate count and spot."
        )
        z = _to_zone(el, "furniture", role, rule)
        movable_objs.append(z)
        replacement_zones.append(z)

    # Heuristic cross-check: warn if a window box is small and shares identical horizontal strip with a mirror
    for mz in mirrors_glass:
        if mz.bounds_norm is None:
            continue
        for wz in arch_boundaries:
            if wz.category != "windows" or wz.bounds_norm is None:
                continue
            ix0 = max(mz.bounds_norm.x_min, wz.bounds_norm.x_min)
            iy0 = max(mz.bounds_norm.y_min, wz.bounds_norm.y_min)
            ix1 = min(mz.bounds_norm.x_max, wz.bounds_norm.x_max)
            iy1 = min(mz.bounds_norm.y_max, wz.bounds_norm.y_max)
            if ix1 > ix0 and iy1 > iy0:
                guards.append(
                    f"AMBIGUOUS OVERLAP between {mz.zone_id} and {wz.zone_id}: preserve original surface appearance rather than inventing a window."
                )

    # Explicit bright-mirror vs window ambiguity audit (never treat bright rectangles as windows)
    ambiguous_openings = audit_ambiguous_windows(data)
    guards.extend(ambiguous_openings)

    summary_counts: Dict[str, int] = {
        "walls": len(data.walls),
        "doors": len(data.doors),
        "windows": len(data.windows),
        "mirrors": len(data.mirrors),
        "glass_panels": len(data.glass_panels),
        "ceiling": len(data.ceiling),
        "built_in_structures": len(data.built_in_structures),
        "fixed_appliances": len(data.fixed_appliances),
        "movable_furniture": len(data.furniture),
        "protected_with_bounds": sum(1 for z in protected_zones if z.bounds_norm is not None),
    }

    return ArchitecturalPreservationMap(
        room_type_canonical=data.room_type_canonical,
        room_type_confidence=data.room_type_confidence,
        needs_room_confirmation=data.needs_room_confirmation,
        camera_viewpoint=data.camera_viewpoint,
        perspective_notes=data.perspective_notes,
        floor_boundaries=data.floor_boundaries,
        architectural_boundaries=arch_boundaries,
        mirrors_and_glass=mirrors_glass,
        fixed_objects=fixed_objs,
        movable_objects=movable_objs,
        protected_zones=protected_zones,
        allowed_replacement_zones=replacement_zones,
        misclassification_guards=guards,
        ambiguous_openings=ambiguous_openings,
        absent_features_locked=absent_locks,
        summary_counts=summary_counts,
    )


def _fmt_zone(z: PreservationZone) -> str:
    bits: List[str] = []
    if z.position:
        bits.append(f"at {z.position}")
    if z.relationship:
        bits.append(z.relationship)
    if z.approx_size_note:
        bits.append(f"size: {z.approx_size_note}")
    if z.bounds_norm is not None:
        b = z.bounds_norm
        bits.append(f"[{b.x_min:.2f},{b.y_min:.2f}-{b.x_max:.2f},{b.y_max:.2f}]")
    if z.confidence.lower() in ("low", "uncertain"):
        bits.append("uncertain-keep-original")
    meta = f" ({', '.join(bits)})" if bits else ""
    return f"{z.zone_id}: {z.label}{meta}"


def format_preservation_map_prompt(pmap: Optional[ArchitecturalPreservationMap]) -> str:
    """Serialize an ArchitecturalPreservationMap into a high-precision, compact prompt block."""
    if pmap is None:
        return ""

    sections: List[str] = []
    if pmap.architectural_boundaries:
        arch_text = "; ".join(_fmt_zone(z) for z in pmap.architectural_boundaries[:10])
        sections.append(f"PROTECTED ARCHITECTURE: {arch_text}")
    if pmap.mirrors_and_glass:
        mg_text = "; ".join(_fmt_zone(z) for z in pmap.mirrors_and_glass[:6])
        sections.append(f"PROTECTED MIRRORS & GLASS (NOT windows!): {mg_text}")
    if pmap.fixed_objects:
        fx_text = "; ".join(_fmt_zone(z) for z in pmap.fixed_objects[:8])
        sections.append(f"PROTECTED BUILT-INS & FIXED APPLIANCES: {fx_text}")
    if pmap.absent_features_locked:
        sections.append(f"ABSENT-FEATURE LOCK: {' '.join(pmap.absent_features_locked)}")
    if pmap.misclassification_guards:
        sections.append(f"ANTI-MISCLASSIFICATION RULES: {' '.join(pmap.misclassification_guards[:8])}")
    if pmap.floor_boundaries:
        sections.append(f"FLOOR BOUNDARIES: {pmap.floor_boundaries.strip()}")
    if pmap.camera_viewpoint:
        sections.append(f"CAMERA VIEWPOINT: {pmap.camera_viewpoint.strip()}")
    if pmap.perspective_notes:
        sections.append(f"PERSPECTIVE: {pmap.perspective_notes.strip()}")
    if not sections:
        return ""
    return "SPATIAL PRESERVATION MAP — " + ". ".join(sections) + "."


def render_preservation_mask(
    pmap: Optional[ArchitecturalPreservationMap],
    width: int,
    height: int,
    include_categories: Optional[Tuple[str, ...]] = ("doors", "windows", "mirrors", "glass_panels", "built_in_structures"),
) -> Image.Image:
    """Render a monochrome mask (0 = protected region, 255 = editable region).

    NOTE: Cloudflare FLUX.2 [klein] 4B does NOT accept a mask parameter natively.
    This mask is used for internal preservation diagnostics, selective compositing,
    and readiness for any future inpainting-capable provider.
    """
    mask = Image.new("L", (max(1, width), max(1, height)), 255)
    if pmap is None:
        return mask

    draw = ImageDraw.Draw(mask)
    cat_set = set(include_categories) if include_categories else None
    for z in pmap.protected_zones:
        if z.bounds_norm is None:
            continue
        if cat_set is not None and z.category not in cat_set:
            continue
        b = z.bounds_norm
        x0 = max(0, min(width - 1, int(round(b.x_min * width))))
        y0 = max(0, min(height - 1, int(round(b.y_min * height))))
        x1 = max(x0 + 1, min(width, int(round(b.x_max * width))))
        y1 = max(y0 + 1, min(height, int(round(b.y_max * height))))
        draw.rectangle([x0, y0, x1, y1], fill=0)
    return mask


def _sobel_mag(gray: np.ndarray) -> np.ndarray:
    """Pure NumPy Sobel gradient magnitude (Render Free safe, zero OpenCV)."""
    p = np.pad(gray, ((1, 1), (1, 1)), mode="edge")
    gx = -p[:-2, :-2] + p[:-2, 2:] - 2.0 * p[1:-1, :-2] + 2.0 * p[1:-1, 2:] - p[2:, :-2] + p[2:, 2:]
    gy = -p[:-2, :-2] - 2.0 * p[:-2, 1:-1] - p[:-2, 2:] + p[2:, :-2] + 2.0 * p[2:, 1:-1] + p[2:, 2:]
    return np.sqrt(gx * gx + gy * gy)


def _cosine_01(a: np.ndarray, b: np.ndarray) -> Optional[float]:
    af = a.ravel()
    bf = b.ravel()
    na = float(np.linalg.norm(af))
    nb = float(np.linalg.norm(bf))
    if na < 1e-3 or nb < 1e-3:
        return None
    return round(max(0.0, min(1.0, float(np.dot(af, bf) / (na * nb)))), 3)


def validate_protected_region_alignment(
    source_image_path: Path,
    generated_image_bytes: bytes,
    pmap: Optional[ArchitecturalPreservationMap],
    min_edge_sim: float = 0.62,
    min_border_sim: float = 0.58,
    max_luma_diff: float = 0.25,
) -> AlignmentValidationReport:
    """Strictly validate post-generation alignment for every bounded protected architectural zone.

    Compares interior Sobel edge similarity, perimeter boundary continuity, luminance shift,
    and camera aspect ratio between source and generated images. Any zone failing thresholds
    is marked `safe_to_composite=False` so compositing ABORTS cleanly rather than smearing edges.
    """
    import io

    if pmap is None:
        return AlignmentValidationReport(overall_status="unavailable")

    with Image.open(io.BytesIO(generated_image_bytes)) as gen_im:
        gw, gh = gen_im.size
        gen_gray = np.asarray(gen_im.convert("L"), dtype=np.float32) / 255.0
    with Image.open(source_image_path) as src_im:
        sw, sh = src_im.size
        src_gray = np.asarray(src_im.convert("L").resize((gw, gh), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0

    src_ar = sw / max(sh, 1)
    gen_ar = gw / max(gh, 1)
    ar_diff_pct = round(abs(gen_ar - src_ar) / max(src_ar, 1e-6) * 100.0, 2)
    perspective_ok = ar_diff_pct <= 5.0

    src_mag = _sobel_mag(src_gray)
    gen_mag = _sobel_mag(gen_gray)

    regions: List[ProtectedRegionAlignment] = []
    aborted: List[str] = []
    warnings: List[str] = []
    if not perspective_ok:
        warnings.append(f"Camera aspect ratio drifted by {ar_diff_pct:.1f}% ({sw}x{sh} -> {gw}x{gh}).")

    for z in pmap.protected_zones:
        if z.bounds_norm is None:
            continue
        b = z.bounds_norm
        x0 = max(0, min(gw - 2, int(round(b.x_min * gw))))
        y0 = max(0, min(gh - 2, int(round(b.y_min * gh))))
        x1 = max(x0 + 2, min(gw, int(round(b.x_max * gw))))
        y1 = max(y0 + 2, min(gh, int(round(b.y_max * gh))))
        if (x1 - x0) < 12 or (y1 - y0) < 12:
            regions.append(
                ProtectedRegionAlignment(
                    zone_id=z.zone_id,
                    category=z.category,
                    label=z.label,
                    confidence=z.confidence,
                    status="unavailable",
                    safe_to_composite=False,
                    reason="Region too small for reliable alignment check.",
                )
            )
            aborted.append(z.zone_id)
            continue

        s_roi = src_mag[y0:y1, x0:x1]
        g_roi = gen_mag[y0:y1, x0:x1]
        edge_sim = _cosine_01(s_roi, g_roi)

        # Perimeter border ring (outer 12% of region box) validates frame/edge continuity
        bh = y1 - y0
        bw = x1 - x0
        pad_y = max(2, int(round(bh * 0.12)))
        pad_x = max(2, int(round(bw * 0.12)))
        ring = np.ones((bh, bw), dtype=bool)
        if bh > pad_y * 2 and bw > pad_x * 2:
            ring[pad_y : bh - pad_y, pad_x : bw - pad_x] = False
        border_sim = _cosine_01(s_roi[ring], g_roi[ring])

        luma_diff = round(float(abs(np.mean(src_gray[y0:y1, x0:x1]) - np.mean(gen_gray[y0:y1, x0:x1]))), 3)
        conf_ok = (z.confidence or "").lower() in ("high", "medium")

        if edge_sim is None or border_sim is None:
            status = "unavailable"
            safe = False
            reason = "Insufficient edge signal inside protected region."
        elif perspective_ok and conf_ok and edge_sim >= min_edge_sim and border_sim >= min_border_sim and luma_diff <= max_luma_diff:
            status = "aligned"
            safe = True
            reason = "Edge, border continuity, and luminance match within safe compositing thresholds."
        elif edge_sim >= 0.42 and border_sim >= 0.38:
            status = "moderate_shift"
            safe = False
            reason = (
                f"Moderate shift detected (edge={edge_sim:.2f}, border={border_sim:.2f}, luma_diff={luma_diff:.2f}); "
                "compositing aborted to prevent seams."
            )
        else:
            status = "misaligned"
            safe = False
            reason = (
                f"Misaligned region (edge={edge_sim:.2f}, border={border_sim:.2f}, luma_diff={luma_diff:.2f}); "
                "compositing aborted."
            )
            warnings.append(f"{z.zone_id} ({z.category}) appears shifted/resized/modified (edge={edge_sim:.2f}, border={border_sim:.2f}).")

        if not safe:
            aborted.append(z.zone_id)
        regions.append(
            ProtectedRegionAlignment(
                zone_id=z.zone_id,
                category=z.category,
                label=z.label,
                confidence=z.confidence,
                edge_similarity=edge_sim,
                border_edge_similarity=border_sim,
                luminance_diff=luma_diff,
                status=status,  # type: ignore[arg-type]
                safe_to_composite=safe,
                reason=reason,
            )
        )

    aligned_cnt = sum(1 for r in regions if r.status == "aligned")
    misaligned_cnt = sum(1 for r in regions if r.status == "misaligned")
    if not regions:
        overall = "unavailable"
    elif misaligned_cnt > 0 or not perspective_ok:
        overall = "misaligned"
    elif aligned_cnt == len(regions):
        overall = "aligned"
    else:
        overall = "moderate_shift"

    return AlignmentValidationReport(
        overall_status=overall,  # type: ignore[arg-type]
        safe_to_composite_any=(aligned_cnt > 0 and perspective_ok),
        aspect_ratio_diff_pct=ar_diff_pct,
        camera_perspective_ok=perspective_ok,
        regions_checked=len(regions),
        aligned_count=aligned_cnt,
        misaligned_count=misaligned_cnt,
        aborted_composite_zones=aborted,
        hallucinated_or_shifted_warnings=warnings,
        regions=regions,
    )


def apply_selective_protected_composite(
    source_image_path: Path,
    generated_image_bytes: bytes,
    pmap: Optional[ArchitecturalPreservationMap],
    categories: Tuple[str, ...] = ("mirrors", "glass_panels"),
    inset_ratio: float = 0.06,
    feather_radius_px: int = 8,
    min_confidence: Tuple[str, ...] = ("high", "medium"),
) -> Tuple[bytes, List[str]]:
    """Optionally feather-blend ONLY strict protected inner regions that PASS alignment validation.

    NEVER applies coarse bounding-box compositing without validating edge/border/luminance
    alignment first — misaligned zones are automatically aborted to prevent smeared edges.
    """
    import io

    if pmap is None:
        return generated_image_bytes, []

    alignment = validate_protected_region_alignment(source_image_path, generated_image_bytes, pmap)
    safe_ids = {r.zone_id for r in alignment.regions if r.safe_to_composite}
    if not safe_ids:
        return generated_image_bytes, []

    zones = [
        z
        for z in pmap.protected_zones
        if z.zone_id in safe_ids
        and z.category in categories
        and z.bounds_norm is not None
        and (z.confidence or "").lower() in min_confidence
    ]
    if not zones:
        return generated_image_bytes, []

    with Image.open(io.BytesIO(generated_image_bytes)) as gen_im:
        gen_rgb = gen_im.convert("RGB")
        gen_fmt = gen_im.format or "JPEG"
        gw, gh = gen_rgb.size
    with Image.open(source_image_path) as src_im:
        src_rgb = src_im.convert("RGB").resize((gw, gh), Image.Resampling.LANCZOS)

    alpha = Image.new("L", (gw, gh), 0)
    draw = ImageDraw.Draw(alpha)
    applied: List[str] = []
    for z in zones:
        b = z.bounds_norm
        assert b is not None
        bw = b.x_max - b.x_min
        bh = b.y_max - b.y_min
        if bw < 0.04 or bh < 0.04:
            continue
        x0 = max(0, min(gw - 1, int(round((b.x_min + bw * inset_ratio) * gw))))
        y0 = max(0, min(gh - 1, int(round((b.y_min + bh * inset_ratio) * gh))))
        x1 = max(x0 + 1, min(gw, int(round((b.x_max - bw * inset_ratio) * gw))))
        y1 = max(y0 + 1, min(gh, int(round((b.y_max - bh * inset_ratio) * gh))))
        draw.rectangle([x0, y0, x1, y1], fill=255)
        applied.append(z.zone_id)

    if not applied:
        return generated_image_bytes, []

    if feather_radius_px > 0:
        alpha = alpha.filter(ImageFilter.GaussianBlur(radius=feather_radius_px))

    alpha_np = np.asarray(alpha, dtype=np.float32) / 255.0
    alpha_np = alpha_np[..., None]
    src_np = np.asarray(src_rgb, dtype=np.float32)
    gen_np = np.asarray(gen_rgb, dtype=np.float32)
    blended = np.clip(src_np * alpha_np + gen_np * (1.0 - alpha_np), 0, 255).astype(np.uint8)
    out_im = Image.fromarray(blended, mode="RGB")

    buf = io.BytesIO()
    if gen_fmt.upper() == "PNG":
        out_im.save(buf, format="PNG")
    else:
        out_im.save(buf, format="JPEG", quality=92)
    return buf.getvalue(), applied
