"""Lightweight heuristic structural drift detection service (Pillow + NumPy only).

No heavyweight computer-vision or GPU dependencies (safe for Render Free 512 MB RAM).
Compares source and generated room images for:
- Aspect-ratio drift and dimension mismatch
- Overall Sobel gradient-magnitude similarity
- Horizontal / vertical architectural edge-pattern similarity (walls, door/window frames)
- Outer-shell perimeter similarity (ceiling band, left/right wall bands, floor corners)

IMPORTANT:
- This produces a heuristic similarity indicator (0-100), NOT proof that doors,
  windows, walls, or ceiling architecture are unchanged.
- Furniture and decor changes naturally reduce edge similarity.
- If images are missing, unreadable, or lack usable edge detail (e.g. blank image),
  returns status="unavailable" with structure_score=None rather than inventing a score.
"""

import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

from app.config.settings import get_settings
from app.schemas.analysis_schema import (
    DetectedElement,
    RoomAnalysisResult,
    compute_furniture_counts,
    normalize_furniture_type,
)
from app.schemas.image_generation_schema import FurnitureCheckResult, StructureCheckResult
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Configurable heuristic thresholds
ANALYSIS_CANVAS_LONG_EDGE = 256
ASPECT_RATIO_WARN_PCT = 5.0
ASPECT_RATIO_HIGH_DRIFT_PCT = 12.0
PRESERVED_MIN_SCORE = 68.0
MODERATE_DRIFT_MIN_SCORE = 45.0
MIN_EDGE_ENERGY = 1e-3

HEURISTIC_DISCLAIMER = (
    "Heuristic edge and alignment similarity score only — furniture, paint, and decor changes "
    "naturally lower it. A high score does NOT guarantee that walls, doors, windows, or ceiling "
    "structure are unchanged; always inspect the side-by-side comparison."
)


def _load_gray_array(image_path: Path, target_size: Optional[Tuple[int, int]] = None) -> Tuple[np.ndarray, int, int]:
    """Load an image as float32 grayscale [0, 1] without touching the file on disk."""
    with Image.open(image_path) as img:
        orig_w, orig_h = img.size
        gray = img.convert("L")
        if target_size is not None:
            gray = gray.resize(target_size, Image.Resampling.BILINEAR)
        arr = np.asarray(gray, dtype=np.float32) / 255.0
    return arr, orig_w, orig_h


def _sobel_gradients(gray: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute Sobel (gx, gy, magnitude) purely in NumPy (zero OpenCV needed)."""
    padded = np.pad(gray, ((1, 1), (1, 1)), mode="edge")
    gx = (
        -padded[:-2, :-2]
        + padded[:-2, 2:]
        - 2.0 * padded[1:-1, :-2]
        + 2.0 * padded[1:-1, 2:]
        - padded[2:, :-2]
        + padded[2:, 2:]
    )
    gy = (
        -padded[:-2, :-2]
        - 2.0 * padded[:-2, 1:-1]
        - padded[:-2, 2:]
        + padded[2:, :-2]
        + 2.0 * padded[2:, 1:-1]
        + padded[2:, 2:]
    )
    mag = np.sqrt(gx * gx + gy * gy)
    return np.abs(gx), np.abs(gy), mag


def _cosine_score_pct(a: np.ndarray, b: np.ndarray) -> Optional[float]:
    """Return cosine similarity scaled to [0, 100], or None when either signal is flat."""
    a_flat = a.ravel()
    b_flat = b.ravel()
    na = float(np.linalg.norm(a_flat))
    nb = float(np.linalg.norm(b_flat))
    if na < MIN_EDGE_ENERGY or nb < MIN_EDGE_ENERGY:
        return None
    sim = float(np.dot(a_flat, b_flat) / (na * nb))
    return round(max(0.0, min(100.0, sim * 100.0)), 1)


def _projection_profile_score(
    src_gx: np.ndarray,
    src_gy: np.ndarray,
    gen_gx: np.ndarray,
    gen_gy: np.ndarray,
) -> Optional[float]:
    """Compare normalized row/column edge-energy profiles (invariant to paint color & texture cleanup).

    Long horizontal edges (ceiling/floor/sill) produce peaks in row-sum(|gy|);
    long vertical edges (wall corners/door & window jambs) produce peaks in col-sum(|gx|).
    """
    src_hprof = np.sum(src_gy, axis=1)
    gen_hprof = np.sum(gen_gy, axis=1)
    src_vprof = np.sum(src_gx, axis=0)
    gen_vprof = np.sum(gen_gx, axis=0)
    s_h = _cosine_score_pct(src_hprof, gen_hprof)
    s_v = _cosine_score_pct(src_vprof, gen_vprof)
    vals = [s for s in (s_h, s_v) if s is not None]
    if not vals:
        return None
    return round(sum(vals) / len(vals), 1)


def _strong_edge_mask(mag: np.ndarray, quantile: float = 0.85) -> np.ndarray:
    """Keep top-15% strongest structural edges, suppressing peeling plaster & watermark noise."""
    thresh = float(np.quantile(mag, quantile))
    return np.where(mag >= thresh, mag, 0.0)


def _perimeter_mask(h: int, w: int) -> np.ndarray:
    """Boolean mask highlighting outer architectural shell (ceiling, side walls, floor edges)."""
    mask = np.zeros((h, w), dtype=bool)
    top_band = max(1, int(round(h * 0.22)))
    bottom_band = max(1, int(round(h * 0.15)))
    side_band = max(1, int(round(w * 0.18)))
    mask[:top_band, :] = True
    mask[h - bottom_band :, :] = True
    mask[:, :side_band] = True
    mask[:, w - side_band :] = True
    return mask


def check_structural_preservation(
    source_image_path: Path,
    generated_image_path: Path,
) -> StructureCheckResult:
    """Compare source vs generated image heuristically and return StructureCheckResult."""
    warnings: List[str] = []
    try:
        if not source_image_path.is_file() or not generated_image_path.is_file():
            return StructureCheckResult(
                available=False,
                structure_score=None,
                structure_status="unavailable",
                structure_warnings=["One or both images were unavailable for structural comparison."],
                disclaimer=HEURISTIC_DISCLAIMER,
            )

        with Image.open(source_image_path) as s_img:
            sw, sh = s_img.size
        with Image.open(generated_image_path) as g_img:
            gw, gh = g_img.size

        if sw <= 0 or sh <= 0 or gw <= 0 or gh <= 0:
            return StructureCheckResult(
                available=False,
                structure_score=None,
                structure_status="unavailable",
                structure_warnings=["Invalid image dimensions; comparison unavailable."],
                disclaimer=HEURISTIC_DISCLAIMER,
            )

        src_ar = round(sw / sh, 3)
        gen_ar = round(gw / gh, 3)
        ar_diff_pct = round(abs((gw / gh) - (sw / sh)) / max(sw / sh, 1e-6) * 100.0, 2)

        # Common comparison canvas matching the source aspect ratio
        longest = max(sw, sh)
        scale = min(1.0, ANALYSIS_CANVAS_LONG_EDGE / max(longest, 1))
        cw = max(32, int(round(sw * scale)))
        ch = max(32, int(round(sh * scale)))

        src_gray, _, _ = _load_gray_array(source_image_path, target_size=(cw, ch))
        gen_gray, _, _ = _load_gray_array(generated_image_path, target_size=(cw, ch))

        src_gx, src_gy, src_mag = _sobel_gradients(src_gray)
        gen_gx, gen_gy, gen_mag = _sobel_gradients(gen_gray)

        edge_score = _cosine_score_pct(src_mag, gen_mag)
        if edge_score is None:
            return StructureCheckResult(
                available=False,
                structure_score=None,
                structure_status="unavailable",
                aspect_ratio_source=src_ar,
                aspect_ratio_generated=gen_ar,
                aspect_ratio_diff_pct=ar_diff_pct,
                source_dimensions=f"{sw}x{sh}",
                generated_dimensions=f"{gw}x{gh}",
                structure_warnings=[
                    "Insufficient visible edge detail in source or generated image for reliable structural comparison."
                ],
                disclaimer=HEURISTIC_DISCLAIMER,
            )

        hx_score = _cosine_score_pct(src_gx, gen_gx)
        vy_score = _cosine_score_pct(src_gy, gen_gy)
        hv_candidates = [s for s in (hx_score, vy_score) if s is not None]
        hv_score = round(sum(hv_candidates) / len(hv_candidates), 1) if hv_candidates else edge_score

        strong_src = _strong_edge_mask(src_mag, quantile=0.85)
        strong_gen = _strong_edge_mask(gen_mag, quantile=0.85)
        strong_edge_score = _cosine_score_pct(strong_src, strong_gen)
        if strong_edge_score is None:
            strong_edge_score = edge_score

        projection_score = _projection_profile_score(src_gx, src_gy, gen_gx, gen_gy)
        if projection_score is None:
            projection_score = hv_score

        pmask = _perimeter_mask(ch, cw)
        boundary_score = _cosine_score_pct(src_mag[pmask], gen_mag[pmask])
        if boundary_score is None:
            boundary_score = edge_score

        # Paint/texture-tolerant weighted architectural heuristic (NOT mathematical proof)
        composite = (
            0.35 * projection_score
            + 0.25 * strong_edge_score
            + 0.20 * boundary_score
            + 0.10 * hv_score
            + 0.10 * edge_score
        )
        if ar_diff_pct > ASPECT_RATIO_WARN_PCT:
            penalty = min(25.0, (ar_diff_pct - ASPECT_RATIO_WARN_PCT) * 1.5)
            composite = max(0.0, composite - penalty)
        composite = round(max(0.0, min(100.0, composite)), 1)

        if ar_diff_pct > ASPECT_RATIO_HIGH_DRIFT_PCT:
            warnings.append(
                f"Aspect ratio shifted significantly ({ar_diff_pct:.1f}% difference: {sw}x{sh} vs {gw}x{gh})."
            )
        elif ar_diff_pct > ASPECT_RATIO_WARN_PCT:
            warnings.append(
                f"Minor aspect-ratio difference detected ({ar_diff_pct:.1f}%: {sw}x{sh} vs {gw}x{gh})."
            )

        if projection_score < 60.0:
            warnings.append("Horizontal/vertical architectural line profile drifted (check ceiling, floor, and window/door jambs).")
        if boundary_score < 45.0:
            warnings.append("Outer wall, ceiling, or floor-corner edge similarity is low — inspect for layout changes.")

        if composite >= PRESERVED_MIN_SCORE and ar_diff_pct <= ASPECT_RATIO_HIGH_DRIFT_PCT:
            status = "preserved"
        elif composite >= MODERATE_DRIFT_MIN_SCORE:
            status = "moderate_drift"
            if not warnings:
                warnings.append("Moderate geometric/edge differences detected (may be caused by restyling, paint, or lighting).")
        else:
            status = "high_drift"
            if not warnings:
                warnings.append("Low structural similarity detected; review side-by-side carefully for layout drift.")

        return StructureCheckResult(
            available=True,
            structure_score=composite,
            structure_status=status,
            aspect_ratio_source=src_ar,
            aspect_ratio_generated=gen_ar,
            aspect_ratio_diff_pct=ar_diff_pct,
            edge_similarity_score=edge_score,
            strong_edge_similarity_score=strong_edge_score,
            projection_similarity_score=projection_score,
            hv_line_similarity_score=hv_score,
            boundary_similarity_score=boundary_score,
            source_dimensions=f"{sw}x{sh}",
            generated_dimensions=f"{gw}x{gh}",
            structure_warnings=warnings,
            disclaimer=HEURISTIC_DISCLAIMER,
        )
    except Exception as exc:
        logger.warning("Structural preservation check failed gracefully: %s", type(exc).__name__)
        return StructureCheckResult(
            available=False,
            structure_score=None,
            structure_status="unavailable",
            structure_warnings=["Automated structural comparison failed safely; inspect images manually."],
            disclaimer=HEURISTIC_DISCLAIMER,
        )


FURNITURE_DISPLACEMENT_THRESHOLD = 0.16


def _box_center(el: DetectedElement) -> Optional[Tuple[float, float]]:
    if el.bounds_norm is None:
        return None
    b = el.bounds_norm
    return ((b.x_min + b.x_max) / 2.0, (b.y_min + b.y_max) / 2.0)


def compare_furniture_inventory(
    source_analysis: Optional[RoomAnalysisResult],
    generated_analysis: Optional[RoomAnalysisResult],
    allowed_removals: Optional[List[str]] = None,
) -> FurnitureCheckResult:
    """Deterministically compare individual furniture counts and bounding-box centers.

    Reports missing, likely merged, duplicated/added, and displaced items separately
    from permanent room architecture.
    """
    if source_analysis is None or not source_analysis.furniture:
        return FurnitureCheckResult(
            available=False,
            method="unavailable",
            status="unavailable",
            warnings=["Source furniture inventory unavailable; run Groq Vision on the original room first."],
        )
    if generated_analysis is None:
        return FurnitureCheckResult(
            available=False,
            method="unavailable",
            status="unavailable",
            source_counts=source_analysis.furniture_counts or compute_furniture_counts(source_analysis),
            warnings=["Generated-image furniture inventory unavailable; inspect side-by-side manually."],
        )

    src_counts = compute_furniture_counts(source_analysis)
    gen_counts = compute_furniture_counts(generated_analysis)
    allowed = sorted({a.strip().lower() for a in (allowed_removals or []) if a and a.strip()})
    allowed_set = set(allowed)

    missing_items: List[str] = []
    duplicated_items: List[str] = []
    displaced_items: List[str] = []
    warnings: List[str] = []

    all_types = sorted(set(src_counts.keys()) | set(gen_counts.keys()))
    for ftype in all_types:
        sc = src_counts.get(ftype, 0)
        gc = gen_counts.get(ftype, 0)
        if gc < sc:
            if ftype in allowed_set:
                warnings.append(
                    f"Removed {sc - gc} {ftype}(s) (explicitly allowed by selected budget/removal list)."
                )
            else:
                if sc >= 2 and gc == 1:
                    missing_items.append(f"{ftype}: {sc} -> {gc} (likely merged or 1 missing)")
                    warnings.append(f"{ftype}: source had {sc}, generated shows {gc} (possible merge or removal).")
                else:
                    missing_items.append(f"{ftype}: {sc} -> {gc} ({sc - gc} missing)")
                    warnings.append(f"{ftype}: source had {sc}, generated shows {gc} (missing).")
        elif gc > sc:
            duplicated_items.append(f"{ftype}: {sc} -> {gc} (+{gc - sc} added/duplicated)")
            warnings.append(f"{ftype}: source had {sc}, generated shows {gc} (added or duplicated).")

    # Check spatial displacement where BOTH source & generated have normalized boxes
    src_by_type: Dict[str, List[DetectedElement]] = {}
    gen_by_type: Dict[str, List[DetectedElement]] = {}
    for el in source_analysis.furniture:
        src_by_type.setdefault(normalize_furniture_type(el), []).append(el)
    for el in generated_analysis.furniture:
        gen_by_type.setdefault(normalize_furniture_type(el), []).append(el)

    for ftype, s_list in src_by_type.items():
        g_list = gen_by_type.get(ftype, [])
        s_boxed = [(_box_center(el), el) for el in s_list if _box_center(el) is not None]
        g_boxed = [(_box_center(el), el) for el in g_list if _box_center(el) is not None]
        if not s_boxed or not g_boxed:
            continue
        s_boxed.sort(key=lambda pair: pair[0][0])  # type: ignore[index]
        g_boxed.sort(key=lambda pair: pair[0][0])  # type: ignore[index]
        for (sc_pt, s_el), (gc_pt, g_el) in zip(s_boxed, g_boxed):
            dist = math.hypot(sc_pt[0] - gc_pt[0], sc_pt[1] - gc_pt[1])  # type: ignore[index]
            if dist > FURNITURE_DISPLACEMENT_THRESHOLD:
                label = s_el.element_id or s_el.name
                displaced_items.append(
                    f"{label} shifted ~{int(round(dist * 100))}% of frame width "
                    f"({sc_pt[0]:.2f},{sc_pt[1]:.2f} -> {gc_pt[0]:.2f},{gc_pt[1]:.2f})"  # type: ignore[index]
                )
                warnings.append(
                    f"Displaced {label} ({g_el.name}): center moved ~{int(round(dist * 100))}% of normalized frame."
                )

    has_drift = bool(missing_items or duplicated_items or displaced_items)
    status = "drift_detected" if has_drift else "preserved"
    summary = (
        f"Source {sum(src_counts.values())} item(s) vs generated {sum(gen_counts.values())} item(s): "
        + (
            "no count mismatches or major shifts detected."
            if not has_drift
            else f"{len(missing_items)} missing/merged, {len(duplicated_items)} added/duplicated, {len(displaced_items)} displaced."
        )
    )
    return FurnitureCheckResult(
        available=True,
        method="vision_inventory_diff",
        status=status,
        source_counts=src_counts,
        generated_counts=gen_counts,
        allowed_removals=allowed,
        missing_items=missing_items,
        duplicated_or_added_items=duplicated_items,
        displaced_items=displaced_items,
        warnings=warnings,
        summary=summary,
    )


def compare_architecture_vision(
    source_analysis: Optional[RoomAnalysisResult],
    generated_analysis: Optional[RoomAnalysisResult],
) -> List[str]:
    """Return honest Vision-based warnings if walls, doors, windows, or ceiling counts changed."""
    if source_analysis is None or generated_analysis is None:
        return []
    out: List[str] = []
    for label, src_list, gen_list in (
        ("walls", source_analysis.walls, generated_analysis.walls),
        ("doors", source_analysis.doors, generated_analysis.doors),
        ("windows", source_analysis.windows, generated_analysis.windows),
        ("mirrors", source_analysis.mirrors, generated_analysis.mirrors),
        ("glass_panels", source_analysis.glass_panels, generated_analysis.glass_panels),
        ("ceiling", source_analysis.ceiling, generated_analysis.ceiling),
        ("built_in_structures", source_analysis.built_in_structures, generated_analysis.built_in_structures),
        ("fixed_appliances", source_analysis.fixed_appliances, generated_analysis.fixed_appliances),
    ):
        if len(src_list) > 0 and len(gen_list) != len(src_list):
            out.append(
                f"Vision detected {len(src_list)} {label} feature(s) in source vs {len(gen_list)} in generated image."
            )
    if len(source_analysis.windows) == 0 and len(generated_analysis.windows) > 0:
        out.append(
            f"Hallucinated window warning: source had 0 windows, generated image shows {len(generated_analysis.windows)}."
        )
    if len(source_analysis.mirrors) > len(generated_analysis.mirrors) and len(generated_analysis.windows) > len(source_analysis.windows):
        out.append(
            "Possible mirror-to-window conversion detected (mirror count dropped while window count increased)."
        )
    if source_analysis.windows and generated_analysis.windows:
        sc = _box_center(source_analysis.windows[0])
        gc = _box_center(generated_analysis.windows[0])
        if sc is not None and gc is not None:
            w_shift = math.hypot(sc[0] - gc[0], sc[1] - gc[1])
            if w_shift > 0.14:
                out.append(
                    f"Window center appears shifted ~{int(round(w_shift * 100))}% of normalized frame."
                )
    return out


def check_furniture_preservation_with_vision(
    source_analysis: Optional[RoomAnalysisResult],
    generated_image_path: Path,
    mime_type: str = "image/png",
    allowed_removals: Optional[List[str]] = None,
) -> FurnitureCheckResult:
    """Inspect generated image with Groq Vision to audit furniture count & position separately."""
    if source_analysis is None or not source_analysis.furniture:
        return compare_furniture_inventory(source_analysis, None, allowed_removals)
    if not get_settings().groq_api_key:
        return FurnitureCheckResult(
            available=False,
            method="unavailable",
            status="unavailable",
            source_counts=source_analysis.furniture_counts or compute_furniture_counts(source_analysis),
            allowed_removals=list(allowed_removals or []),
            warnings=["GROQ_API_KEY not configured for post-generation furniture verification."],
        )
    try:
        from app.services.groq_vision_service import groq_vision_service

        gen_analysis, _ = groq_vision_service.analyze_room_image(
            image_path=generated_image_path,
            mime_type=mime_type,
            additional_context="Inventory every visible furniture item separately for preservation verification.",
            allow_stage2=False,
            skip_on_rate_limit=True,
        )
        return compare_furniture_inventory(source_analysis, gen_analysis, allowed_removals)
    except Exception as exc:
        logger.warning("Post-generation furniture Vision check skipped gracefully: %s", type(exc).__name__)
        return FurnitureCheckResult(
            available=False,
            method="unavailable",
            status="unavailable",
            source_counts=source_analysis.furniture_counts or compute_furniture_counts(source_analysis),
            allowed_removals=list(allowed_removals or []),
            warnings=["Post-generation furniture verification unavailable; inspect side-by-side manually."],
        )
