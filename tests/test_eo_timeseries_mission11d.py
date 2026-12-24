"""Mission 1.1-D — Persistent EO scalar time-series tests.

Covers:
1. Empty parcel -> honest UNAVAILABLE payload, empty series, no fabricated points.
2. REAL persisted observations assembled in chronological order with trend direction.
3. Consecutive eligible observations above the delta threshold surface alert candidates.
4. Owner isolation: foreign user receives 403; anonymous 401.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import EOObservation, Parcel

client = TestClient(app)


def _register(prefix: str):
    email = f"ts_{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    pw = "StrongPassword123!"
    r = client.post("/api/auth/register", json={"email": email, "password": pw})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return r.json()["user_id"], {"Authorization": f"Bearer {r.json()['access_token']}"}


def _make_parcel(headers: dict) -> str:
    r = client.post(
        "/api/parcels",
        headers=headers,
        json={"name": "TS Parcel", "latitude": 49.602, "longitude": 6.122, "area_ha": 5.0},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _insert_obs(parcel_id: str, scene_id: str, acquired_at: datetime, mean: float,
                valid_ratio: float = 0.85, quality: str = "VALID", geo_hash: str = "h1"):
    db = SessionLocal()
    try:
        row = EOObservation(
            parcel_id=parcel_id,
            scene_id=scene_id,
            index_name="NDVI",
            formula="(B08-B04)/(B08+B04)",
            engine_version="eo-indices-v1.1.0",
            scl_policy_version="s2-scl-qc-v1.1.0",
            resolution_m=10,
            harmonized_values=True,
            data_status="REAL",
            quality_status=quality,
            scene_cloud_cover_pct=8.0,
            parcel_cloud_shadow_ratio=0.10,
            valid_pixel_ratio=valid_ratio,
            total_pixels=400,
            valid_pixels=int(400 * valid_ratio),
            invalid_pixels=int(400 * (1 - valid_ratio)),
            mean_val=mean,
            median_val=mean,
            std_val=0.02,
            min_val=mean - 0.03,
            max_val=mean + 0.03,
            p10_val=mean - 0.02,
            p90_val=mean + 0.02,
            change_detection_eligible=True,
            geometry_hash=geo_hash,
            provenance_json={"status": "REAL"},
            acquired_at=acquired_at,
        )
        db.add(row)
        db.commit()
        return row.id
    finally:
        db.close()


def test_empty_parcel_returns_unavailable_no_fabrication():
    _, headers = _register("empty")
    parcel_id = _make_parcel(headers)

    r = client.get(f"/api/parcels/{parcel_id}/eo/timeseries", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["data_status"] == "UNAVAILABLE"
    assert body["series_available"] is False
    assert body["series"] == []
    assert body["trend_alerts"] == []
    assert body["provenance"]["status"] == "UNAVAILABLE"


def test_real_series_chronological_trend_and_alert_candidate():
    _, headers = _register("real")
    parcel_id = _make_parcel(headers)
    base = datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc).replace(tzinfo=None)

    # Declining NDVI: drop >0.15 between the two valid scenes -> alert candidate.
    _insert_obs(parcel_id, "S2_SCENE_A", base, mean=0.72)
    _insert_obs(parcel_id, "S2_SCENE_B", base + timedelta(days=16), mean=0.45)
    _insert_obs(parcel_id, "S2_SCENE_C", base + timedelta(days=32), mean=0.38)

    r = client.get(f"/api/parcels/{parcel_id}/eo/timeseries?index_name=NDVI", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["data_status"] == "REAL"
    assert body["series_available"] is True
    assert len(body["series"]) == 1
    series = body["series"][0]
    assert series["index_name"] == "NDVI"
    assert series["observation_count"] == 3
    dates = [p["date"] for p in series["points"]]
    assert dates == sorted(dates)
    assert series["direction"] == "DECLINING"
    assert series["slope_per_point"] is not None
    assert len(body["trend_alerts"]) >= 1
    alert = body["trend_alerts"][0]
    assert alert["delta_mean"] is not None
    assert alert["delta_mean"] < -0.15


def test_timeseries_owner_isolation():
    uid_a, headers_a = _register("own_a")
    parcel_id = _make_parcel(headers_a)
    _insert_obs(parcel_id, "S2_X", datetime(2026, 6, 1, tzinfo=timezone.utc).replace(tzinfo=None), 0.6)

    _, headers_b = _register("own_b")
    assert client.get(f"/api/parcels/{parcel_id}/eo/timeseries", headers=headers_b).status_code == 403
    assert client.get(f"/api/parcels/{parcel_id}/eo/timeseries").status_code == 401

    r = client.get(f"/api/parcels/{parcel_id}/eo/timeseries", headers=headers_a)
    assert r.status_code == 200
    assert r.json()["data_status"] == "REAL"
