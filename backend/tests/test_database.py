"""Database connectivity and index tests (against real local MongoDB)."""

from app.database.mongodb import (
    DESIGNS_COLLECTION,
    REVOKED_TOKENS_COLLECTION,
    UPLOADED_IMAGES_COLLECTION,
    USERS_COLLECTION,
    mongo_manager,
)


def test_mongodb_ping_and_indexes(test_db):
    assert mongo_manager.ping() is True

    user_indexes = test_db[USERS_COLLECTION].index_information()
    assert "uniq_users_email" in user_indexes
    assert user_indexes["uniq_users_email"].get("unique") is True

    design_indexes = test_db[DESIGNS_COLLECTION].index_information()
    assert "idx_designs_user_updated" in design_indexes

    upload_indexes = test_db[UPLOADED_IMAGES_COLLECTION].index_information()
    assert "idx_uploads_user_created" in upload_indexes

    revoked_indexes = test_db[REVOKED_TOKENS_COLLECTION].index_information()
    assert "uniq_revoked_jti" in revoked_indexes
    assert "ttl_revoked_expires" in revoked_indexes


def test_health_endpoint_reports_connected_database(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "healthy"
    assert body["database"] == "connected"
    assert "groq_configured" in body
    assert "image_gen_provider" in body
