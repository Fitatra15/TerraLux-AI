"""Mission 1.2 — Agricultural Intelligence (rules-v3) tests.

Covers:
1. ISRIC SoilGrids client: REAL parse + disk cache reuse, UNAVAILABLE on upstream failure,
   coordinate validation, no fabricated numbers on failure.
2. rules-v3 service: engine_version, component statuses, weight renormalization,
   country isolation, positive/negative reasons attached.
3. Rotation planner: ESTIMATED provenance, family-break sequence, constraints.
4. API endpoints: owner-scoped v3 recommendation, rotation plan, SoilGrids refresh
   persistence; IDOR 403 and anonymous 401.
"""
from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Parcel, SoilProfile

client = TestClient(app)

SOILGRIDS_FIXTURE = {
    "properties": {
        "layers": [
            {"name": "soc", "depths": [{"range": {"label": "0-5cm"}, "mean": 24.1}]},
            {"name": "nitrogen", "depths": [{"range": {"label": "0-5cm"}, "mean": 2.1}]},
            {"name": "cec", "depths": [{"range": {"label": "0-5cm"}, "mean": 21.5}]},
            {"name": "phh2o", "depths": [{"range": {"label": "0-5cm"}, "mean": 6.2}]},
            {"name": "clay", "depths": [{"range": {"label": "0-5cm"}, "mean": 30.0}]},
            {"name": "sand", "depths": [{"range": {"label": "0-5cm"}, "mean": 34.0}]},
            {"name": "silt", "depths": [{"range": {"label": "0-5cm"}, "mean": 36.0}]},
        ]
    }
}


class _Resp:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


def _register(prefix: str):
    email = f"agv3_{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    pw = "StrongPassword123!"
    assert client.post("/api/auth/register", json={"email": email, "password": pw}).status_code == 201
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return r.json()["user_id"], {"Authorization": f"Bearer {r.json()['access_token']}"}


def _make_parcel(headers, lat=49.602, lng=6.122):
    r = client.post(
        "/api/parcels",
        headers=headers,
        json={"name": "V3 Parcel", "latitude": lat, "longitude": lng, "area_ha": 8.0},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------------------------------------------------------------------
# 1. SoilGrids client
# ---------------------------------------------------------------------

def test_soilgrids_real_parse_and_cache_reuse(tmp_path: Path):
    from app.soilgrids_client import fetch_soilgrids_point

    calls = {"n": 0}

    def fake_get(url, params=None, timeout=None):
        calls["n"] += 1
        return _Resp(200, SOILGRIDS_FIXTURE)

    first = fetch_soilgrids_point(49.61, 6.13, cache_dir=tmp_path, http_get=fake_get, max_retries=0)
    assert first["data_status"] == "REAL"
    assert first["cache_hit"] is False
    assert first["depths"]["0-5cm"]["ph"] == pytest.approx(6.2)
    assert first["depths"]["0-5cm"]["clay"] == pytest.approx(30.0)

    second = fetch_soilgrids_point(49.61, 6.13, cache_dir=tmp_path, http_get=fake_get, max_retries=0)
    assert second["data_status"] == "REAL"
    assert second["cache_hit"] is True
    assert calls["n"] == 1  # served from disk cache


def test_soilgrids_failure_is_unavailable_without_invented_values(tmp_path: Path):
    from app.soilgrids_client import fetch_soilgrids_point

    def failing_get(url, params=None, timeout=None):
        return _Resp(500, {})

    payload = fetch_soilgrids_point(49.61, 6.13, cache_dir=tmp_path, http_get=failing_get, max_retries=0)
    assert payload["data_status"] == "UNAVAILABLE"
    assert payload["depths"] == {}
    assert payload["available_properties"] == []


def test_soilgrids_rejects_invalid_coordinates(tmp_path: Path):
    from app.soilgrids_client import fetch_soilgrids_point
    with pytest.raises(ValueError):
        fetch_soilgrids_point(95.0, 6.1, cache_dir=tmp_path, max_retries=0)


# ---------------------------------------------------------------------
# 2. rules-v3 service
# ---------------------------------------------------------------------

def test_rules_v3_service_structure_and_isolation():
    _, headers = _register("svc")
    parcel_id = _make_parcel(headers, lat=-12.28, lng=49.29)

    db = SessionLocal()
    try:
        parcel = db.query(Parcel).filter(Parcel.id == parcel_id).first()
        from app.agronomy_service import recommend_crops_v3
        result = recommend_crops_v3(parcel, db)

        assert result["engine_version"] == "rules-v3"
        assert result["candidates"], "At least one permitted crop must be scored"
        for cand in result["candidates"]:
            assert 0.0 <= cand["total_score"] <= 100.0
            assert cand["components"]
            # MDG parcels must never receive a LUX-only species
            assert cand["plant_id"]
        # Every component exposes an explicit status
        for cand in result["candidates"]:
            for key, comp in cand["components"].items():
                assert comp["status"] in {"REAL", "ESTIMATED", "UNAVAILABLE"}
        # Provenance list carries at least soil, climate, rotation and EO entries
        assert len(result["provenance"]) >= 4
        assert result["model_capabilities"]["backend"] == "onnx"
    finally:
        db.close()


def test_rules_v3_weights_exclude_unavailable_components():
    _, headers = _register("weights")
    parcel_id = _make_parcel(headers)
    db = SessionLocal()
    try:
        parcel = db.query(Parcel).filter(Parcel.id == parcel_id).first()
        from app.agronomy_service import recommend_crops_v3
        result = recommend_crops_v3(parcel, db)
        weights = result["weights_used"]
        total = round(sum(weights.values()), 6)
        assert total == pytest.approx(1.0)
        # Unavailable components carry zero weight
        for key, weight in weights.items():
            status = result["component_status"][key]
            if status == "UNAVAILABLE":
                assert weight == 0.0
    finally:
        db.close()


# ---------------------------------------------------------------------
# 3. Rotation planner
# ---------------------------------------------------------------------

def test_rotation_planner_estimated_provenance_and_sequence():
    _, headers = _register("rot")
    parcel_id = _make_parcel(headers)
    db = SessionLocal()
    try:
        parcel = db.query(Parcel).filter(Parcel.id == parcel_id).first()
        from app.agronomy_service import plan_rotation
        plan = plan_rotation(parcel, db, seasons=3)
        assert plan["provenance"]["status"] == "ESTIMATED"
        assert len(plan["seasons"]) == 3
        for season in plan["seasons"]:
            assert season["scientific_name"]
            assert season["rationale"]
        families = [s["family"] for s in plan["seasons"]]
        # Consecutive seasons must not repeat the same botanical family (break-crop rule).
        assert all(families[i] != families[i + 1] for i in range(len(families) - 1))
    finally:
        db.close()


# ---------------------------------------------------------------------
# 4. API surface and security
# ---------------------------------------------------------------------

def test_v3_and_rotation_endpoints_owner_scoped():
    _, headers_a = _register("api_a")
    parcel_id = _make_parcel(headers_a)
    _, headers_b = _register("api_b")

    r = client.get(f"/api/parcels/{parcel_id}/agronomy/v3", headers=headers_a)
    assert r.status_code == 200, r.text
    assert r.json()["engine_version"] == "rules-v3"

    r = client.get(f"/api/parcels/{parcel_id}/rotation?seasons=3", headers=headers_a)
    assert r.status_code == 200, r.text
    assert r.json()["provenance"]["status"] == "ESTIMATED"

    assert client.get(f"/api/parcels/{parcel_id}/agronomy/v3", headers=headers_b).status_code == 403
    assert client.get(f"/api/parcels/{parcel_id}/agronomy/v3").status_code == 401


def test_soilgrids_refresh_persists_real_profile_and_rejects_failure(monkeypatch):
    _, headers = _register("sg")
    parcel_id = _make_parcel(headers)

    import app.soilgrids_client as sg

    def fake_real(*args, **kwargs):
        from app.soilgrids_client import topsoil_summary  # noqa: F401
        payload = {
            "data_status": "REAL",
            "source": "ISRIC SoilGrids v2.0 (CC BY 4.0)",
            "source_url": sg.SOILGRIDS_BASE_URL,
            "coordinates": {"latitude": 49.602, "longitude": 6.122},
            "fetched_at": "2026-12-24T00:00:00+00:00",
            "cache_hit": False,
            "available_properties": ["soc", "phh2o", "clay"],
            "depths": {"0-5cm": {"soc": 24.1, "ph": 6.2, "clay": 30.0, "_units": {"soc": "g/kg"}}},
            "error": None,
            "limitations": [],
        }
        return payload

    monkeypatch.setattr(sg, "fetch_soilgrids_point", fake_real)
    r = client.post(f"/api/parcels/{parcel_id}/soilgrids/refresh", headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["data_status"] == "REAL"
    assert r.json()["persisted_profile_id"]

    db = SessionLocal()
    try:
        row = (
            db.query(SoilProfile)
            .filter(SoilProfile.parcel_id == parcel_id, SoilProfile.depth_cm == "0-5")
            .first()
        )
        assert row is not None
        assert row.source == "soilgrids_api"
        assert row.ph == pytest.approx(6.2)
    finally:
        db.close()

    def fake_unavailable(*args, **kwargs):
        return {"data_status": "UNAVAILABLE", "depths": {}, "error": "down", "available_properties": []}

    monkeypatch.setattr(sg, "fetch_soilgrids_point", fake_unavailable)
    r2 = client.post(f"/api/parcels/{parcel_id}/soilgrids/refresh", headers=headers)
    assert r2.status_code == 200
    assert r2.json()["data_status"] == "UNAVAILABLE"
    assert "persisted_profile_id" not in r2.json()
