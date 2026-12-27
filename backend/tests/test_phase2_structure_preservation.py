"""Phase 2.1 tests: aspect-ratio-matched output dimensions, extended Vision schema,
structural prompt locks, budget differentiation, and no unsupported Cloudflare params.
"""

import base64
from pathlib import Path

import httpx
from PIL import Image

from app.config.settings import get_settings
from app.schemas.analysis_schema import DetectedElement, NormalizedBounds, RoomAnalysisResult
from app.schemas.budget_schema import RoomDimensions
from app.schemas.image_generation_schema import ImageGenerationRequest
from app.services import image_generation_service as img_gen_module
from tests.conftest import make_test_image_bytes


class _MockAsyncClient:
    def __init__(self, response: httpx.Response, captured: dict):
        self._response = response
        self._captured = captured

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, headers=None, data=None, files=None):
        self._captured["url"] = url
        self._captured["data"] = data
        self._captured["files"] = files
        return self._response


def test_compute_output_dimensions_preserves_aspect_ratio_and_avoids_upscale():
    # 4:3 large landscape -> 1024x768 (exact 4:3)
    w, h = img_gen_module.compute_output_dimensions(1600, 1200)
    assert (w, h) == (1024, 768)
    assert w % 64 == 0 and h % 64 == 0

    # 16:9 large landscape -> 1024x576 (exact 16:9)
    w, h = img_gen_module.compute_output_dimensions(1920, 1080)
    assert (w, h) == (1024, 576)
    assert abs((w / h) - (1920 / 1080)) / (1920 / 1080) < 0.02

    # 9:16 portrait -> 576x1024 (exact 9:16)
    w, h = img_gen_module.compute_output_dimensions(1080, 1920)
    assert (w, h) == (576, 1024)

    # Small image must NOT be blindly upscaled to 768x768
    w, h = img_gen_module.compute_output_dimensions(320, 240)
    assert max(w, h) <= 384
    assert w >= 256 and h >= 256
    assert w % 64 == 0 and h % 64 == 0

    # 800x600 -> 768x576 (never square 768x768!)
    w, h = img_gen_module.compute_output_dimensions(800, 600)
    assert (w, h) == (768, 576)


def test_room_analysis_extended_fields_backward_compatible_and_validated():
    # Legacy payload without new Phase 2.1 fields still validates cleanly
    legacy = RoomAnalysisResult.model_validate(
        {"room_type_estimate": "bedroom", "overall_summary": "Simple bedroom."}
    )
    assert legacy.ceiling == []
    assert legacy.fixed_architectural_elements == []
    assert legacy.camera_viewpoint is None

    # Full structural payload validates
    rich = RoomAnalysisResult(
        room_type_estimate="bedroom",
        overall_summary="Bedroom with one window and wooden door.",
        walls=[DetectedElement(name="back wall", position="center", confidence="high", is_permanent=True)],
        doors=[
            DetectedElement(
                name="wooden door",
                position="left wall foreground",
                shape="rectangular",
                bounds_norm=NormalizedBounds(x_min=0.02, y_min=0.15, x_max=0.22, y_max=0.92),
                confidence="high",
                is_permanent=True,
            )
        ],
        windows=[
            DetectedElement(
                name="sliding window",
                position="back wall right",
                shape="rectangular",
                confidence="high",
                is_permanent=True,
            )
        ],
        ceiling=[DetectedElement(name="flat concrete ceiling with fan", position="top", is_permanent=True)],
        camera_viewpoint="eye-level corner view",
        permanent_elements_summary=["window on right", "door on left", "flat ceiling"],
    )
    assert rich.doors[0].bounds_norm.x_min == 0.02

    # Vision model 4-element list format [x_min, y_min, x_max, y_max] (e.g. qwen3.8-27b) MUST validate cleanly
    from_list = DetectedElement.model_validate(
        {"name": "window", "bounds_norm": [0.1, 0.2, 0.5, 0.7], "confidence": "high"}
    )
    assert from_list.bounds_norm is not None
    assert (from_list.bounds_norm.x_min, from_list.bounds_norm.y_max) == (0.1, 0.7)

    # Malformed/out-of-range bounds on DetectedElement safely downgrade to None instead of failing Vision parse
    bad_el = DetectedElement.model_validate({"name": "table", "bounds_norm": [0.1, 1.5, 0.5, 0.7]})
    assert bad_el.bounds_norm is None

    # Out-of-range normalized bounds directly on NormalizedBounds still rejected
    try:
        NormalizedBounds(x_min=-0.2, y_min=0.0, x_max=1.5, y_max=1.0)
        raise AssertionError("Out-of-range bounds should fail validation")
    except Exception:
        pass


def test_vision_analysis_reaches_prompt_with_structural_locks_and_no_false_ceiling():
    analysis = RoomAnalysisResult(
        room_type_estimate="bedroom",
        overall_summary="Compact Indian bedroom.",
        doors=[DetectedElement(name="teak door", position="left wall", shape="rectangular", confidence="high")],
        windows=[
            DetectedElement(
                name="grilled window",
                position="back wall center",
                shape="rectangular",
                bounds_norm=NormalizedBounds(x_min=0.35, y_min=0.18, x_max=0.70, y_max=0.62),
                confidence="high",
            )
        ],
        ceiling=[DetectedElement(name="flat ceiling with ceiling fan", position="top")],
        camera_viewpoint="eye-level doorway view",
        floor_boundaries="bottom corners visible",
        permanent_elements_summary=["grilled window back center", "teak door left wall"],
    )

    p_20 = img_gen_module.build_redesign_prompt(
        ImageGenerationRequest(
            image_id="img1",
            design_style="Modern",
            room_type="bedroom",
            dimensions=RoomDimensions(length=12, width=10, height=9, unit="ft"),
            budget_inr=20000,
            room_analysis=analysis,
        )
    )
    p_60 = img_gen_module.build_redesign_prompt(
        ImageGenerationRequest(
            image_id="img1",
            design_style="Modern",
            room_type="bedroom",
            dimensions=RoomDimensions(length=12, width=10, height=9, unit="ft"),
            budget_inr=60000,
            room_analysis=analysis,
        )
    )
    p_100 = img_gen_module.build_redesign_prompt(
        ImageGenerationRequest(
            image_id="img1",
            design_style="Modern",
            room_type="bedroom",
            dimensions=RoomDimensions(length=12, width=10, height=9, unit="ft"),
            budget_inr=100000,
            room_analysis=analysis,
        )
    )

    for p in (p_20, p_60, p_100):
        assert "IMMUTABLE ARCHITECTURAL SHELL" in p
        assert "window_1: grilled window (at back wall center" in p
        assert "[0.35,0.18-0.70,0.62]" in p
        assert "door_1: teak door (at left wall" in p
        assert "eye-level doorway view" in p
        assert "NO false ceiling" in p or "Do NOT add false ceilings" in p
        assert "cove glow" not in p.lower()

    # Budget tiers produce clearly distinct design guidance (0 luxury leaks in positive 20k prompt!)
    pos_20 = p_20.split("Avoid:")[0].lower()
    assert "rs. 20,000" in pos_20 and "distemper" in pos_20
    assert "bold charcoal" not in pos_20 and "track lighting" not in pos_20
    assert "track lighting" in p_20.split("Avoid:")[1].lower()
    assert "Rs. 60,000" in p_60 and "MID-RANGE" in p_60
    assert "Rs. 1,00,000+" in p_100 and "PREMIUM" in p_100
    assert p_20 != p_60 != p_100


def test_cloudflare_call_sends_aspect_matched_dims_and_no_unsupported_fields(
    client, auth_headers, monkeypatch
):
    monkeypatch.setenv("IMAGE_GEN_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "0123456789abcdef0123456789abcdef")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf_secret_test")
    get_settings.cache_clear()

    # Upload 16:9 image (1280x720) -> output should be 1024x576, NOT 768x768
    up = client.post(
        "/api/uploads/room-image",
        files={"file": ("wide.png", make_test_image_bytes("PNG", size=(1280, 720)), "image/png")},
        headers=auth_headers,
    )
    assert up.status_code == 201
    image_id = up.json()["image_id"]

    gen_png = make_test_image_bytes("PNG", size=(1024, 576), color=(140, 160, 150))
    fake_resp = httpx.Response(
        status_code=200,
        headers={"content-type": "application/json"},
        json={"success": True, "errors": [], "result": {"image": base64.b64encode(gen_png).decode("ascii")}},
    )
    captured = {}
    monkeypatch.setattr(
        img_gen_module.httpx,
        "AsyncClient",
        lambda timeout=None: _MockAsyncClient(fake_resp, captured),
    )

    resp = client.post(
        "/api/design/generate-image",
        json={
            "image_id": image_id,
            "design_style": "Scandinavian",
            "room_type": "bedroom",
            "strength": 0.55,
            "room_analysis": {
                "room_type_estimate": "bedroom",
                "overall_summary": "Wide bedroom shot.",
                "windows": [{"name": "wide window", "position": "right wall", "confidence": "high"}],
                "doors": [{"name": "entry door", "position": "left wall", "confidence": "low"}],
            },
        },
        headers=auth_headers,
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["source_width"] == 1280
    assert body["source_height"] == 720
    assert body["output_width"] == 1024
    assert body["output_height"] == 576
    assert "window_1: wide window (at right wall)" in body["prompt_used"]
    assert "door_1: entry door (at left wall, uncertain-keep-original)" in body["prompt_used"]
    assert body["preservation_map"] is not None
    assert body["preservation_map"]["summary_counts"]["windows"] == 1
    assert body["preservation_map"]["summary_counts"]["doors"] == 1

    # Verify Cloudflare payload contains ONLY supported multipart fields
    sent_data = captured["data"]
    assert set(sent_data.keys()) == {"prompt", "width", "height"}
    assert sent_data["width"] == "1024"
    assert sent_data["height"] == "576"
    assert "strength" not in sent_data
    assert "negative_prompt" not in sent_data
    # Phase 2.2 structure_check field returned cleanly (solid test PNG -> honestly 'unavailable')
    assert "structure_check" in body
    assert body["structure_check"]["structure_status"] == "unavailable"
    assert body["structure_check"]["structure_score"] is None


def _draw_room_wireframe(path: Path, size=(400, 300), variant: str = "original") -> None:
    """Create a deterministic room image with crisp wall corners, door, and window edges."""
    from PIL import ImageDraw

    bg = (230, 225, 215) if variant == "original" else (210, 220, 215)
    img = Image.new("RGB", size, bg)
    draw = ImageDraw.Draw(img)
    w, h = size
    # Back wall rectangle + perspective corner lines
    if variant == "different_layout":
        draw.rectangle([w * 0.05, h * 0.05, w * 0.95, h * 0.95], outline=(20, 20, 20), width=5)
        draw.ellipse([w * 0.25, h * 0.2, w * 0.75, h * 0.8], outline=(30, 30, 30), width=6)
    else:
        bx1, by1, bx2, by2 = int(w * 0.2), int(h * 0.18), int(w * 0.8), int(h * 0.78)
        draw.rectangle([bx1, by1, bx2, by2], outline=(40, 40, 40), width=4)
        draw.line([(0, 0), (bx1, by1)], fill=(40, 40, 40), width=4)
        draw.line([(w, 0), (bx2, by1)], fill=(40, 40, 40), width=4)
        draw.line([(0, h), (bx1, by2)], fill=(40, 40, 40), width=4)
        draw.line([(w, h), (bx2, by2)], fill=(40, 40, 40), width=4)
        # Window on back wall right
        draw.rectangle([int(w * 0.52), int(h * 0.25), int(w * 0.74), int(h * 0.52)], fill=(190, 210, 225), outline=(30, 30, 30), width=3)
        # Door on left wall
        draw.rectangle([int(w * 0.04), int(h * 0.26), int(w * 0.16), int(h * 0.85)], fill=(140, 100, 70), outline=(30, 30, 30), width=3)
        # Movable bed/furniture box
        bed_color = (160, 155, 145) if variant == "original" else (80, 120, 110)
        draw.rectangle([int(w * 0.30), int(h * 0.58), int(w * 0.65), int(h * 0.82)], fill=bed_color, outline=(50, 50, 50), width=2)
    img.save(path, format="PNG")


def test_structure_check_identical_restyle_drift_and_unavailable(tmp_path: Path):
    from app.services.structure_check_service import check_structural_preservation

    orig = tmp_path / "orig.png"
    restyle = tmp_path / "restyle.png"
    diff = tmp_path / "diff.png"
    blank = tmp_path / "blank.png"
    missing = tmp_path / "missing.png"

    _draw_room_wireframe(orig, size=(400, 300), variant="original")
    _draw_room_wireframe(restyle, size=(800, 600), variant="restyle")
    _draw_room_wireframe(diff, size=(300, 500), variant="different_layout")
    Image.new("RGB", (400, 300), color=(200, 200, 200)).save(blank, format="PNG")

    res_same = check_structural_preservation(orig, orig)
    assert res_same.available is True
    assert res_same.structure_status == "preserved"
    assert res_same.structure_score >= 95.0
    assert res_same.aspect_ratio_diff_pct == 0.0

    res_restyle = check_structural_preservation(orig, restyle)
    assert res_restyle.available is True
    assert res_restyle.structure_status == "preserved"
    assert res_restyle.structure_score >= 70.0
    assert res_restyle.aspect_ratio_diff_pct == 0.0

    res_diff = check_structural_preservation(orig, diff)
    assert res_diff.available is True
    assert res_diff.structure_status in ("moderate_drift", "high_drift")
    assert res_diff.aspect_ratio_diff_pct > 12.0
    assert len(res_diff.structure_warnings) >= 1

    res_blank = check_structural_preservation(orig, blank)
    assert res_blank.available is False
    assert res_blank.structure_status == "unavailable"
    assert res_blank.structure_score is None

    res_missing = check_structural_preservation(orig, missing)
    assert res_missing.available is False
    assert res_missing.structure_status == "unavailable"
    assert res_missing.structure_score is None


def test_evaluate_architectural_completeness_reports_missing_honestly():
    from app.schemas.analysis_schema import evaluate_architectural_completeness

    incomplete = RoomAnalysisResult(
        room_type_estimate="bedroom",
        overall_summary="Only furniture returned.",
        furniture=[DetectedElement(name="bed", confidence="high")],
    )
    chk_inc = evaluate_architectural_completeness(incomplete)
    assert chk_inc.is_complete is False
    assert chk_inc.walls_detected is False
    assert chk_inc.ceiling_detected is False
    assert chk_inc.camera_viewpoint_available is False
    assert "walls" in chk_inc.missing_fields
    assert "ceiling" in chk_inc.missing_fields
    assert "camera_viewpoint" in chk_inc.missing_fields

    complete = RoomAnalysisResult(
        room_type_estimate="bedroom",
        overall_summary="Full architectural summary.",
        walls=[DetectedElement(name="back wall", position="center", confidence="high", is_permanent=True)],
        windows=[DetectedElement(name="window", position="left wall", bounds_norm=[0.1, 0.2, 0.4, 0.6], confidence="high")],
        ceiling=[DetectedElement(name="flat ceiling", position="top", confidence="high", is_permanent=True)],
        camera_viewpoint="eye-level corner view",
    )
    chk_ok = evaluate_architectural_completeness(complete)
    assert chk_ok.is_complete is True
    assert chk_ok.walls_detected is True
    assert chk_ok.windows_detected is True
    assert chk_ok.ceiling_detected is True
    assert chk_ok.camera_viewpoint_available is True
    assert chk_ok.valid_bounds_count == 1
    assert chk_ok.missing_fields == []


def test_furniture_counts_prompt_lock_and_separate_inventory_comparison():
    from app.schemas.analysis_schema import compute_furniture_counts
    from app.services.structure_check_service import compare_furniture_inventory

    src = RoomAnalysisResult(
        room_type_estimate="bedroom",
        overall_summary="Two twin beds and two wardrobes.",
        furniture=[
            DetectedElement(element_id="bed_1", object_type="bed", name="Metal bed left", position="left foreground", bounds_norm=[0.0, 0.45, 0.38, 0.90], confidence="high", is_permanent=False),
            DetectedElement(element_id="bed_2", object_type="bed", name="Metal bed center", position="center mid-ground", bounds_norm=[0.36, 0.48, 0.74, 0.92], confidence="high", is_permanent=False),
            DetectedElement(element_id="wardrobe_1", object_type="wardrobe", name="Back corner wardrobe", position="back corner", bounds_norm=[0.52, 0.25, 0.70, 0.65], confidence="high", is_permanent=False),
            DetectedElement(element_id="wardrobe_2", object_type="wardrobe", name="Right wall wardrobe", position="right wall", bounds_norm=[0.74, 0.18, 0.99, 0.85], confidence="high", is_permanent=False),
            DetectedElement(element_id="nightstand_1", object_type="nightstand", name="Nightstand", position="between beds", bounds_norm=[0.24, 0.50, 0.36, 0.72], confidence="high", is_permanent=False),
        ],
    )
    counts = compute_furniture_counts(src)
    assert counts == {"bed": 2, "wardrobe": 2, "nightstand": 1}

    prompt = img_gen_module.build_redesign_prompt(
        ImageGenerationRequest(
            image_id="img1",
            design_style="Modern",
            room_type="bedroom",
            budget_inr=60000,
            room_analysis=src,
        )
    )
    assert "FURNITURE COUNT & POSITION LOCK" in prompt
    assert "2 bed(s)" in prompt
    assert "2 wardrobe(s)" in prompt
    assert "wardrobe_1: Back corner wardrobe" in prompt
    assert "wardrobe_2: Right wall wardrobe" in prompt
    assert "NO furniture removals, merges, or consolidations are approved" in prompt

    # Approved removal passes through explicitly
    prompt_rm = img_gen_module.build_redesign_prompt(
        ImageGenerationRequest(
            image_id="img1",
            design_style="Modern",
            room_type="bedroom",
            budget_inr=20000,
            room_analysis=src,
            allowed_removals=["wardrobe"],
        )
    )
    assert "explicitly approved removals are allowed: wardrobe" in prompt_rm

    # Exact match -> preserved
    res_ok = compare_furniture_inventory(src, src)
    assert res_ok.available is True
    assert res_ok.status == "preserved"
    assert res_ok.missing_items == []
    assert res_ok.displaced_items == []

    # Merged beds + missing wardrobe + displaced nightstand -> drift_detected
    drifted = RoomAnalysisResult(
        room_type_estimate="bedroom",
        overall_summary="Merged bed, 1 wardrobe removed.",
        furniture=[
            DetectedElement(element_id="bed_1", object_type="bed", name="Centered bed", bounds_norm=[0.30, 0.45, 0.75, 0.90], confidence="high"),
            DetectedElement(element_id="wardrobe_1", object_type="wardrobe", name="Right wardrobe", bounds_norm=[0.74, 0.18, 0.99, 0.85], confidence="high"),
            DetectedElement(element_id="nightstand_1", object_type="nightstand", name="Moved nightstand", bounds_norm=[0.70, 0.50, 0.82, 0.72], confidence="high"),
        ],
    )
    res_drift = compare_furniture_inventory(src, drifted)
    assert res_drift.status == "drift_detected"
    assert any("bed: 2 -> 1" in m for m in res_drift.missing_items)
    assert any("wardrobe: 2 -> 1" in m for m in res_drift.missing_items)
    assert len(res_drift.displaced_items) >= 1

    # Explicitly allowing wardrobe removal suppresses wardrobe as an unapproved missing item
    res_allowed = compare_furniture_inventory(src, drifted, allowed_removals=["wardrobe"])
    assert not any("wardrobe" in m for m in res_allowed.missing_items)
    assert any("bed: 2 -> 1" in m for m in res_allowed.missing_items)

    # Missing generated inventory -> unavailable (never fabricated)
    res_unavail = compare_furniture_inventory(src, None)
    assert res_unavail.available is False
    assert res_unavail.status == "unavailable"



