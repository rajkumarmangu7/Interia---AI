"""Room image upload validation, storage, and ownership tests."""

from tests.conftest import make_test_image_bytes


def test_upload_valid_png_jpeg_webp(client, auth_headers):
    for ext, fmt, mime in (
        (".png", "PNG", "image/png"),
        (".jpg", "JPEG", "image/jpeg"),
        (".webp", "WEBP", "image/webp"),
    ):
        payload = make_test_image_bytes(image_format=fmt)
        resp = client.post(
            "/api/uploads/room-image",
            files={"file": (f"room{ext}", payload, mime)},
            headers=auth_headers,
        )
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["image_id"]
        assert data["mime_type"] == mime
        assert data["width"] == 64
        assert data["height"] == 64
        assert data["image_url"].startswith("http://localhost:8000/media/uploads/")

    listing = client.get("/api/uploads", headers=auth_headers)
    assert listing.status_code == 200
    assert len(listing.json()) == 3


def test_upload_requires_auth(client):
    payload = make_test_image_bytes("PNG")
    resp = client.post(
        "/api/uploads/room-image",
        files={"file": ("room.png", payload, "image/png")},
    )
    assert resp.status_code == 401


def test_upload_rejects_invalid_extension_mime_and_corrupt_data(client, auth_headers):
    # Unsupported extension
    r_ext = client.post(
        "/api/uploads/room-image",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        headers=auth_headers,
    )
    assert r_ext.status_code == 400
    assert r_ext.json()["error"]["code"] == "INVALID_FILE_EXTENSION"

    # Invalid MIME type
    r_mime = client.post(
        "/api/uploads/room-image",
        files={"file": ("room.png", make_test_image_bytes("PNG"), "application/pdf")},
        headers=auth_headers,
    )
    assert r_mime.status_code == 400
    assert r_mime.json()["error"]["code"] == "INVALID_MIME_TYPE"

    # Corrupt image content
    r_corrupt = client.post(
        "/api/uploads/room-image",
        files={"file": ("room.png", b"not-a-real-image", "image/png")},
        headers=auth_headers,
    )
    assert r_corrupt.status_code == 400
    assert r_corrupt.json()["error"]["code"] == "CORRUPT_IMAGE"

    # MIME/content mismatch
    r_mismatch = client.post(
        "/api/uploads/room-image",
        files={"file": ("room.png", make_test_image_bytes("JPEG"), "image/png")},
        headers=auth_headers,
    )
    assert r_mismatch.status_code == 400
    assert r_mismatch.json()["error"]["code"] == "MIME_CONTENT_MISMATCH"


def test_upload_rejects_oversized_file(client, auth_headers):
    # MAX_UPLOAD_SIZE_MB is set to 1 MB in isolated_env fixture
    too_big = b"\x00" * (1 * 1024 * 1024 + 1024)
    resp = client.post(
        "/api/uploads/room-image",
        files={"file": ("large.png", too_big, "image/png")},
        headers=auth_headers,
    )
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_upload_ownership_is_enforced(client, auth_headers, second_user_headers):
    payload = make_test_image_bytes("PNG")
    up = client.post(
        "/api/uploads/room-image",
        files={"file": ("private.png", payload, "image/png")},
        headers=auth_headers,
    )
    image_id = up.json()["image_id"]

    other = client.get(f"/api/uploads/{image_id}", headers=second_user_headers)
    assert other.status_code == 403


def test_delete_upload_enforces_ownership_and_removes_record(client, auth_headers, second_user_headers):
    payload = make_test_image_bytes("PNG")
    up = client.post(
        "/api/uploads/room-image",
        files={"file": ("to_delete.png", payload, "image/png")},
        headers=auth_headers,
    )
    assert up.status_code == 201
    image_id = up.json()["image_id"]

    # Another user cannot delete it
    forbidden = client.delete(f"/api/uploads/{image_id}", headers=second_user_headers)
    assert forbidden.status_code == 403

    # Owner deletes it successfully
    deleted = client.delete(f"/api/uploads/{image_id}", headers=auth_headers)
    assert deleted.status_code == 204

    # Subsequent lookup returns 404
    missing = client.get(f"/api/uploads/{image_id}", headers=auth_headers)
    assert missing.status_code == 404
