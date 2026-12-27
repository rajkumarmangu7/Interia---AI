"""Tests for automatic canonical room detection, confidence confirmation, and authoritative room locks."""

import base64
import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx

from app.config.settings import get_settings
from app.database.mongodb import get_uploads_collection
from app.schemas.analysis_schema import classify_canonical_room_type
from app.schemas.budget_schema import RoomDimensions
from app.schemas.image_generation_schema import ImageGenerationRequest
from app.services import groq_vision_service as vision_module
from app.services import image_generation_service as img_gen_module
from app.services.cost_estimation_service import estimate_renovation_budget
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


def test_canonical_room_classifier_supports_all_8_categories_and_never_guesses():
    assert classify_canonical_room_type("Bedroom") == ("bedroom", True)
    assert classify_canonical_room_type("Historic dormitory") == ("bedroom", True)
    assert classify_canonical_room_type("Indian Kitchen") == ("kitchen", True)
    assert classify_canonical_room_type("Parlor or sitting room") == ("living room", True)
    assert classify_canonical_room_type("Dining area") == ("dining room", True)
    assert classify_canonical_room_type("Master bathroom / washroom") == ("bathroom", True)
    assert classify_canonical_room_type("Study room") == ("study room", True)
    assert classify_canonical_room_type("Home office") == ("office", True)
    assert classify_canonical_room_type("other") == ("other", False)
    assert classify_canonical_room_type("uncertain") == ("unknown", False)
    assert classify_canonical_room_type("") == ("unknown", False)
    assert classify_canonical_room_type("mystery space") == ("unknown", False)


def test_room_specific_cost_packages_and_prompts_have_no_cross_room_leakage():
    dims = RoomDimensions(length=10, width=8, height=9, unit="ft")
    for rtype, expected_word, forbidden_word in (
        ("kitchen", "cabinet", "bed frame"),
        ("bedroom", "bed", "gas hob"),
        ("living room", "sofa", "gas hob"),
        ("dining room", "dining", "bed frame"),
        ("bathroom", "vanity", "bed frame"),
        ("study room", "desk", "bed frame"),
        ("office", "desk", "bed frame"),
    ):
        ev = estimate_renovation_budget(rtype, dims, 60000, use_remaining_budget=True)
        furn_text = " ".join(i.item.lower() for i in ev.item_breakdown if i.category == "furniture")
        assert expected_word in furn_text, f"{rtype}: expected '{expected_word}' in '{furn_text}'"
        prompt = img_gen_module.build_redesign_prompt(
            ImageGenerationRequest(
                image_id="r1",
                design_style="Modern",
                room_type=rtype,
                dimensions=dims,
                budget_inr=60000,
                budget_evaluation=ev,
            )
        )
        body = prompt.split("Avoid:", 1)[0].lower()
        assert forbidden_word not in body, f"{rtype} leaked '{forbidden_word}' in positive prompt!"


def test_vision_persists_room_identity_and_image_gen_overrides_wrong_manual_room_type(
    client, auth_headers, test_db, monkeypatch
):
    monkeypatch.setenv("IMAGE_GEN_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "0123456789abcdef0123456789abcdef")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf_secret_test")
    get_settings.cache_clear()

    # 1. Upload image
    up = client.post(
        "/api/uploads/room-image",
        files={"file": ("kitchen.png", make_test_image_bytes("PNG", size=(640, 480)), "image/png")},
        headers=auth_headers,
    )
    assert up.status_code == 201
    image_id = up.json()["image_id"]

    # 2. Mock Vision detecting KITCHEN with 0.94 confidence
    fake_vision = {
        "room_type_estimate": "Compact Indian kitchen",
        "room_type_canonical": "kitchen",
        "room_type_confidence": 0.94,
        "room_purpose_summary": "cooking and food preparation",
        "overall_summary": "Compact L-shaped kitchen with window.",
        "walls": [{"element_id": "wall_1", "name": "back wall", "confidence": "high", "is_permanent": True}],
        "windows": [{"element_id": "win_1", "name": "rear window", "confidence": "high", "is_permanent": True}],
        "ceiling": [{"element_id": "ceil_1", "name": "flat ceiling", "confidence": "high", "is_permanent": True}],
        "camera_viewpoint": "eye-level doorway view",
        "furniture": [{"element_id": "cab_1", "name": "base cabinet", "confidence": "high", "is_permanent": True}],
    }
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(fake_vision)))]
    )
    v_svc = vision_module.GroqVisionService()
    monkeypatch.setattr(v_svc, "_get_client", lambda: mock_client)
    monkeypatch.setattr("app.routes.room_analysis.groq_vision_service", v_svc)

    a_resp = client.post("/api/analysis/room", json={"image_id": image_id}, headers=auth_headers)
    assert a_resp.status_code == 200, a_resp.text
    a_body = a_resp.json()["analysis"]
    assert a_body["room_type_canonical"] == "kitchen"
    assert a_body["room_type_confidence"] == 0.94
    assert a_body["needs_room_confirmation"] is False

    # Persisted on uploaded_images doc!
    stored = get_uploads_collection(test_db).find_one({"stored_filename": up.json()["stored_filename"]})
    assert stored["detected_room_type"] == "kitchen"
    assert stored["room_type_confidence"] == 0.94

    # 3. Call /api/design/generate-image with WRONG manual room_type="bedroom" and NO room_analysis
    gen_png = make_test_image_bytes("PNG", size=(640, 448), color=(180, 180, 175))
    fake_cf = httpx.Response(
        status_code=200,
        headers={"content-type": "application/json"},
        json={"success": True, "errors": [], "result": {"image": base64.b64encode(gen_png).decode("ascii")}},
    )
    captured = {}
    monkeypatch.setattr(
        img_gen_module.httpx,
        "AsyncClient",
        lambda timeout=None: _MockAsyncClient(fake_cf, captured),
    )

    g_resp = client.post(
        "/api/design/generate-image",
        json={
            "image_id": image_id,
            "design_style": "Modern",
            "room_type": "bedroom",  # Deliberately WRONG manual value!
            "dimensions": {"length": 10, "width": 8, "height": 9, "unit": "ft"},
            "budget_inr": 60000,
        },
        headers=auth_headers,
    )
    assert g_resp.status_code == 201, g_resp.text
    g_body = g_resp.json()
    # Authoritative Vision identity overrides wrong manual "bedroom" -> "kitchen"!
    assert g_body["detected_room_type"] == "kitchen"
    assert g_body["room_type_confidence"] == 0.94
    assert g_body["budget_tier"] == "mid_range"
    assert "EXACT uploaded kitchen" in g_body["prompt_used"]
    assert "two-tone modular kitchen cabinetry" in g_body["prompt_used"].lower()
