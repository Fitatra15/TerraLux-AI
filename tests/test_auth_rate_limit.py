"""Mission 0.2 — Login throttling (sliding-window failure guard)."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_login_returns_401_on_bad_password_then_429_after_threshold():
    email = "throttle-spray@example.com"
    client.post("/auth/register", json={"email": email, "password": "StrongPass!2026", "language": "en"})

    unauthorized = 0
    locked_status = None
    for _ in range(12):
        resp = client.post("/auth/login", json={"email": email, "password": "wrong-password"})
        if resp.status_code == 401:
            unauthorized += 1
        elif resp.status_code == 429:
            locked_status = resp.status_code
            assert "Retry-After" in resp.headers
            break

    assert unauthorized == 9
    assert locked_status == 429


def test_valid_login_on_unrelated_email_is_not_throttled():
    email = "throttle-ok@example.com"
    client.post("/auth/register", json={"email": email, "password": "StrongPass!2026", "language": "en"})
    resp = client.post("/auth/login", json={"email": email, "password": "StrongPass!2026"})
    assert resp.status_code == 200
    assert resp.json()["token_type"] == "bearer"
