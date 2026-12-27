"""Unit tests for the internal architectural preservation map, object disambiguation & mask utilities."""

import io
from pathlib import Path

from PIL import Image

from app.schemas.analysis_schema import (
    DetectedElement,
    NormalizedBounds,
    RoomAnalysisResult,
    assign_stable_element_ids,
)
from app.schemas.image_generation_schema import ImageGenerationRequest
from app.services.image_generation_service import build_redesign_prompt
from app.services.preservation_map_service import (
    apply_selective_protected_composite,
    build_preservation_map,
    format_preservation_map_prompt,
    render_preservation_mask,
)
from app.services.structure_check_service import compare_architecture_vision


def _sample_room_analysis() -> RoomAnalysisResult:
    return RoomAnalysisResult(
        room_type_estimate="dining hall",
        room_type_canonical="dining room",
        room_type_confidence=0.92,
        needs_room_confirmation=False,
        walls=[
            DetectedElement(name="left wall", position="left", confidence="high"),
            DetectedElement(name="back wall", position="back", confidence="high"),
        ],
        doors=[
            DetectedElement(
                name="dark hallway opening",
                position="right fg",
                bounds_norm=NormalizedBounds(x_min=0.72, y_min=0.15, x_max=0.98, y_max=0.95),
                confidence="high",
            )
        ],
        windows=[],
        mirrors=[
            DetectedElement(
                name="framed wall mirror",
                position="back wall center",
                bounds_norm=NormalizedBounds(x_min=0.38, y_min=0.22, x_max=0.58, y_max=0.52),
                confidence="high",
            )
        ],
        glass_panels=[
            DetectedElement(
                name="interior glass partition",
                position="left side",
                bounds_norm=NormalizedBounds(x_min=0.05, y_min=0.20, x_max=0.20, y_max=0.80),
                confidence="medium",
            )
        ],
        built_in_structures=[
            DetectedElement(name="floor-to-ceiling bookcase", position="right wall", confidence="high")
        ],
        fixed_appliances=[],
        furniture=[
            DetectedElement(
                name="wooden wardrobe",
                object_type="wardrobe",
                position="left wall",
                bounds_norm=NormalizedBounds(x_min=0.10, y_min=0.30, x_max=0.28, y_max=0.80),
                confidence="high",
            ),
            DetectedElement(
                name="wooden wardrobe",
                object_type="wardrobe",
                position="back corner",
                bounds_norm=NormalizedBounds(x_min=0.52, y_min=0.35, x_max=0.68, y_max=0.72),
                confidence="medium",
            ),
        ],
    )


def test_stable_element_ids_and_separate_mirror_glass_guards():
    analysis = _sample_room_analysis()
    assign_stable_element_ids(analysis)
    assert [w.element_id for w in analysis.walls] == ["wall_1", "wall_2"]
    assert analysis.doors[0].element_id == "door_1"
    assert analysis.mirrors[0].element_id == "mirror_1"
    assert analysis.glass_panels[0].element_id == "glass_panel_1"
    assert analysis.built_in_structures[0].element_id == "built_in_1"
    assert [f.element_id for f in analysis.furniture] == ["wardrobe_1", "wardrobe_2"]

    pmap = build_preservation_map(analysis)
    assert pmap is not None
    assert pmap.summary_counts["mirrors"] == 1
    assert pmap.summary_counts["glass_panels"] == 1
    assert pmap.summary_counts["windows"] == 0
    assert pmap.summary_counts["built_in_structures"] == 1
    assert pmap.summary_counts["movable_furniture"] == 2
    assert any("mirror_1" in g and "NEVER convert it into a window" in g for g in pmap.misclassification_guards)
    assert any("door_1" in g and "refrigerator" in g for g in pmap.misclassification_guards)
    assert any("wardrobe_1, wardrobe_2" in g for g in pmap.misclassification_guards)
    assert any("NO windows exist" in s for s in pmap.absent_features_locked)

    prompt = build_redesign_prompt(
        ImageGenerationRequest(
            image_id="test-img",
            design_style="Modern",
            room_type="dining room",
            room_analysis=analysis,
        )
    )
    assert "mirror_1" in prompt
    assert "NOT windows!" in prompt
    assert "mirror turned into window" in prompt
    assert "door turned into refrigerator" in prompt
    assert "wardrobe_1" in prompt and "wardrobe_2" in prompt


def test_render_preservation_mask_and_selective_composite(tmp_path: Path):
    analysis = _sample_room_analysis()
    pmap = build_preservation_map(analysis)
    mask = render_preservation_mask(pmap, width=100, height=100)
    assert mask.size == (100, 100)
    # Center of mirror_1 [0.38..0.58, 0.22..0.52] must be 0 (protected)
    assert mask.getpixel((48, 37)) == 0
    # Open floor area outside boxes must be 255 (editable)
    assert mask.getpixel((50, 95)) == 255

    # Selective composite restores inner mirror pixels when aligned, and ABORTS when misaligned
    src_path = tmp_path / "src.png"
    src_im = Image.new("RGB", (100, 100), (20, 40, 220))
    # Draw distinct edge pattern inside mirror box [38..58, 22..52] so Sobel signal is non-flat
    for x in range(40, 56, 4):
        for y in range(24, 50):
            src_im.putpixel((x, y), (200, 210, 250))
    src_im.save(src_path)

    # Case 1: Aligned generated image (identical mirror + matching border ring, edited bottom floor)
    aligned_im = src_im.copy()
    for x in range(0, 100):
        for y in range(70, 100):
            aligned_im.putpixel((x, y), (240, 240, 240))
    aligned_buf = io.BytesIO()
    aligned_im.save(aligned_buf, format="PNG")

    out_bytes, applied = apply_selective_protected_composite(
        source_image_path=src_path,
        generated_image_bytes=aligned_buf.getvalue(),
        pmap=pmap,
        categories=("mirrors",),
        inset_ratio=0.05,
        feather_radius_px=1,
    )
    assert applied == ["mirror_1"]
    with Image.open(io.BytesIO(out_bytes)) as out_im:
        r_m, g_m, b_m = out_im.getpixel((45, 37))
        r_bg, g_bg, b_bg = out_im.getpixel((50, 95))
    assert b_m > 180 and r_m < 60  # mirror interior preserved when aligned
    assert r_bg > 220 and g_bg > 220 and b_bg > 220

    # Case 2: Misaligned generated image (shifted/flat solid box) -> ABORTS compositing!
    misaligned_buf = io.BytesIO()
    Image.new("RGB", (100, 100), (255, 220, 180)).save(misaligned_buf, format="PNG")
    out_aborted, applied_aborted = apply_selective_protected_composite(
        source_image_path=src_path,
        generated_image_bytes=misaligned_buf.getvalue(),
        pmap=pmap,
        categories=("mirrors",),
        inset_ratio=0.05,
        feather_radius_px=1,
    )
    assert applied_aborted == []
    assert out_aborted == misaligned_buf.getvalue()


def test_architecture_vision_diff_flags_mirror_to_window_and_hallucinated_window():
    src = _sample_room_analysis()
    gen = _sample_room_analysis().model_copy(
        update={
            "mirrors": [],
            "windows": [DetectedElement(name="window", position="back wall", confidence="high")],
        }
    )
    warnings = compare_architecture_vision(src, gen)
    assert any("Hallucinated window" in w for w in warnings)
    assert any("mirror-to-window" in w for w in warnings)


def test_two_stage_vision_recovers_furniture_and_reclassifies_bright_mirror(tmp_path: Path, monkeypatch):
    import json
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from app.services import groq_vision_service as vision_mod

    img_path = tmp_path / "room.jpg"
    Image.new("RGB", (200, 150), (180, 180, 180)).save(img_path)

    stage1 = {
        "room_type_estimate": "study room",
        "room_type_canonical": "study room",
        "room_type_confidence": 0.92,
        "walls": [{"name": "left wall", "confidence": "high"}, {"name": "back wall", "confidence": "high"}],
        "doors": [],
        "windows": [
            {"element_id": "window_1", "name": "bright rectangle", "position": "back wall", "confidence": "medium"}
        ],
        "mirrors": [],
        "built_in_structures": [{"name": "back bookshelves", "confidence": "high"}],
        "furniture": [],  # Simulate Stage 1 omitting furniture on dense study room
    }
    stage2 = {
        "furniture": [
            {"element_id": "desk_1", "object_type": "desk", "name": "wood desk", "position": "left", "confidence": "high"},
            {"element_id": "chair_1", "object_type": "chair", "name": "swivel chair", "position": "center", "relationship": "in front of desk_1", "confidence": "high"},
        ],
        "window_audit": [
            {"element_id": "window_1", "verdict": "wall_mirror", "reason": "indoor ceiling reflection, flat frame"}
        ],
        "space_and_layout_notes": "Narrow study aisle.",
        "uncertainties": [],
    }
    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = [
        SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=json.dumps(stage1)))]),
        SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=json.dumps(stage2)))]),
    ]
    svc = vision_mod.GroqVisionService()
    monkeypatch.setattr(svc, "_get_client", lambda: mock_client)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_fake_key")
    from app.config.settings import get_settings
    get_settings.cache_clear()

    analysis, _ = svc.analyze_room_image(img_path, mime_type="image/jpeg")
    assert mock_client.chat.completions.create.call_count == 2
    # Stage 2 recovered both desk_1 & chair_1!
    assert [f.element_id for f in analysis.furniture] == ["desk_1", "chair_1"]
    assert analysis.furniture_counts == {"desk": 1, "chair": 1}
    # Stage 2 reclassified bright backlit window_1 -> mirror_1!
    assert len(analysis.windows) == 0
    assert len(analysis.mirrors) == 1
    assert analysis.mirrors[0].element_id == "mirror_1"
    assert any("Reclassified window_1 from window to wall mirror" in u for u in analysis.uncertainties)


def test_ambiguous_opening_guard_flags_unverified_window_with_mirrors():
    analysis = RoomAnalysisResult(
        room_type_canonical="dining room",
        room_type_confidence=0.9,
        mirrors=[DetectedElement(name="right wall mirror", confidence="high")],
        windows=[DetectedElement(name="bright opening", position="back wall", confidence="medium")],
    )
    pmap = build_preservation_map(analysis)
    assert pmap is not None
    assert len(pmap.ambiguous_openings) == 1
    assert "no exterior proof in room with mirrors" in pmap.ambiguous_openings[0]
    assert "DO NOT add curtains" in pmap.ambiguous_openings[0]


def test_alignment_validation_detects_shift_and_aborts(tmp_path: Path):
    from app.services.preservation_map_service import validate_protected_region_alignment

    analysis = _sample_room_analysis()
    pmap = build_preservation_map(analysis)
    src = tmp_path / "src.png"
    src_im = Image.new("RGB", (200, 200), (120, 120, 120))
    for i in range(0, 200, 8):
        for y in range(200):
            src_im.putpixel((i, y), (20, 20, 20))
    src_im.save(src)

    # Completely shifted / different aspect ratio generated image (200x100)
    gen_buf = io.BytesIO()
    Image.new("RGB", (200, 100), (250, 250, 250)).save(gen_buf, format="PNG")
    report = validate_protected_region_alignment(src, gen_buf.getvalue(), pmap)
    assert report.camera_perspective_ok is False
    assert report.safe_to_composite_any is False
    assert report.overall_status == "misaligned"
    assert "mirror_1" in report.aborted_composite_zones


def test_living_room_budget_tiers_differentiate_20k_60k_100k():
    from app.services.cost_estimation_service import determine_budget_tier

    # Standard 15x12 ft (180 sq ft) living room must produce 3 distinct tiers!
    t20 = determine_budget_tier(20000, 180.0, room_type="living room")
    t60 = determine_budget_tier(60000, 180.0, room_type="living room")
    t100 = determine_budget_tier(100000, 180.0, room_type="living room")
    assert (t20, t60, t100) == ("ultra_budget", "economy", "mid_range")


def test_groq_429_falls_back_to_gemini_vision(tmp_path: Path, monkeypatch):
    import httpx
    from groq import RateLimitError
    from app.config.settings import get_settings
    from app.services import groq_vision_service as vision_mod

    img_path = tmp_path / "room.jpg"
    Image.new("RGB", (200, 150), (160, 160, 160)).save(img_path)

    fake_resp = httpx.Response(
        status_code=429,
        request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions"),
        json={"error": {"message": "Rate limit reached", "code": "rate_limit_exceeded"}},
    )
    from unittest.mock import MagicMock

    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = RateLimitError(
        message="Rate limit reached",
        response=fake_resp,
        body={"error": {"message": "Rate limit reached", "code": "rate_limit_exceeded"}},
    )
    svc = vision_mod.GroqVisionService()
    monkeypatch.setattr(svc, "_get_client", lambda: mock_client)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_fake_key")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza_fake_key")
    get_settings.cache_clear()

    expected_analysis = RoomAnalysisResult(
        room_type_canonical="bedroom",
        room_type_confidence=0.95,
        needs_room_confirmation=False,
        furniture=[
            DetectedElement(element_id="wardrobe_1", object_type="wardrobe", name="wood wardrobe"),
            DetectedElement(element_id="wardrobe_2", object_type="wardrobe", name="corner wardrobe"),
        ],
    )
    monkeypatch.setattr(
        svc,
        "_analyze_with_gemini_fallback",
        lambda **_kwargs: (expected_analysis, "gemini:gemini-3.5-flash-lite"),
    )
    result, model_used = svc.analyze_room_image(img_path, mime_type="image/jpeg")
    assert model_used == "gemini:gemini-3.5-flash-lite"
    assert [f.element_id for f in result.furniture] == ["wardrobe_1", "wardrobe_2"]


