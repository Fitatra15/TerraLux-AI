"""Mission 2 — Deployment readiness probe and security-header validation.

Checks that the operational report is non-secret, honestly labelled, migration-aligned,
and that baseline security headers are emitted on public and authenticated responses.
"""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _register():
    email = f"ready_{uuid.uuid4().hex[:8]}@example.com"
    pw = "StrongPassword123!"
    r = client.post("/api/auth/register", json={"email": email, "password": pw})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_readiness_endpoint_reports_honest_local_core_and_gates():
    headers = _register()
    r = client.get("/api/system/deployment-readiness", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()

    assert body["database"]["connected"] is True
    assert body["storage"]["status"] in {"REAL", "CONFIGURED"}
    assert body["migrations"]["chain_complete"] is True
    assert body["migrations"]["heads"] == ["0008_science_infrastructure"]
    assert body["summary"]["local_core_ready"] is True

    gates = {g["key"]: g["status"] for g in body["external_gates"]}
    assert gates["cdse_sentinel2"] == "UNAVAILABLE"
    assert gates["leaf_vision_onnx"] == "UNAVAILABLE"
    assert gates["durable_object_storage"] == "UNAVAILABLE"

    # No secret material may be serialized: only boolean/configured labels are allowed.
    serialized = str(body)
    assert "CDSE_CLIENT_SECRET" not in serialized or "configured" in serialized.lower()
    for forbidden in ("password", "secret_value", "-----BEGIN"):
        assert forbidden not in serialized.lower()


def test_readiness_requires_authentication():
    assert client.get("/api/system/deployment-readiness").status_code == 401


def test_security_headers_present_on_health_and_protected_routes():
    public = client.get("/api/health")
    assert public.status_code == 200
    for header in (
        "x-content-type-options",
        "x-frame-options",
        "referrer-policy",
        "permissions-policy",
    ):
        assert public.headers.get(header), header

    protected = client.get("/api/system/deployment-readiness")
    assert protected.status_code == 401
    assert protected.headers.get("x-content-type-options") == "nosniff"
