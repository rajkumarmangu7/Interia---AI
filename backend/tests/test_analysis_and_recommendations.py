"""Groq Vision and Groq LLM tests (mocked external API calls)."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.config.settings import get_settings
from app.services import groq_llm_service as llm_module
from app.services import groq_vision_service as vision_module
from tests.conftest import make_test_image_bytes


def _mock_groq_completion(json_payload: dict):
    message = SimpleNamespace(content=json.dumps(json_payload))
    choice = SimpleNamespace(message=message)
    return SimpleNamespace(choices=[choice])


def _upload_sample_image(client, headers) -> str:
    resp = client.post(
        "/api/uploads/room-image",
        files={"file": ("living.jpg", make_test_image_bytes("JPEG"), "image/jpeg")},
        headers=headers,
    )
    assert resp.status_code == 201
    return resp.json()["image_id"]


def test_room_analysis_returns_503_when_groq_key_missing(client, auth_headers):
    image_id = _upload_sample_image(client, auth_headers)
    resp = client.post("/api/analysis/room", json={"image_id": image_id}, headers=auth_headers)
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "GROQ_API_KEY_MISSING"


def test_room_analysis_mocked_success(client, auth_headers, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_fake_key")
    get_settings.cache_clear()

    fake_analysis = {
        "room_type_estimate": "living room",
        "overall_summary": "Bright living room with neutral walls and sofa.",
        "furniture": [
            {
                "name": "sofa",
                "description": "Three-seater fabric sofa",
                "color": "beige",
                "material": "fabric",
                "condition": "good",
                "confidence": "high",
            }
        ],
        "flooring": [{"name": "wood floor", "confidence": "medium"}],
        "walls": [{"name": "painted wall", "color": "off-white", "confidence": "high"}],
        "doors": [],
        "windows": [{"name": "large window", "confidence": "high"}],
        "lighting": [{"name": "ceiling light", "confidence": "uncertain"}],
        "decorations": [],
        "color_palette_observed": ["beige", "off-white"],
        "space_and_layout_notes": "Open floor area in front of sofa.",
        "improvement_areas": ["Add layered warm lighting", "Introduce wall art"],
        "uncertainties": ["Exact ceiling fixture type is unclear"],
    }

    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = _mock_groq_completion(fake_analysis)
    service = vision_module.GroqVisionService()
    monkeypatch.setattr(service, "_get_client", lambda: mock_client)
    monkeypatch.setattr("app.routes.room_analysis.groq_vision_service", service)

    image_id = _upload_sample_image(client, auth_headers)
    resp = client.post("/api/analysis/room", json={"image_id": image_id}, headers=auth_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["analysis"]["room_type_estimate"] == "living room"
    assert len(body["analysis"]["uncertainties"]) == 1
    assert "gsk_test_fake_key" not in resp.text


def test_room_analysis_handles_invalid_json_response(client, auth_headers, monkeypatch):
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="not valid json"))]
    )
    service = vision_module.GroqVisionService()
    monkeypatch.setattr(service, "_get_client", lambda: mock_client)
    monkeypatch.setattr("app.routes.room_analysis.groq_vision_service", service)

    image_id = _upload_sample_image(client, auth_headers)
    resp = client.post("/api/analysis/room", json={"image_id": image_id}, headers=auth_headers)
    assert resp.status_code == 502
    assert resp.json()["error"]["code"] == "GROQ_INVALID_RESPONSE"


def test_recommendations_returns_503_when_groq_key_missing(client, auth_headers):
    resp = client.post(
        "/api/design/recommendations",
        json={
            "room_type": "living room",
            "design_style": "Scandinavian",
            "budget": "$2,000",
        },
        headers=auth_headers,
    )
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "GROQ_API_KEY_MISSING"


def test_recommendations_mocked_success(client, auth_headers, monkeypatch):
    fake_recommendations = {
        "design_concept_summary": "Calm Scandinavian palette with warm wood accents.",
        "wall_colours": [
            {
                "role": "primary",
                "color_name": "Warm Alabaster",
                "hex_code": "#F2EDE4",
                "finish": "matte",
                "rationale": "Maximizes daylight bounce.",
            }
        ],
        "furniture": [
            {
                "item": "Low-profile oak coffee table",
                "suggestion": "Rounded rectangular oak coffee table",
                "placement_or_details": "Centered 18 inches from sofa",
                "estimated_budget_note": "$200-$350",
            }
        ],
        "furniture_placement": ["Anchor seating area on a large area rug."],
        "lighting": [{"item": "Arc floor lamp", "suggestion": "Warm 2700K brass floor lamp"}],
        "curtains": [{"item": "Sheer linen panels", "suggestion": "Floor-to-ceiling off-white linen"}],
        "flooring": [{"item": "Woven wool rug", "suggestion": "8x10 neutral textured rug"}],
        "decorations": [{"item": "Framed botanical prints", "suggestion": "Set of two minimalist frames"}],
        "space_utilization": ["Use floating shelves above the media wall."],
        "budget_breakdown_notes": "Allocates ~45% to seating/rug, ~20% lighting, ~35% paint/decor.",
    }

    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = _mock_groq_completion(fake_recommendations)
    service = llm_module.GroqLLMService()
    monkeypatch.setattr(service, "_get_client", lambda: mock_client)
    monkeypatch.setattr("app.routes.recommendations.groq_llm_service", service)

    resp = client.post(
        "/api/design/recommendations",
        json={
            "room_type": "living room",
            "dimensions": {"length": 16, "width": 12, "height": 9, "unit": "ft"},
            "design_style": "Scandinavian",
            "preferred_colours": ["warm white", "sage green"],
            "furniture_preferences": ["oak wood", "linen sofa"],
            "budget": "$2,000",
            "additional_instructions": "Keep it pet-friendly.",
        },
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["recommendations"]["wall_colours"][0]["color_name"] == "Warm Alabaster"
    assert len(body["recommendations"]["curtains"]) == 1
    assert len(body["recommendations"]["space_utilization"]) == 1


def test_recommendations_validation_error(client, auth_headers):
    resp = client.post(
        "/api/design/recommendations",
        json={"room_type": "living room"},  # Missing required design_style and budget
        headers=auth_headers,
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_settings_normalizes_duplicate_groq_model_prefix(monkeypatch):
    monkeypatch.setenv("GROQ_VISION_MODEL", "GROQ_VISION_MODEL=qwen/qwen3.8-27b")
    monkeypatch.setenv("GROQ_LLM_MODEL", "groq_llm_model=openai/gpt-oss-120b")
    monkeypatch.setenv("GROQ_API_KEY", "GROQ_API_KEY=gsk_test_value  ")
    get_settings.cache_clear()
    cfg = get_settings()
    assert cfg.groq_vision_model == "qwen/qwen3.8-27b"
    assert cfg.groq_llm_model == "openai/gpt-oss-120b"
    assert cfg.groq_api_key == "gsk_test_value"


def test_room_analysis_reuses_cache_and_respects_force_refresh(client, auth_headers, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_fake_key")
    get_settings.cache_clear()

    fake_analysis = {
        "room_type_estimate": "bedroom",
        "room_type_canonical": "bedroom",
        "room_type_confidence": 0.91,
        "walls": [{"name": "painted wall", "confidence": "high"}],
        "windows": [],
        "doors": [],
        "furniture": [{"name": "bed", "confidence": "high"}],
    }
    mock_client = MagicMock()
    mock_client.chat.completions.create.return_value = _mock_groq_completion(fake_analysis)
    service = vision_module.GroqVisionService()
    monkeypatch.setattr(service, "_get_client", lambda: mock_client)
    monkeypatch.setattr("app.routes.room_analysis.groq_vision_service", service)

    image_id = _upload_sample_image(client, auth_headers)

    first = client.post("/api/analysis/room", json={"image_id": image_id}, headers=auth_headers)
    assert first.status_code == 200, first.text
    assert first.json()["cache_hit"] is False
    assert mock_client.chat.completions.create.call_count == 1

    # Second call with no new context must reuse cached room_analysis without calling Groq again
    second = client.post("/api/analysis/room", json={"image_id": image_id}, headers=auth_headers)
    assert second.status_code == 200, second.text
    assert second.json()["cache_hit"] is True
    assert second.json()["analysis"]["room_type_canonical"] == "bedroom"
    assert mock_client.chat.completions.create.call_count == 1

    # force_refresh=True bypasses the cache
    third = client.post(
        "/api/analysis/room",
        json={"image_id": image_id, "force_refresh": True},
        headers=auth_headers,
    )
    assert third.status_code == 200, third.text
    assert third.json()["cache_hit"] is False
    assert mock_client.chat.completions.create.call_count == 2


def test_image_file_to_data_url_resizes_large_image(tmp_path):
    import base64
    import io
    from PIL import Image
    from app.utils.file_handler import image_file_to_data_url

    img_path = tmp_path / "large.png"
    Image.new("RGB", (2400, 1800), (140, 150, 160)).save(img_path, format="PNG")
    data_url = image_file_to_data_url(img_path, mime_type="image/png", max_dimension=1024, quality=80)
    assert data_url.startswith("data:image/jpeg;base64,")
    raw = base64.b64decode(data_url.split(",", 1)[1])
    with Image.open(io.BytesIO(raw)) as out:
        assert max(out.size) <= 1024
        assert out.size == (1024, 768)


def test_groq_vision_rate_limit_cooldown_and_brief_retry(tmp_path, monkeypatch):
    import httpx
    import pytest
    from groq import RateLimitError
    from app.utils.exceptions import ExternalServiceError

    monkeypatch.setenv("GROQ_API_KEY", "gsk_fake_key")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    img_path = tmp_path / "room.jpg"
    img_path.write_bytes(make_test_image_bytes("JPEG"))

    # Case 1: Long retry-after triggers cooldown and reports retry_after_seconds
    long_resp = httpx.Response(
        status_code=429,
        headers={"retry-after": "28"},
        request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions"),
        json={"error": {"message": "Rate limit reached. Please try again in 28s.", "code": "rate_limit_exceeded"}},
    )
    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = RateLimitError(
        message="Rate limit reached. Please try again in 28s.",
        response=long_resp,
        body={"error": {"message": "Rate limit reached. Please try again in 28s.", "code": "rate_limit_exceeded"}},
    )
    svc = vision_module.GroqVisionService()
    monkeypatch.setattr(svc, "_get_client", lambda: mock_client)

    with pytest.raises(ExternalServiceError) as exc_info:
        svc.analyze_room_image(img_path, mime_type="image/jpeg")
    assert exc_info.value.status_code == 429
    assert exc_info.value.error_code == "GROQ_RATE_LIMITED"
    assert exc_info.value.details["retry_after_seconds"] >= 20
    assert mock_client.chat.completions.create.call_count == 1

    # During cooldown, skip_on_rate_limit=True fails fast without calling Groq again
    with pytest.raises(ExternalServiceError) as exc_info2:
        svc.analyze_room_image(img_path, mime_type="image/jpeg", allow_stage2=False, skip_on_rate_limit=True)
    assert exc_info2.value.status_code == 429
    assert mock_client.chat.completions.create.call_count == 1

    # Case 2: Brief retry-after (<= 5s) retries once and succeeds
    short_resp = httpx.Response(
        status_code=429,
        request=httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions"),
        json={"error": {"message": "Please try again in 1.2s", "code": "rate_limit_exceeded"}},
    )
    ok_payload = {
        "room_type_estimate": "kitchen",
        "room_type_canonical": "kitchen",
        "room_type_confidence": 0.9,
        "walls": [{"name": "wall", "confidence": "high"}],
        "windows": [],
        "furniture": [{"name": "cabinet", "confidence": "high"}],
    }
    monkeypatch.setattr(vision_module.time, "sleep", lambda _secs: None)
    mock_client2 = MagicMock()
    mock_client2.chat.completions.create.side_effect = [
        RateLimitError(
            message="Please try again in 1.2s",
            response=short_resp,
            body={"error": {"message": "Please try again in 1.2s", "code": "rate_limit_exceeded"}},
        ),
        _mock_groq_completion(ok_payload),
    ]
    svc2 = vision_module.GroqVisionService()
    monkeypatch.setattr(svc2, "_get_client", lambda: mock_client2)
    analysis, _ = svc2.analyze_room_image(img_path, mime_type="image/jpeg", allow_stage2=False)
    assert analysis.room_type_canonical == "kitchen"
    assert mock_client2.chat.completions.create.call_count == 2
