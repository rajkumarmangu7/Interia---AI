"""Cloudflare Workers AI free-tier image-to-image generation tests (no live calls, never returns fake images)."""

import base64
from pathlib import Path

import httpx
from PIL import Image

from app.config.settings import get_settings
from app.services import image_generation_service as img_gen_module
from tests.conftest import make_test_image_bytes


def _upload_image(client, headers, size=(64, 64)) -> str:
    resp = client.post(
        "/api/uploads/room-image",
        files={"file": ("room.png", make_test_image_bytes("PNG", size=size), "image/png")},
        headers=headers,
    )
    assert resp.status_code == 201
    return resp.json()["image_id"]


def test_image_gen_status_unconfigured_cloudflare(client, auth_headers):
    resp = client.get("/api/design/generate-image/status", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["provider"] == "cloudflare"
    assert body["configured"] is False
    assert "CLOUDFLARE_ACCOUNT_ID" in body["required_env_vars"]
    assert "CLOUDFLARE_API_TOKEN" in body["required_env_vars"]


def test_generate_image_returns_503_without_credentials(client, auth_headers):
    image_id = _upload_image(client, auth_headers)
    resp = client.post(
        "/api/design/generate-image",
        json={"image_id": image_id, "design_style": "Minimalist", "room_type": "bedroom"},
        headers=auth_headers,
    )
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "IMAGE_GEN_NOT_CONFIGURED"


def test_stability_provider_is_disabled_without_fallback(client, auth_headers, monkeypatch):
    monkeypatch.setenv("IMAGE_GEN_PROVIDER", "stability")
    get_settings.cache_clear()

    status_resp = client.get("/api/design/generate-image/status", headers=auth_headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["configured"] is False
    assert "disabled" in status_resp.json()["message"].lower()

    image_id = _upload_image(client, auth_headers)
    gen_resp = client.post(
        "/api/design/generate-image",
        json={"image_id": image_id, "design_style": "Modern", "room_type": "living room"},
        headers=auth_headers,
    )
    assert gen_resp.status_code == 503
    assert gen_resp.json()["error"]["code"] == "IMAGE_GEN_NOT_CONFIGURED"


FAKE_CF_ACCOUNT_ID = "0123456789abcdef0123456789abcdef"


def test_deprecated_sd_v15_model_is_rejected(client, auth_headers, monkeypatch):
    monkeypatch.setenv("IMAGE_GEN_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", FAKE_CF_ACCOUNT_ID)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "fake-cf-token")
    monkeypatch.setenv("CLOUDFLARE_IMG2IMG_MODEL", "@cf/runwayml/stable-diffusion-v1-5-img2img")
    get_settings.cache_clear()

    status_resp = client.get("/api/design/generate-image/status", headers=auth_headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["configured"] is False
    assert "deprecated" in status_resp.json()["message"].lower()


def test_malformed_cloudflare_account_id_rejected(client, auth_headers, monkeypatch):
    monkeypatch.setenv("IMAGE_GEN_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "z0123456789abcdef0123456789abcdef")  # 33 chars
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "fake-cf-token")
    get_settings.cache_clear()

    status_resp = client.get("/api/design/generate-image/status", headers=auth_headers)
    assert status_resp.status_code == 200
    assert status_resp.json()["configured"] is False
    assert "32-character hexadecimal" in status_resp.json()["message"]


def test_prepare_cloudflare_input_image_resizes_to_max_512(tmp_path: Path):
    src = tmp_path / "large_room.jpg"
    Image.new("RGB", (1024, 768), color=(200, 180, 160)).save(src, format="JPEG")
    raw_bytes, filename, mime, w, h = img_gen_module.prepare_cloudflare_input_image(src)
    assert filename == "input_image_0.png"
    assert mime == "image/png"
    assert max(w, h) <= 512
    assert len(raw_bytes) > 0
    # Original file untouched
    with Image.open(src) as orig:
        assert orig.size == (1024, 768)


class _MockAsyncClient:
    """Minimal httpx.AsyncClient substitute for deterministic Cloudflare API tests."""

    def __init__(self, response: httpx.Response, captured: dict):
        self._response = response
        self._captured = captured

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, headers=None, data=None, files=None):
        self._captured["url"] = url
        self._captured["headers"] = headers
        self._captured["data"] = data
        self._captured["files"] = files
        return self._response


def test_generate_image_mocked_cloudflare_flux2_success(client, auth_headers, monkeypatch):
    monkeypatch.setenv("IMAGE_GEN_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", FAKE_CF_ACCOUNT_ID)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf_test_secret_token")
    monkeypatch.setenv("CLOUDFLARE_IMG2IMG_MODEL", "@cf/black-forest-labs/flux-2-klein-4b")
    get_settings.cache_clear()

    generated_png = make_test_image_bytes("PNG", color=(100, 180, 120), size=(64, 64))
    fake_response = httpx.Response(
        status_code=200,
        headers={"content-type": "application/json"},
        json={"success": True, "errors": [], "result": {"image": base64.b64encode(generated_png).decode("ascii")}},
    )
    captured = {}
    monkeypatch.setattr(
        img_gen_module.httpx,
        "AsyncClient",
        lambda timeout=None: _MockAsyncClient(fake_response, captured),
    )

    image_id = _upload_image(client, auth_headers, size=(800, 600))
    resp = client.post(
        "/api/design/generate-image",
        json={
            "image_id": image_id,
            "design_style": "Japandi",
            "room_type": "living room",
            "preferred_colours": ["warm oak", "cream"],
            "strength": 0.6,
        },
        headers=auth_headers,
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["provider"] == "cloudflare"
    assert body["relative_path"].startswith("uploads/generated/gen_")
    assert body["generated_image_url"].startswith("http://localhost:8000/media/uploads/generated/")
    assert "cf_test_secret_token" not in resp.text
    assert FAKE_CF_ACCOUNT_ID not in resp.text
    assert "/ai/run/@cf/black-forest-labs/flux-2-klein-4b" in captured["url"]
    assert "input_image_0" in captured["files"]


def test_cloudflare_free_limit_4006_stops_without_fallback(client, auth_headers, monkeypatch):
    monkeypatch.setenv("IMAGE_GEN_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", FAKE_CF_ACCOUNT_ID)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf_test_secret_token")
    get_settings.cache_clear()

    fake_response = httpx.Response(
        status_code=429,
        headers={"content-type": "application/json"},
        json={
            "success": False,
            "errors": [{"code": 4006, "message": "You have used up your daily free allocation of 10,000 neurons."}],
        },
    )
    monkeypatch.setattr(
        img_gen_module.httpx,
        "AsyncClient",
        lambda timeout=None: _MockAsyncClient(fake_response, {}),
    )

    image_id = _upload_image(client, auth_headers)
    resp = client.post(
        "/api/design/generate-image",
        json={"image_id": image_id, "design_style": "Modern", "room_type": "bedroom"},
        headers=auth_headers,
    )
    assert resp.status_code == 429
    assert resp.json()["error"]["code"] == "CLOUDFLARE_FREE_LIMIT_EXCEEDED"
    assert "cf_test_secret_token" not in resp.text


def test_cloudflare_deprecated_model_410_handled(client, auth_headers, monkeypatch):
    monkeypatch.setenv("IMAGE_GEN_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", FAKE_CF_ACCOUNT_ID)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf_test_secret_token")
    get_settings.cache_clear()

    fake_response = httpx.Response(
        status_code=410,
        headers={"content-type": "application/json"},
        json={"success": False, "errors": [{"code": 5028, "message": "Model has been deprecated."}]},
    )
    monkeypatch.setattr(
        img_gen_module.httpx,
        "AsyncClient",
        lambda timeout=None: _MockAsyncClient(fake_response, {}),
    )

    image_id = _upload_image(client, auth_headers)
    resp = client.post(
        "/api/design/generate-image",
        json={"image_id": image_id, "design_style": "Modern", "room_type": "bedroom"},
        headers=auth_headers,
    )
    assert resp.status_code == 502
    assert resp.json()["error"]["code"] == "CLOUDFLARE_MODEL_DEPRECATED"


def test_cloudflare_auth_failure_handled(client, auth_headers, monkeypatch):
    monkeypatch.setenv("IMAGE_GEN_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", FAKE_CF_ACCOUNT_ID)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf_bad_token")
    get_settings.cache_clear()

    fake_response = httpx.Response(
        status_code=401,
        headers={"content-type": "application/json"},
        json={"success": False, "errors": [{"code": 10000, "message": "Authentication error"}]},
    )
    monkeypatch.setattr(
        img_gen_module.httpx,
        "AsyncClient",
        lambda timeout=None: _MockAsyncClient(fake_response, {}),
    )

    image_id = _upload_image(client, auth_headers)
    resp = client.post(
        "/api/design/generate-image",
        json={"image_id": image_id, "design_style": "Modern", "room_type": "bedroom"},
        headers=auth_headers,
    )
    assert resp.status_code == 502
    assert resp.json()["error"]["code"] == "CLOUDFLARE_AUTH_FAILED"
    assert "cf_bad_token" not in resp.text


def test_identical_redesign_request_returns_cached_image(client, auth_headers, monkeypatch):
    monkeypatch.setenv("IMAGE_GEN_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", FAKE_CF_ACCOUNT_ID)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf_secret_test")
    get_settings.cache_clear()

    calls = {"count": 0}

    def _make_client(timeout=None):
        calls["count"] += 1
        png = make_test_image_bytes("PNG", size=(512, 512), color=(100 + calls["count"] * 20, 120, 140))
        resp = httpx.Response(
            status_code=200,
            headers={"content-type": "application/json"},
            json={"success": True, "errors": [], "result": {"image": base64.b64encode(png).decode("ascii")}},
        )
        return _MockAsyncClient(resp, {})

    monkeypatch.setattr(img_gen_module.httpx, "AsyncClient", _make_client)

    image_id = _upload_image(client, auth_headers)
    req_body = {
        "image_id": image_id,
        "design_style": "Modern",
        "room_type": "bedroom",
        "dimensions": {"length": 12, "width": 10, "height": 9, "unit": "ft"},
        "budget_inr": 60000,
    }

    r1 = client.post("/api/design/generate-image", json=req_body, headers=auth_headers)
    assert r1.status_code == 201, r1.text
    b1 = r1.json()
    assert b1["cache_hit"] is False
    assert calls["count"] == 1

    # 2nd click with IDENTICAL inputs -> exact same image, Cloudflare NOT called again!
    r2 = client.post("/api/design/generate-image", json=req_body, headers=auth_headers)
    assert r2.status_code == 201, r2.text
    b2 = r2.json()
    assert b2["cache_hit"] is True
    assert b2["generated_filename"] == b1["generated_filename"]
    assert b2["generated_image_url"] == b1["generated_image_url"]
    assert calls["count"] == 1

    # Changing budget OR setting force_regenerate=True -> generates fresh image
    r3 = client.post("/api/design/generate-image", json={**req_body, "budget_inr": 100000}, headers=auth_headers)
    assert r3.status_code == 201, r3.text
    assert r3.json()["cache_hit"] is False
    assert r3.json()["generated_filename"] != b1["generated_filename"]
    assert calls["count"] == 2

    r4 = client.post("/api/design/generate-image", json={**req_body, "force_regenerate": True}, headers=auth_headers)
    assert r4.status_code == 201, r4.text
    assert r4.json()["cache_hit"] is False
    assert r4.json()["generated_filename"] != b1["generated_filename"]
    assert calls["count"] == 3

