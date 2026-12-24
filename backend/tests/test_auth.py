"""Authentication, JWT, bcrypt hashing, and protected endpoint tests."""

from app.database.mongodb import USERS_COLLECTION
from app.utils.security import verify_password


def test_register_hashes_password_and_returns_jwt(client, test_db):
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Jane Doe",
            "email": "Jane@Example.com",
            "password": "Password123",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "jane@example.com"
    assert "password_hash" not in data["user"]
    assert "password" not in data["user"]

    stored = test_db[USERS_COLLECTION].find_one({"email": "jane@example.com"})
    assert stored is not None
    assert stored["password_hash"] != "Password123"
    assert verify_password("Password123", stored["password_hash"]) is True


def test_register_rejects_duplicate_email(client, register_user_helper):
    register_user_helper("User One", "dup@example.com", "StrongPass1")
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "User Two",
            "email": "DUP@example.com",
            "password": "StrongPass2",
        },
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"


def test_register_validates_email_and_password_strength(client):
    bad_email = client.post(
        "/api/auth/register",
        json={"full_name": "Bad Email", "email": "not-an-email", "password": "StrongPass1"},
    )
    assert bad_email.status_code == 422

    weak_password = client.post(
        "/api/auth/register",
        json={"full_name": "Weak Pass", "email": "weak@example.com", "password": "alllowercase"},
    )
    assert weak_password.status_code == 422


def test_login_success_and_wrong_password(client, register_user_helper):
    register_user_helper("Alice", "alice@example.com", "StrongPass1")

    ok = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "StrongPass1"},
    )
    assert ok.status_code == 200
    assert "access_token" in ok.json()

    bad = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword9"},
    )
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_me_endpoint_and_protected_access(client, auth_headers):
    unauth = client.get("/api/auth/me")
    assert unauth.status_code == 401

    invalid = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"})
    assert invalid.status_code == 401

    me = client.get("/api/auth/me", headers=auth_headers)
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"


def test_update_user_profile(client, auth_headers):
    resp = client.put("/api/users/me", json={"full_name": "Alice Updated"}, headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["full_name"] == "Alice Updated"


def test_logout_revokes_token(client, auth_headers):
    logout_resp = client.post("/api/auth/logout", headers=auth_headers)
    assert logout_resp.status_code == 200
    assert "revoked" in logout_resp.json()["message"].lower()

    after = client.get("/api/auth/me", headers=auth_headers)
    assert after.status_code == 401
    assert after.json()["error"]["code"] == "TOKEN_REVOKED"
