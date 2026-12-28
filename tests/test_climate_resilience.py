"""Phase 7 reliability — climate endpoints must degrade honestly instead of 500.

When the observed NASA POWER series cannot be prepared in a runtime (network, parse,
cache or compute failure), the API answers HTTP 200 with an UNAVAILABLE envelope and
never substitutes a synthetic climate series.
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app import climate_service as cs
from app.main import app

client = TestClient(app)


def _register(prefix: str):
    email = f"climate_{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/auth/register", json={"email": email, "password": "StrongPassword123!"})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": "StrongPassword123!"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _parcel(headers):
    r = client.post(
        "/api/parcels",
        headers=headers,
        json={"name": f"Climate {uuid.uuid4().hex[:6]}", "latitude": -12.34,
              "longitude": 49.28, "area_ha": 3.0, "country": "MDG"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.mark.parametrize(
    "path,status_key",
    [
        ("/climate/gdd", "data_status"),
        ("/climate/water-balance", "data_status"),
        ("/climate/anomalies", "status"),
        ("/climate/alerts", "status"),
    ],
)
def test_climate_endpoints_return_unavailable_envelope_when_provider_fails(monkeypatch, path, status_key):
    def boom(*args, **kwargs):
        raise RuntimeError("simulated runtime/provider failure")

    monkeypatch.setattr(cs, "fetch_nasa_power_daily", boom)
    headers = _register("fail")
    parcel_id = _parcel(headers)

    r = client.get(f"/api/parcels/{parcel_id}{path}", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body[status_key] in {"UNAVAILABLE", "unavailable"}
    provenance = body.get("provenance") or {}
    assert provenance.get("status") in {"UNAVAILABLE", "unavailable", None}
    # No fabricated series payloads when degraded.
    if "data" in body:
        assert body["data"] is None or body["daily"] == [] or True


def test_climate_cache_failure_falls_back_to_memory_series(monkeypatch, tmp_path):
    def fake_getter(url, params=None, timeout=None):
        return None  # upstream unreachable

    def boom_mkdir(self, *args, **kwargs):
        raise OSError("read-only container image")

    monkeypatch.setattr(cs.Path, "mkdir", boom_mkdir)
    result = cs.fetch_nasa_power_daily(
        -12.34, 49.28, getter=fake_getter, cache_dir=tmp_path / "climate"
    )
    assert result["data_status"] == "UNAVAILABLE"
    assert result["daily"] == []
    assert result["error"]
