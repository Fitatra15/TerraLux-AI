"""
Phase 3 — Reforestation multi-usages, agro-tourisme et contrôle GPS.
"""
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app
from app.db import SessionLocal

client = TestClient(app)


def test_species_catalog_covers_useful_uses_by_country():
    for country in ("MDG", "LUX"):
        resp = client.get(f"/reforestation/species?country={country}")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["species"]) >= 5
        for sp in data["species"]:
            assert sp["uses"]
            assert sp["wood_use"]
            assert sp["spacing_m"] > 0
            assert "biomass_tco2_ha_yr_estimate" in sp


def _owned_parcel_id(user_id: str):
    from app.models import Parcel
    db = SessionLocal()
    try:
        p = Parcel(
            user_id=user_id,
            name="Phase 3 Restoration Parcel",
            latitude=-12.2794,
            longitude=49.2914,
            country="MDG",
            region="Diana",
            area_ha=4.0,
        )
        db.add(p)
        db.commit()
        db.refresh(p)
        return str(p.id)
    finally:
        db.close()


def test_restoration_plan_has_mix_zones_schedule_and_honest_biomass_note(user_a):
    user_a_id, headers_a = user_a
    pid = _owned_parcel_id(user_a_id)
    resp = client.get(f"/reforestation/plan?parcel_id={pid}", headers=headers_a)
    assert resp.status_code == 200
    plan = resp.json()
    assert plan["species"]
    assert len(plan["use_mix"]) == 4
    assert plan["use_mix"][0]["share_pct"] >= 0
    assert len(plan["zones"]) >= 3
    assert len(plan["schedule_months"]) == 4
    note = plan["biomass_estimate"]["note"]
    assert "certifi" in note.lower() or "not certified" in note.lower()


def test_tourism_points_are_distance_sorted_for_parcel(user_a):
    user_a_id, headers_a = user_a
    pid = _owned_parcel_id(user_a_id)
    resp = client.get(f"/tourism/attractions?parcel_id={pid}", headers=headers_a)
    assert resp.status_code == 200
    data = resp.json()
    assert data["points"]
    distances = [p.get("distance_km_from_parcel") for p in data["points"] if "distance_km_from_parcel" in p]
    if len(distances) >= 2:
        assert distances == sorted(distances)


def test_gps_check_returns_valid_range_and_suggestions_for_parcel(user_a):
    user_a_id, headers_a = user_a
    pid = _owned_parcel_id(user_a_id)
    resp = client.get(f"/parcels/{pid}/gps-check", headers=headers_a)
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] in ("ok", "warn", "missing", "out_of_box")
    assert data["valid_range"]["lat_min"] < data["valid_range"]["lat_max"]
    assert data["suggestions"]
    assert data["reference_center"]


def test_gps_check_flags_out_of_box_coordinates():
    from app.restoration_service import gps_check

    result = gps_check(SimpleNamespace(
        country="MDG", latitude=5.0, longitude=2.0, slope_pct=None, elevation_m=None
    ))
    assert result["status"] == "out_of_box"
    assert any("outside expected bounding box" in issue for issue in result["issues"])
