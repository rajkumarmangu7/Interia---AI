"""Design management CRUD and strict per-user isolation tests."""

from tests.conftest import make_test_image_bytes


def test_design_crud_lifecycle(client, auth_headers):
    up = client.post(
        "/api/uploads/room-image",
        files={"file": ("room.png", make_test_image_bytes("PNG"), "image/png")},
        headers=auth_headers,
    )
    image_id = up.json()["image_id"]

    # Create
    create_resp = client.post(
        "/api/designs",
        json={
            "project_name": "Modern Living Room Refresh",
            "room_details": {"room_type": "living room", "dimensions": "16x12 ft"},
            "design_preferences": {"style": "Modern", "colours": ["sage", "oak"]},
            "uploaded_image_id": image_id,
            "room_analysis": {"overall_summary": "Spacious room"},
            "recommendations": {"design_concept_summary": "Warm minimalist"},
            "similar_references": [{"reference_id": "ref-1", "similarity_score": 0.91}],
            "notes": "Phase 1 concept",
        },
        headers=auth_headers,
    )
    assert create_resp.status_code == 201, create_resp.text
    created = create_resp.json()
    design_id = created["id"]
    assert created["project_name"] == "Modern Living Room Refresh"
    assert created["uploaded_image_url"].startswith("http://localhost:8000/media/uploads/")

    # List
    list_resp = client.get("/api/designs", headers=auth_headers)
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1
    assert list_resp.json()["items"][0]["id"] == design_id

    # Get by ID
    get_resp = client.get(f"/api/designs/{design_id}", headers=auth_headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["notes"] == "Phase 1 concept"

    # Update
    update_resp = client.put(
        f"/api/designs/{design_id}",
        json={"project_name": "Modern Living Room v2", "notes": "Updated budget"},
        headers=auth_headers,
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["project_name"] == "Modern Living Room v2"
    assert update_resp.json()["notes"] == "Updated budget"

    # Delete
    del_resp = client.delete(f"/api/designs/{design_id}", headers=auth_headers)
    assert del_resp.status_code == 204

    after_del = client.get(f"/api/designs/{design_id}", headers=auth_headers)
    assert after_del.status_code == 404


def test_design_cross_user_isolation(client, auth_headers, second_user_headers):
    create_resp = client.post(
        "/api/designs",
        json={"project_name": "Alice Private Project"},
        headers=auth_headers,
    )
    design_id = create_resp.json()["id"]

    # Bob cannot see Alice's project in list
    bob_list = client.get("/api/designs", headers=second_user_headers)
    assert bob_list.status_code == 200
    assert bob_list.json()["total"] == 0

    # Bob cannot read, update, or delete Alice's project
    assert client.get(f"/api/designs/{design_id}", headers=second_user_headers).status_code == 403
    assert (
        client.put(
            f"/api/designs/{design_id}",
            json={"project_name": "Hacked"},
            headers=second_user_headers,
        ).status_code
        == 403
    )
    assert client.delete(f"/api/designs/{design_id}", headers=second_user_headers).status_code == 403


def test_design_invalid_id_returns_400(client, auth_headers):
    resp = client.get("/api/designs/not-a-valid-object-id", headers=auth_headers)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "INVALID_ID"
