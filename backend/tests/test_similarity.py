"""CLIP + FAISS similarity search tests (real FAISS index with deterministic mock embedder)."""

import json
from pathlib import Path

import numpy as np
from PIL import Image

from app.services.faiss_service import FAISSService


class _DeterministicColorEmbedder:
    """Fast deterministic embedder returning normalized RGB mean vectors for FAISS tests."""

    model_name = "mock-clip-test-embedder"

    def embed_image(self, image_path: Path) -> np.ndarray:
        with Image.open(image_path) as img:
            arr = np.asarray(img.convert("RGB"), dtype=np.float32)
        mean_rgb = arr.mean(axis=(0, 1))
        vec = np.concatenate([mean_rgb, np.array([1.0], dtype=np.float32)])
        vec = vec / np.linalg.norm(vec)
        return vec.astype(np.float32)


def _write_image(path: Path, rgb: tuple[int, int, int]) -> None:
    Image.new("RGB", (32, 32), color=rgb).save(path, format="PNG")


def test_similarity_search_empty_reference_dir(client, auth_headers, monkeypatch):
    service = FAISSService(embedder=_DeterministicColorEmbedder())
    monkeypatch.setattr("app.routes.similarity.faiss_service", service)

    buf_path = Path("room.png")
    img = Image.new("RGB", (32, 32), color=(200, 100, 50))
    import io

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    up = client.post(
        "/api/uploads/room-image",
        files={"file": (buf_path.name, buf.getvalue(), "image/png")},
        headers=auth_headers,
    )
    image_id = up.json()["image_id"]

    resp = client.post(
        "/api/similarity/search",
        json={"image_id": image_id, "top_k": 3},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_indexed"] == 0
    assert body["results"] == []
    assert "No reference images" in body["message"]


def test_similarity_reindex_and_faiss_ranking_with_filters(
    client,
    auth_headers,
    isolated_env,
    monkeypatch,
):
    ref_dir = isolated_env["ref_dir"]
    meta_file = isolated_env["meta_file"]

    _write_image(ref_dir / "warm_living.png", (230, 80, 40))
    _write_image(ref_dir / "cool_bedroom.png", (40, 80, 230))
    _write_image(ref_dir / "green_office.png", (40, 210, 60))
    meta_file.write_text(
        json.dumps(
            {
                "items": {
                    "warm_living.png": {
                        "id": "ref-warm",
                        "title": "Warm Terracotta Living Room",
                        "style": "Bohemian",
                        "room_type": "living room",
                        "colors": ["terracotta", "cream"],
                    },
                    "cool_bedroom.png": {
                        "id": "ref-cool",
                        "title": "Cool Coastal Bedroom",
                        "style": "Coastal",
                        "room_type": "bedroom",
                        "colors": ["blue", "white"],
                    },
                    "green_office.png": {
                        "id": "ref-green",
                        "title": "Biophilic Home Office",
                        "style": "Modern",
                        "room_type": "office",
                        "colors": ["green", "oak"],
                    },
                }
            }
        ),
        encoding="utf-8",
    )

    service = FAISSService(embedder=_DeterministicColorEmbedder())
    monkeypatch.setattr("app.routes.similarity.faiss_service", service)

    reindex_resp = client.post("/api/similarity/reindex", headers=auth_headers)
    assert reindex_resp.status_code == 200
    assert reindex_resp.json()["total_indexed"] == 3

    # Upload query image closest to warm_living.png
    import io

    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(225, 78, 42)).save(buf, format="PNG")
    up = client.post(
        "/api/uploads/room-image",
        files={"file": ("query.png", buf.getvalue(), "image/png")},
        headers=auth_headers,
    )
    image_id = up.json()["image_id"]

    search_resp = client.post(
        "/api/similarity/search",
        json={"image_id": image_id, "top_k": 3},
        headers=auth_headers,
    )
    assert search_resp.status_code == 200
    results = search_resp.json()["results"]
    assert len(results) == 3
    assert results[0]["reference_id"] == "ref-warm"
    assert results[0]["similarity_score"] > results[1]["similarity_score"]

    # Style filter
    filtered = client.post(
        "/api/similarity/search",
        json={"image_id": image_id, "top_k": 3, "style_filter": "Coastal"},
        headers=auth_headers,
    )
    assert filtered.status_code == 200
    assert len(filtered.json()["results"]) == 1
    assert filtered.json()["results"][0]["reference_id"] == "ref-cool"
    assert filtered.json()["results"][0]["room_category"] == "Bedroom"
    assert filtered.json()["results"][0]["faiss_index_id"] is not None


def test_similarity_error_handling_auth_invalid_missing_and_ownership(
    client,
    auth_headers,
    second_user_headers,
):
    # Missing auth
    assert client.post("/api/similarity/search", json={"image_id": "abc"}).status_code == 401

    # Invalid ObjectId format
    r_bad = client.post("/api/similarity/search", json={"image_id": "not-an-id"}, headers=auth_headers)
    assert r_bad.status_code == 400
    assert r_bad.json()["error"]["code"] == "INVALID_ID"

    # Non-existent valid ObjectId
    r_miss = client.post(
        "/api/similarity/search",
        json={"image_id": "000000000000000000000000"},
        headers=auth_headers,
    )
    assert r_miss.status_code == 404
    assert r_miss.json()["error"]["code"] == "IMAGE_NOT_FOUND"

    # Cross-user ownership denial
    import io

    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=(100, 120, 140)).save(buf, format="PNG")
    up = client.post(
        "/api/uploads/room-image",
        files={"file": ("private.png", buf.getvalue(), "image/png")},
        headers=auth_headers,
    )
    image_id = up.json()["image_id"]
    r_forbid = client.post(
        "/api/similarity/search",
        json={"image_id": image_id},
        headers=second_user_headers,
    )
    assert r_forbid.status_code == 403
    assert r_forbid.json()["error"]["code"] == "FORBIDDEN_IMAGE"
