"""Axis 4 — Agricultural Knowledge Engine and 3D growth digital-twin tests.

Honesty invariants checked here:
- Advisory data_status = ESTIMATED; no dosage prescriptions.
- Growth outputs are SIMULATED with an assumption manifest and explicit disclaimer.
- Scenario compare deltas are labelled SIMULATED.
"""
from __future__ import annotations

import uuid

from app.db import SessionLocal
from app.models import Parcel, Plant
from app.knowledge.profiles import build_crop_profile, list_crop_profiles
from app.knowledge.engine import advise_parcel
from app.digital_twin.growth import run_growth_scenario, compare_scenarios
from app.provenance import build_module_provenance_catalog


def _register(client, headers_sink=None, suffix: str = "k"):
    email = f"knowledge-{uuid.uuid4().hex[:6]}@terralux.test"
    r = client.post("/api/auth/register", json={"email": email, "password": "StrongPass!2026"})
    assert r.status_code in (201, 200), r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _make_parcel(client, headers):
    r = client.post(
        "/api/parcels", headers=headers,
        json={"name": f"DT Parcel {uuid.uuid4().hex[:6]}", "latitude": -12.34,
              "longitude": 49.28, "area_ha": 2.5, "country": "MDG"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------------------------------------------------------------------------
# Crop knowledge profiles
# ---------------------------------------------------------------------------
def test_crop_profile_lists_missing_knowledge_explicitly():
    db = SessionLocal()
    try:
        plant = db.query(Plant).first()
        profile = build_crop_profile(plant, db=db, country="MDG")
        assert profile["data_status"] == "ESTIMATED"
        assert profile["identity"]["scientific_name"]
        assert profile["growth_stages"][0]["key"] == "germination"
        missing_fields = {m["field"] for m in profile["missing_knowledge"]}
        assert {"varieties", "gdd_calibration", "nutrient_uptake"} <= missing_fields
        assert profile["economics"]["data_status"] == "ESTIMATED"
        assert profile["provenance"]["status"] == "ESTIMATED"
        summaries = list_crop_profiles(db, country="MDG")
        assert summaries and summaries[0]["data_status"] == "ESTIMATED"
    finally:
        db.close()


def test_knowledge_crop_api(client, auth_headers):
    r = client.get("/api/knowledge/crops", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["crops"]
    crop_id = r.json()["crops"][0]["crop_id"]
    r = client.get(f"/api/knowledge/crops/{crop_id}", headers=auth_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["missing_knowledge"] and body["references"]
    r = client.get("/api/knowledge/crops/does-not-exist", headers=auth_headers)
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Site-adapted advice
# ---------------------------------------------------------------------------
def test_advise_endpoint_labels_status_and_avoids_dosage_prescription(client, auth_headers):
    parcel_id = _make_parcel(client, auth_headers)
    r = client.post(f"/api/parcels/{parcel_id}/knowledge/advise",
                    headers=auth_headers, json={"irrigation_available": False})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["data_status"] == "ESTIMATED"
    assert body["practices"]
    assert isinstance(body["missing_knowledge"], list)
    assert body["provenance"]
    joined = str(body).lower()
    # Guardrail: no fertilizer dose prescription appears in advisory output.
    assert "kg n/" not in joined and "g/ha active" not in joined
    assert "decision support only" in body["disclaimer"].lower()


# ---------------------------------------------------------------------------
# Growth digital twin model
# ---------------------------------------------------------------------------
def test_growth_scenario_is_simulation_with_12_step_manifest():
    db = SessionLocal()
    try:
        parcel = db.query(Parcel).first()
        result = run_growth_scenario(parcel, db, {
            "planting_month": 3, "irrigation_enabled": False, "drought_factor": 0.6,
        })
        assert result["data_status"] == "SIMULATED"
        assert len(result["timeline"]) == 12
        assert result["metrics"]["data_status"] == "SIMULATED"
        assert len(result["scene"]["soil_layers"]) == 3
        assert all("data_status" in a for a in result["assumptions"])
        assert "simulated" in result["disclaimer"].lower()
        # Visual payload exposes layer moisture and stage for the 3D scene.
        first = result["timeline"][0]
        assert {"surface", "mid", "deep"} == {l["key"] for l in first["layers"]}
    finally:
        db.close()


def test_growth_model_is_deterministic():
    db = SessionLocal()
    try:
        parcel = db.query(Parcel).first()
        payload = {"planting_month": 5, "irrigation_enabled": True, "drought_factor": 0.8}
        a = run_growth_scenario(parcel, db, payload)["metrics"]
        b = run_growth_scenario(parcel, db, payload)["metrics"]
        assert a == b
    finally:
        db.close()


def test_compare_scenarios_returns_simulated_deltas():
    db = SessionLocal()
    try:
        parcel = db.query(Parcel).first()
        out = compare_scenarios(parcel, db, [
            {"scenario_name": "Rainfed baseline", "irrigation_enabled": False},
            {"scenario_name": "Supplemented irrigation", "irrigation_enabled": True},
        ])
        assert out["data_status"] == "SIMULATED"
        assert len(out["rows"]) == 2
        for row in out["rows"]:
            assert "delta_vs_baseline" in row
            assert row["data_status"] == "SIMULATED"
    finally:
        db.close()


def test_twin_growth_api_and_validation(client, auth_headers):
    parcel_id = _make_parcel(client, auth_headers)
    r = client.post(f"/api/parcels/{parcel_id}/twin/growth", headers=auth_headers,
                    json={"planting_month": 4, "irrigation_enabled": True, "drought_factor": 0.7})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["data_status"] == "SIMULATED"
    assert len(body["timeline"]) == 12

    r = client.post(f"/api/parcels/{parcel_id}/twin/growth/compare", headers=auth_headers,
                    json={"scenarios": [
                        {"scenario_name": "A", "irrigation_enabled": False},
                        {"scenario_name": "B", "irrigation_enabled": True, "drought_factor": 0.5},
                    ]})
    assert r.status_code == 200, r.text
    assert len(r.json()["rows"]) == 2

    r = client.post(f"/api/parcels/{parcel_id}/twin/growth", headers=auth_headers,
                    json={"planting_month": 13})
    assert r.status_code == 400
    r = client.post(f"/api/parcels/{parcel_id}/twin/growth", headers=auth_headers,
                    json={"drought_factor": 2.0})
    assert r.status_code == 400


# ---------------------------------------------------------------------------
# Provenance catalog coverage
# ---------------------------------------------------------------------------
def test_provenance_catalog_includes_new_axis_modules():
    catalog = build_module_provenance_catalog()
    for key in ["science_literature_layer", "science_data_catalog",
                "knowledge_engine", "growth_twin_3d"]:
        assert key in catalog
        assert catalog[key]["status"] in {"REAL", "ESTIMATED", "SIMULATED", "UNAVAILABLE"}
