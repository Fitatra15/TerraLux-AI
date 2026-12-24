"""Mission 1.1-E — Temporal scalar change detection tests.

Offline only: observations are inserted directly into the isolated SQLite test DB.
No external CDSE call, no raster pixels; the contract tested is validity gating,
scalar deltas, ownership isolation and honest provenance status.
"""
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app
from app.db import SessionLocal
from app.models import Parcel, EOObservation
from app.eo.change import compare_observations

client = TestClient(app)


def _owned_parcel(user_id: str, geometry_hash: str = "mask-hash-001") -> str:
    db = SessionLocal()
    try:
        parcel = Parcel(
            user_id=user_id,
            name="EO Change Test Parcel",
            latitude=-12.18,
            longitude=49.29,
            country="MDG",
            region="Diana",
            area_ha=2.5,
            boundary_geojson={"type": "Polygon", "coordinates": [[[49.28, -12.19], [49.30, -12.19], [49.30, -12.17], [49.28, -12.17], [49.28, -12.19]]]},
            geometry_hash=geometry_hash,
        )
        db.add(parcel)
        db.commit()
        db.refresh(parcel)
        return parcel.id
    finally:
        db.close()


def _observation(
    parcel_id: str,
    *,
    index_name: str = "NDVI",
    data_status: str = "REAL",
    quality_status: str = "VALID",
    mean_val: float = 0.50,
    median_val: float = 0.48,
    p10_val: float = 0.30,
    p90_val: float = 0.66,
    valid_pixel_ratio: float = 0.85,
    parcel_cloud_shadow_ratio: float = 0.05,
    geometry_hash: str = "mask-hash-001",
    days_ago: int = 30,
) -> EOObservation:
    db = SessionLocal()
    try:
        row = EOObservation(
            parcel_id=parcel_id,
            scene_id=f"S2A_TEST_{days_ago}",
            acquired_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days_ago),
            index_name=index_name,
            formula="(B8-B4)/(B8+B4)",
            engine_version="eo-indices-v1.1.0",
            scl_policy_version="s2-scl-qc-v1.1.0",
            data_status=data_status,
            quality_status=quality_status,
            mean_val=mean_val,
            median_val=median_val,
            p10_val=p10_val,
            p90_val=p90_val,
            valid_pixel_ratio=valid_pixel_ratio,
            parcel_cloud_shadow_ratio=parcel_cloud_shadow_ratio,
            geometry_hash=geometry_hash,
            total_pixels=12000,
            valid_pixels=10200,
            invalid_pixels=1800,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row
    finally:
        db.close()


def test_compare_eligible_real_observations_computes_scalar_delta():
    db = SessionLocal()
    try:
        parcel = Parcel(
            user_id="compare-direct",
            name="Direct compare parcel",
            latitude=-12.18,
            longitude=49.29,
            country="MDG",
            area_ha=1.0,
            geometry_hash="mask-hash-001",
        )
        db.add(parcel)
        db.commit()
        db.refresh(parcel)
        old = _observation(parcel.id, mean_val=0.55, median_val=0.54, days_ago=40)
        new = _observation(parcel.id, mean_val=0.40, median_val=0.39, days_ago=10)
        result = compare_observations(old, new)
    finally:
        db.close()

    assert result["comparison_status"] == "COMPARED_REAL"
    assert result["eligible"] is True
    assert result["index_name"] == "NDVI"
    assert result["delta_mean"] is not None
    assert abs(result["delta_mean"] - (-0.15)) < 1e-9
    assert result["provenance"]["status"] == "REAL"
    assert result["alert_candidate"] is True  # |delta| >= 0.15


def test_compare_rejects_simulated_low_coverage_and_index_mismatch():
    db = SessionLocal()
    try:
        parcel = Parcel(
            user_id="compare-invalid",
            name="Invalid compare parcel",
            latitude=-12.18,
            longitude=49.29,
            country="MDG",
            area_ha=1.0,
        )
        db.add(parcel)
        db.commit()
        db.refresh(parcel)
        a = _observation(parcel.id, data_status="SIMULATED", quality_status="SIMULATED", valid_pixel_ratio=0.30)
        b = _observation(parcel.id, index_name="EVI")
        result = compare_observations(a, b)
    finally:
        db.close()
    assert result["eligible"] is False
    assert result["comparison_status"] == "NOT_COMPARABLE"
    assert result["provenance"]["status"] == "UNAVAILABLE"
    assert len(result["reasons"]) >= 3


def test_compare_unknown_rows_returns_unavailable():
    result = compare_observations(None, None)
    assert result["comparison_status"] == "UNAVAILABLE"
    assert result["eligible"] is False


def test_compare_endpoint_requires_auth_and_ownership(user_a, user_b):
    user_a_id, headers_a = user_a
    _, headers_b = user_b
    parcel_id = _owned_parcel(user_a_id)
    old = _observation(parcel_id, mean_val=0.55, days_ago=40)
    new = _observation(parcel_id, mean_val=0.42, days_ago=10)

    assert client.post(f"/api/parcels/{parcel_id}/eo/compare", json={
        "older_observation_id": old.id,
        "newer_observation_id": new.id,
    }).status_code == 401

    forbidden = client.post(
        f"/api/parcels/{parcel_id}/eo/compare",
        json={"older_observation_id": old.id, "newer_observation_id": new.id},
        headers=headers_b,
    )
    assert forbidden.status_code == 403

    ok = client.post(
        f"/api/parcels/{parcel_id}/eo/compare",
        json={"older_observation_id": old.id, "newer_observation_id": new.id},
        headers=headers_a,
    )
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["eligible"] is True
    assert body["comparison_status"] == "COMPARED_REAL"


def test_compare_endpoint_404_for_unknown_observation(user_a):
    user_a_id, headers_a = user_a
    parcel_id = _owned_parcel(user_a_id)
    resp = client.post(
        f"/api/parcels/{parcel_id}/eo/compare",
        json={"older_observation_id": "does-not-exist", "newer_observation_id": "also-missing"},
        headers=headers_a,
    )
    assert resp.status_code == 404
