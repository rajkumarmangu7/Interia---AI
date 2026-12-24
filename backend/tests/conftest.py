"""Shared pytest fixtures for Interia backend tests."""

import io
import os
import uuid
from pathlib import Path
from typing import Callable, Dict, Tuple

# Ensure test environment before importing app
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-for-interia-pytest-suite-123456")
os.environ.setdefault("GROQ_API_KEY", "")
os.environ.setdefault("IMAGE_GEN_PROVIDER", "cloudflare")
os.environ.setdefault("CLOUDFLARE_ACCOUNT_ID", "")
os.environ.setdefault("CLOUDFLARE_API_TOKEN", "")
os.environ.setdefault("CLOUDFLARE_IMG2IMG_MODEL", "@cf/black-forest-labs/flux-2-klein-4b")

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pymongo import MongoClient

from app.config.settings import get_settings
from app.database.mongodb import mongo_manager
from app.main import create_app


def make_test_image_bytes(
    image_format: str = "PNG",
    color: Tuple[int, int, int] = (180, 200, 220),
    size: Tuple[int, int] = (64, 64),
) -> bytes:
    """Create valid image bytes in memory for upload and processing tests."""
    buf = io.BytesIO()
    Image.new("RGB", size, color=color).save(buf, format=image_format)
    return buf.getvalue()


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide isolated storage directories and clear cached settings per test."""
    upload_dir = tmp_path / "uploads"
    generated_dir = upload_dir / "generated"
    ref_dir = tmp_path / "reference_images"
    faiss_dir = tmp_path / "faiss_index"
    meta_file = ref_dir / "metadata.json"

    for d in (upload_dir, generated_dir, ref_dir, faiss_dir):
        d.mkdir(parents=True, exist_ok=True)
    meta_file.write_text('{"items": {}}', encoding="utf-8")

    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("GENERATED_IMAGES_DIR", str(generated_dir))
    monkeypatch.setenv("REFERENCE_IMAGES_DIR", str(ref_dir))
    monkeypatch.setenv("REFERENCE_METADATA_FILE", str(meta_file))
    monkeypatch.setenv("FAISS_INDEX_DIR", str(faiss_dir))
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "1")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("IMAGE_GEN_PROVIDER", "cloudflare")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "")
    monkeypatch.setenv("CLOUDFLARE_IMG2IMG_MODEL", "@cf/black-forest-labs/flux-2-klein-4b")
    get_settings.cache_clear()

    yield {
        "upload_dir": upload_dir,
        "generated_dir": generated_dir,
        "ref_dir": ref_dir,
        "faiss_dir": faiss_dir,
        "meta_file": meta_file,
    }
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def mongo_test_client():
    """Reuse a single MongoClient across the test session to avoid Atlas TLS churn."""
    uri = os.environ.get("TEST_MONGODB_URI") or get_settings().mongodb_uri
    client = MongoClient(uri, serverSelectionTimeoutMS=15000, connectTimeoutMS=15000, tz_aware=True)
    client.admin.command("ping")
    try:
        yield client
    finally:
        client.close()


@pytest.fixture()
def test_db(mongo_test_client: MongoClient):
    """Create a unique temporary MongoDB database per test and drop it after."""
    db_name = f"interia_test_{uuid.uuid4().hex[:12]}"
    db = mongo_test_client[db_name]
    mongo_manager.set_database(db, client=mongo_test_client)
    mongo_manager.ensure_indexes()

    try:
        yield db
    finally:
        mongo_test_client.drop_database(db_name)
        mongo_manager.set_database(None, client=None)


@pytest.fixture()
def client(isolated_env, test_db):
    """Return a FastAPI TestClient wired to isolated storage and MongoDB."""
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def register_user_helper(client: TestClient) -> Callable[[str, str, str], Dict]:
    """Helper to register a user and return the full auth response JSON."""

    def _register(
        full_name: str = "Alice Designer",
        email: str = "alice@example.com",
        password: str = "StrongPass1",
    ) -> Dict:
        resp = client.post(
            "/api/auth/register",
            json={"full_name": full_name, "email": email, "password": password},
        )
        assert resp.status_code == 201, resp.text
        return resp.json()

    return _register


@pytest.fixture()
def auth_headers(register_user_helper) -> Dict[str, str]:
    """Authorization headers for primary test user."""
    data = register_user_helper("Alice Designer", "alice@example.com", "StrongPass1")
    return {"Authorization": f"Bearer {data['access_token']}"}


@pytest.fixture()
def second_user_headers(register_user_helper) -> Dict[str, str]:
    """Authorization headers for a second test user (for isolation checks)."""
    data = register_user_helper("Bob Architect", "bob@example.com", "StrongPass2")
    return {"Authorization": f"Bearer {data['access_token']}"}
