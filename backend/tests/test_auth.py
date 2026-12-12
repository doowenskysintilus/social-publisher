from __future__ import annotations

from app.models import User


def test_register_login_and_me(client):
    response = client.post("/api/v1/auth/register", json={"email": "New@Example.com", "display_name": "New User", "password": "StrongPassword123"})
    assert response.status_code == 201
    data = response.get_json()["data"]
    assert data["user"]["email"] == "new@example.com"
    assert "password" not in response.get_data(as_text=True).lower()
    assert "access_token" not in response.get_data(as_text=True)
    assert client.get_cookie("access_token_cookie", domain="127.0.0.1") is not None

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.get_json()["data"]["display_name"] == "New User"


def test_duplicate_email_and_invalid_login(client, user):
    duplicate = client.post("/api/v1/auth/register", json={"email": user.email.upper(), "display_name": "Duplicate", "password": "StrongPassword123"})
    assert duplicate.status_code == 409
    invalid = client.post("/api/v1/auth/login", json={"email": user.email, "password": "wrong"})
    assert invalid.status_code == 401
    assert invalid.get_json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_logout(auth_client):
    response = auth_client.post("/api/v1/auth/logout")
    assert response.status_code == 200
    assert auth_client.get("/api/v1/auth/me").status_code == 401


def test_health_endpoints(client):
    live = client.get("/api/v1/health/live")
    assert live.status_code == 200
    assert live.get_json()["data"]["status"] == "ok"
    ready = client.get("/api/v1/health/ready")
    assert ready.status_code == 200
    assert ready.get_json()["data"]["checks"]["database"]["status"] == "up"


def test_strict_cors(client):
    response = client.options("/api/v1/health/live", headers={"Origin": "https://attacker.invalid", "Access-Control-Request-Method": "GET"})
    assert response.headers.get("Access-Control-Allow-Origin") is None


def test_csrf_endpoint_and_meta_webhook_are_reachable(auth_client, client, app):
    assert auth_client.get("/api/v1/auth/csrf").status_code == 200
    app.config["META_WEBHOOK_VERIFY_TOKEN"] = "verify-me"
    ok = client.get("/api/v1/webhooks/meta?hub.mode=subscribe&hub.verify_token=verify-me&hub.challenge=42")
    assert (ok.status_code, ok.get_data(as_text=True)) == (200, "42")
    assert client.post("/api/v1/webhooks/meta", json={"entry": []}).status_code == 401
