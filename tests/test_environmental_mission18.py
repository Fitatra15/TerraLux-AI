"""Mission 1.8 — Environmental Intelligence tests.

REAL EO NDVI evidence separated from ESTIMATED biomass proxy; decline alerts;
external biodiversity/protected registry marked UNAVAILABLE; no carbon-credit approval language.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import EOObservation, Parcel

client = TestClient(app)


def _register(prefix: str):
    email = f"env_{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    pw = "StrongPassword123!"
    r = client.post("/api/auth/register", json={"email": email, "password": pw})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return r.json()["user_id"], {"Authorization": f"Bearer {r.json()['access_token']}"}


def _make_parcel(headers):
    r = client.post(
        "/api/parcels",
        headers=headers,
        json={"name": f"Env {uuid.uuid4().hex[:6]}", "latitude": -12.34,
              "longitude": 49.28, "area_ha": 6.0, "country": "MDG"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _seed_ndvi_pair(parcel_id: str):
    db = SessionLocal()
    try:
        db.query(EOObservation).filter(EOObservation.parcel_id == parcel_id).delete()
        base = dict(
            parcel_id=parcel_id,
            formula="(B08-B04)/(B08+B04)",
            engine_version="eo-indices-v1.1.0",
            scl_policy_version="s2-scl-qc-v1.1.0",
            resolution_m=10,
            harmonized_values=True,
            data_status="REAL",
            quality_status="VALID",
            total_pixels=400,
            valid_pixels=400,
            invalid_pixels=0,
            valid_pixel_ratio=1.0,
        )
        db.add(EOObservation(
            **base,
            scene_id="S2A_OLD_001",
            index_name="NDVI",
            acquired_at=datetime.utcnow() - timedelta(days=45),
            mean_val=0.62,
        ))
        db.add(EOObservation(
            **base,
            scene_id="S2A_NEW_002",
            index_name="NDVI",
            acquired_at=datetime.utcnow() - timedelta(days=5),
            mean_val=0.44,
        ))
        db.commit()
    finally:
        db.close()


def test_empty_dossier_honestly_unavailable_with_estimated_biomass_disclaimer():
    _, headers = _register("empty")
    parcel_id = _make_parcel(headers)
    r = client.get(f"/api/parcels/{parcel_id}/environmental/dossier", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["conclusion_status"] == "UNAVAILABLE"
    assert body["land_cover"]["data_status"] == "UNAVAILABLE"
    assert body["biomass"]["data_status"] == "ESTIMATED"
    disclaimer = " ".join(body["disclaimers"])
    assert "carbon-credit" in disclaimer.lower()
    assert body["species"]["external_registry_status"] == "UNAVAILABLE"


def test_real_ndvi_decline_alert_and_estimated_biomass_separation():
    _, headers = _register("decline")
    parcel_id = _make_parcel(headers)
    _seed_ndvi_pair(parcel_id)

    r = client.get(f"/api/parcels/{parcel_id}/environmental/ndvi-changes", headers=headers)
    assert r.status_code == 200
    changes = r.json()
    assert changes["data_status"] == "REAL"
    assert changes["delta_ndvi"] < 0
    assert any(a["type"] == "ndvi_decline" for a in changes["alerts"])

    dossier = client.get(f"/api/parcels/{parcel_id}/environmental/dossier", headers=headers).json()
    assert dossier["conclusion_status"] == "REAL"
    assert dossier["land_cover"]["data_status"] == "REAL"
    assert dossier["land_cover"]["cover_class_status"] == "ESTIMATED"
    assert dossier["biomass"]["data_status"] == "ESTIMATED"
    assert "NOT a certified carbon stock" in dossier["biomass"]["disclaimer"]
    # No fabricated affirmative certification language; disclaimers may mention the standards.
    joined = str(dossier).lower()
    for forbidden in ("eligible for carbon credit", "credit issued", "certified co2 removal", "plan vivo certified"):
        assert forbidden not in joined, forbidden


def test_species_checklist_curated_but_registry_unavailable():
    _, headers = _register("species")
    r = client.get("/api/environmental/species-checklist?country=MDG", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["data_status"] == "ESTIMATED"
    names = {s["scientific_name"] for s in body["invasive_species"]}
    assert "Lantana camara" in names
    assert body["external_registry_status"] == "UNAVAILABLE"
    assert body["protected_advisory"]["legal_status"]


def test_dossier_owner_isolation():
    _, headers_a = _register("isoA")
    _, headers_b = _register("isoB")
    parcel_a = _make_parcel(headers_a)
    r = client.get(f"/api/parcels/{parcel_a}/environmental/dossier", headers=headers_b)
    assert r.status_code == 403
    r = client.get(f"/api/parcels/{parcel_a}/environmental/ndvi-changes", headers=headers_b)
    assert r.status_code == 403
