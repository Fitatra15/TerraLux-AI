"""Mission 1.7 — Digital Twin tests.

Covers deterministic scenario creation, SIMULATED labelling and uncertainty bands,
baseline/drought comparison deltas, owner isolation, and honest unavailable climate input.
"""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _register(prefix: str):
    email = f"twin_{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    pw = "StrongPassword123!"
    r = client.post("/api/auth/register", json={"email": email, "password": pw})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return r.json()["user_id"], {"Authorization": f"Bearer {r.json()['access_token']}"}


def _make_parcel(headers, country="MDG"):
    r = client.post(
        "/api/parcels",
        headers=headers,
        json={"name": f"Twin Parcel {uuid.uuid4().hex[:6]}", "latitude": -12.34,
              "longitude": 49.28, "area_ha": 3.0, "country": country},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _create(headers, parcel_id, scenario_type, **extra):
    return client.post(
        f"/api/parcels/{parcel_id}/twin/scenarios",
        headers=headers,
        json={"scenario_type": scenario_type, **extra},
    )


def test_baseline_scenario_is_simulated_with_manifest_and_band():
    _, headers = _register("base")
    parcel_id = _make_parcel(headers)
    r = _create(headers, parcel_id, "baseline", name="Baseline 2026")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["conclusion_status"] == "SIMULATED"
    assert len(body["timeline"]) == 12
    assert body["assumptions"] and all("data_status" in a for a in body["assumptions"])
    summary = body["summary"]
    assert summary["data_status"] == "SIMULATED"
    assert summary["yield_low_t_ha"] < summary["yield_t_ha"] < summary["yield_high_t_ha"]
    # No fabricated climate claim in the offline sandbox
    assert body["climate_status"] in {"REAL", "UNAVAILABLE"}
    assert any(p["component"] == "simulation_outputs" and p["data_status"] == "SIMULATED"
               for p in body["provenance"])
    # Saved and listable
    listed = client.get(f"/api/parcels/{parcel_id}/twin/scenarios", headers=headers).json()
    assert any(s["id"] == body["id"] for s in listed["scenarios"])


def test_drought_compares_against_baseline_with_honest_deltas():
    _, headers = _register("cmp")
    parcel_id = _make_parcel(headers)
    base = _create(headers, parcel_id, "baseline").json()
    drought = _create(headers, parcel_id, "drought", name="Dry year").json()
    r = client.post(
        f"/api/parcels/{parcel_id}/twin/compare",
        headers=headers,
        json={"scenario_ids": [base["id"], drought["id"]]},
    )
    assert r.status_code == 200, r.text
    cmpb = r.json()
    assert cmpb["conclusion_status"] == "SIMULATED"
    assert len(cmpb["rows"]) == 2
    drought_row = cmpb["rows"][1]
    deltas = drought_row["deltas_vs_baseline"]
    assert deltas["yield_t_ha"]["absolute"] < 0
    assert deltas["stress_index"]["absolute"] > 0
    assert deltas["mean_water_limit_ratio"]["absolute"] > 0
    assert deltas["cumulative_deficit_mm"]["absolute"] >= 0
    assert cmpb["disclaimer"]


def test_invalid_scenario_type_rejected():
    _, headers = _register("bad")
    parcel_id = _make_parcel(headers)
    r = _create(headers, parcel_id, "terraforming")
    assert r.status_code == 400


def test_scenario_owner_isolation():
    _, headers_a = _register("ownA")
    _, headers_b = _register("ownB")
    parcel_a = _make_parcel(headers_a)
    parcel_b = _make_parcel(headers_b)
    sc = _create(headers_a, parcel_a, "baseline").json()

    r = client.get(f"/api/twin/scenarios/{sc['id']}", headers=headers_b)
    assert r.status_code == 403
    r = client.post(
        f"/api/parcels/{parcel_b}/twin/compare",
        headers=headers_b,
        json={"scenario_ids": [sc["id"]]},
    )
    assert r.status_code == 400  # needs two ids; then ownership check
    r = client.post(
        f"/api/parcels/{parcel_b}/twin/compare",
        headers=headers_b,
        json={"scenario_ids": [sc["id"], "00000000-0000-0000-0000-000000000000"]},
    )
    assert r.status_code == 403
    # Foreign parcel creation refused
    r = _create(headers_b, parcel_a, "drought")
    assert r.status_code == 403


def test_price_shock_changes_margin_without_changing_biophysics():
    _, headers = _register("shock")
    parcel_id = _make_parcel(headers)
    base = _create(headers, parcel_id, "baseline").json()
    shock = _create(headers, parcel_id, "price_shock").json()
    assert shock["summary"]["yield_t_ha"] == base["summary"]["yield_t_ha"]
    assert shock["summary"]["margin_eur"] < base["summary"]["margin_eur"]


def test_crop_swap_requires_explicit_valid_target_plant():
    from app.db import SessionLocal
    from app.models import Plant

    _, headers = _register("swap")
    parcel_id = _make_parcel(headers)

    # Missing target must fail closed instead of silently picking the top recommendation.
    missing = _create(headers, parcel_id, "crop_swap")
    assert missing.status_code == 400
    assert "target_plant_id" in missing.json()["detail"]

    # Unknown catalog id must also fail closed.
    unknown = _create(
        headers, parcel_id, "crop_swap",
        target_plant_id="00000000-0000-0000-0000-000000000000",
    )
    assert unknown.status_code == 400

    db = SessionLocal()
    try:
        plant = db.query(Plant).first()
        assert plant is not None, "Seed catalog must provide at least one plant"
        target_id = plant.id
    finally:
        db.close()

    valid = _create(headers, parcel_id, "crop_swap", target_plant_id=target_id)
    assert valid.status_code == 200, valid.text
    body = valid.json()
    assert body["conclusion_status"] == "SIMULATED"
    assert body["summary"]["data_status"] == "SIMULATED"
