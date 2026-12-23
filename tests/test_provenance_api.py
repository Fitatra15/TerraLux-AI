"""
Mission 0.6 — Integration tests for GET /api/system/provenance and
backward-compatible provenance enrichment on GET /api/weather/current.
"""
from fastapi.testclient import TestClient

from app.main import app
import app.weather_service as ws

client = TestClient(app)


def test_system_provenance_requires_authentication():
    assert client.get("/api/system/provenance").status_code == 401
    assert client.get("/system/provenance").status_code == 401


def test_system_provenance_schema_honesty_and_no_secret_leaks(auth_headers):
    resp = client.get("/api/system/provenance", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["schema_version"] == "1.0"
    assert "generated_at" in data and "T" in data["generated_at"]

    env = data["runtime_environment"]
    assert env["database_backend"] in {"sqlite", "postgresql", "other", "unknown"}
    assert env["storage_backend"] in {"local", "s3"}
    assert env["leaf_cv_model_status"] in {"not_deployed", "load_error", "loaded"}

    # Ensure zero secrets, credentials, or raw connection strings appear
    raw_text = resp.text.lower()
    for forbidden in ("sqlite:///", "postgresql://", "secret", "password", "gsk_", "sk-", "bearer "):
        assert forbidden not in raw_text, f"Sensitive token leaked in provenance payload: {forbidden}"

    summary = data["status_summary"]
    assert set(summary.keys()) == {"REAL", "ESTIMATED", "SIMULATED", "UNAVAILABLE"}
    # All four canonical statuses should exist in the live catalog when CV model is not deployed
    assert summary["REAL"] >= 1
    assert summary["ESTIMATED"] >= 1
    assert summary["SIMULATED"] >= 1
    assert summary["UNAVAILABLE"] >= 1

    modules = data["modules"]
    assert modules["soil_profile"]["data_status"] == "ESTIMATED"
    assert modules["crop_recommendations"]["data_status"] == "ESTIMATED"
    assert modules["resilience_passport"]["data_status"] == "ESTIMATED"
    assert modules["rupture_simulation"]["data_status"] == "SIMULATED"
    assert modules["rupture_simulation"]["data_currency"] == "simulated"
    assert modules["rupture_simulation"]["source_connected"] is False

    # Undeployed CV model must be honestly reported as unavailable
    cv_mod = modules["leaf_vision_disease_model"]
    if env["leaf_cv_model_status"] != "loaded":
        assert cv_mod["data_status"] == "UNAVAILABLE"
        assert cv_mod["operational_state"] == "unavailable"
        assert cv_mod["source_connected"] is False
        assert cv_mod["provenance"]["acquired_at"] is None

    for mod_id, entry in modules.items():
        assert isinstance(entry["implemented"], bool)
        assert entry["operational_state"] in {"operational", "experimental", "unavailable"}
        assert entry["data_currency"] in {"current", "historical", "estimated", "simulated", "unavailable"}
        assert entry["data_status"] in {"REAL", "ESTIMATED", "SIMULATED", "UNAVAILABLE"}
        prov = entry["provenance"]
        assert prov["status"] == entry["data_status"]
        assert prov["source"]
        assert prov["method"]
        assert prov["uncertainty"]
        assert len(prov["limitations"]) >= 1
        # Never mislabel simulated/estimated/unavailable entries as REAL
        if entry["data_currency"] in {"estimated", "simulated", "unavailable"}:
            assert prov["status"] != "REAL", f"{mod_id} mislabeled as REAL"


def test_weather_current_attaches_live_provenance_preserving_fields(monkeypatch):
    monkeypatch.setattr(
        ws,
        "get_current_and_forecast",
        lambda lat, lon, days=7: {
            "data_mode": "live",
            "source": "Open-Meteo Forecast (public API, no key required)",
            "coordinates": {"latitude": -12.28, "longitude": 49.29},
            "current": {"temperature_c": 26.8, "relative_humidity_pct": 81},
            "forecast_days": [{"date": "2026-12-23", "rain_mm": 2.1}],
            "fetched_at": "2026-12-23T08:00:00+00:00",
        },
    )
    monkeypatch.setattr(
        "app.realtime_weather.get_realtime_soil_moisture_sport_lis",
        lambda lat, lon: {"sport_lis_percentile": 60.0},
    )
    resp = client.get("/api/weather/current", params={"lat": -12.28, "lng": 49.29})
    assert resp.status_code == 200
    data = resp.json()

    # Legacy fields preserved
    assert data["data_mode"] == "live"
    assert data["current"]["temperature_c"] == 26.8
    assert data["soil_moisture"]["sport_lis_percentile"] == 60.0

    # New optional provenance matches actual response
    prov = data["provenance"]
    assert prov["status"] == "REAL"
    assert prov["acquired_at"] == "2026-12-23T08:00:00+00:00"
    assert "Open-Meteo" in prov["source"]
    assert prov["reproducibility"]["forecast_days_returned"] == 1


def test_weather_current_degraded_or_missing_mode_never_marked_real(monkeypatch):
    monkeypatch.setattr(
        ws,
        "get_current_and_forecast",
        lambda lat, lon, days=7: {
            "data_mode": "degraded",
            "source": "Open-Meteo (unavailable — degraded mode)",
            "coordinates": {"latitude": -12.28, "longitude": 49.29},
            "current": {},
            "forecast_days": [],
            "fetched_at": "2026-12-23T08:01:00+00:00",
        },
    )
    monkeypatch.setattr(
        "app.realtime_weather.get_realtime_soil_moisture_sport_lis",
        lambda lat, lon: {},
    )
    resp = client.get("/api/weather/current", params={"lat": -12.28, "lng": 49.29})
    assert resp.status_code == 200
    assert resp.json()["provenance"]["status"] == "UNAVAILABLE"

    # Missing data_mode must also default honestly to UNAVAILABLE (never REAL)
    monkeypatch.setattr(
        ws,
        "get_current_and_forecast",
        lambda lat, lon, days=7: {"current": {}, "forecast_days": []},
    )
    resp2 = client.get("/api/weather/current", params={"lat": -12.28, "lng": 49.29})
    assert resp2.status_code == 200
    assert resp2.json()["provenance"]["status"] == "UNAVAILABLE"
    assert resp2.json()["provenance"]["acquired_at"] is None


def _create_owned_parcel(user_id: str, name: str = "Prov Test Parcel", country: str = "MDG") -> str:
    from app.db import SessionLocal
    from app.models import Parcel

    db = SessionLocal()
    try:
        p = Parcel(
            user_id=user_id,
            name=name,
            latitude=-12.2794 if country == "MDG" else 49.6116,
            longitude=49.2914 if country == "MDG" else 6.1319,
            country=country,
            region="Diana" if country == "MDG" else "Luxembourg",
            area_ha=3.0,
        )
        db.add(p)
        db.commit()
        db.refresh(p)
        return p.id
    finally:
        db.close()


def test_weather_reference_provenance_real_and_unavailable_and_idor(monkeypatch, user_a, user_b):
    user_a_id, headers_a = user_a
    _, headers_b = user_b
    pid = _create_owned_parcel(user_a_id)

    assert client.get(f"/api/weather/reference?parcel_id={pid}").status_code == 401
    assert client.get(f"/api/weather/reference?parcel_id={pid}", headers=headers_b).status_code == 403

    monkeypatch.setattr(
        ws,
        "get_reference_12_months",
        lambda lat, lon: {
            "data_mode": "live",
            "source": "NASA POWER daily (reference satellite reanalysis, D-4 lag)",
            "period": {"start": "2025-12-19", "end": "2026-12-19"},
            "days_observed": 365,
            "total_rain_mm": 1650.0,
        },
    )
    resp = client.get(f"/api/weather/reference?parcel_id={pid}", headers=headers_a)
    assert resp.status_code == 200
    body = resp.json()
    assert body["total_rain_mm"] == 1650.0
    assert body["provenance"]["status"] == "REAL"
    assert "NASA POWER" in body["provenance"]["source"]
    assert body["provenance"]["reproducibility"]["days_observed"] == 365

    monkeypatch.setattr(
        ws,
        "get_reference_12_months",
        lambda lat, lon: {"data_mode": "degraded", "source": "NASA POWER (unavailable)", "days_observed": 0},
    )
    resp_deg = client.get(f"/api/weather/reference?parcel_id={pid}", headers=headers_a)
    assert resp_deg.status_code == 200
    assert resp_deg.json()["provenance"]["status"] == "UNAVAILABLE"


def test_disease_watch_provenance_never_real_and_enforces_ownership(monkeypatch, user_a, user_b):
    user_a_id, headers_a = user_a
    _, headers_b = user_b
    pid = _create_owned_parcel(user_a_id)

    assert client.get(f"/api/parcels/{pid}/diseases").status_code == 401
    assert client.get(f"/api/parcels/{pid}/diseases", headers=headers_b).status_code == 403

    monkeypatch.setattr(
        ws,
        "get_recent_environment",
        lambda lat, lon, days=14: {
            "data_mode": "live",
            "source": "NASA POWER last 14 days (D-4 lag)",
            "mean_temperature_c": 26.0,
            "mean_relative_humidity_pct": 88.0,
            "humid_days_rh_ge_90pct": 3,
            "period": {"start": "2026-12-05", "end": "2026-12-19"},
        },
    )
    resp = client.get(f"/api/parcels/{pid}/diseases", headers=headers_a)
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) >= 1
    assert items[0]["provenance"]["status"] == "ESTIMATED"
    assert items[0]["provenance"]["status"] != "REAL"

    monkeypatch.setattr(
        ws,
        "get_recent_environment",
        lambda lat, lon, days=14: {"data_mode": "degraded", "mean_temperature_c": None, "mean_relative_humidity_pct": None},
    )
    resp_deg = client.get(f"/api/parcels/{pid}/diseases", headers=headers_a)
    assert resp_deg.status_code == 200
    assert resp_deg.json()[0]["provenance"]["status"] == "UNAVAILABLE"


def test_reforestation_passport_and_rupture_provenance_and_idor(user_a, user_b):
    user_a_id, headers_a = user_a
    _, headers_b = user_b
    pid = _create_owned_parcel(user_a_id, country="MDG")

    # 1. Reforestation plan -> ESTIMATED (auth + ownership preserved)
    assert client.get(f"/api/reforestation/plan?parcel_id={pid}").status_code == 401
    assert client.get(f"/api/reforestation/plan?parcel_id={pid}", headers=headers_b).status_code == 403
    ref_resp = client.get(f"/api/reforestation/plan?parcel_id={pid}", headers=headers_a)
    assert ref_resp.status_code == 200
    ref_body = ref_resp.json()
    assert ref_body["species"]
    assert ref_body["provenance"]["status"] == "ESTIMATED"
    assert "not certified" in " ".join(ref_body["provenance"]["limitations"]).lower()

    # 2. Dynamic /restoration/plan empty message is English
    empty_user_resp = client.get("/api/restoration/plan", headers=headers_b)
    assert empty_user_resp.status_code == 200
    if empty_user_resp.json().get("message"):
        assert "aucune" not in empty_user_resp.json()["message"].lower()

    # 3. Passport POST & GET -> ESTIMATED (auth + ownership preserved)
    assert client.get(f"/api/passport/{pid}").status_code == 401
    assert client.get(f"/api/passport/{pid}", headers=headers_b).status_code == 403
    pp_post = client.post(f"/api/passport/{pid}", headers=headers_a)
    assert pp_post.status_code == 200, pp_post.text
    assert pp_post.json()["provenance"]["status"] == "ESTIMATED"
    assert pp_post.json()["provenance"]["acquired_at"] is not None

    pp_get = client.get(f"/api/passport/{pid}", headers=headers_a)
    assert pp_get.status_code == 200
    assert pp_get.json()["provenance"]["status"] == "ESTIMATED"
    assert pp_get.json()["provenance"]["reproducibility"]["engine_version"]

    # 4. Rupture simulate -> ALWAYS SIMULATED (never REAL)
    assert client.post("/api/rupture/simulate", json={"region": "Diana", "stress_type": "drought", "duration_days": 30}).status_code == 401
    sim_resp = client.post(
        "/api/rupture/simulate",
        json={"region": "Diana", "stress_type": "drought", "duration_days": 30, "country": "MDG"},
        headers=headers_a,
    )
    assert sim_resp.status_code == 200, sim_resp.text
    sim_body = sim_resp.json()
    assert sim_body["provenance"]["status"] == "SIMULATED"
    assert sim_body["provenance"]["status"] != "REAL"
    assert sim_body["provenance"]["reproducibility"]["simulation_id"] == sim_body["simulation_id"]


def test_provenance_badge_component_contract_english_and_accessible():
    import pathlib

    src = (pathlib.Path(__file__).resolve().parents[1] / "frontend" / "src" / "components" / "ProvenanceBadge.jsx").read_text(encoding="utf-8")
    for status in ("REAL", "ESTIMATED", "SIMULATED", "UNAVAILABLE"):
        assert status in src
    for field in ("Data source", "Acquired", "Method", "Geographic coverage", "Resolution", "Uncertainty", "Limitations", "Method / model version"):
        assert field in src
    assert "Unavailable" in src
    assert "aria-expanded" in src
    assert "aria-controls" in src
    assert "Escape" in src
    assert "role=\"region\"" in src
    for fr_word in ("Indisponible", "Source de données", "Incertitude", "Limites"):
        assert fr_word not in src


def test_soil_recommendation_economics_and_dynamic_restoration_provenance(user_a, user_b):
    from app.db import SessionLocal
    from app.models import SoilProfile

    user_a_id, headers_a = user_a
    _, headers_b = user_b
    pid_no_soil = _create_owned_parcel(user_a_id, name="No Soil Row Parcel", country="MDG")
    pid_with_soil = _create_owned_parcel(user_a_id, name="Stored Soil Parcel", country="LUX")

    db = SessionLocal()
    try:
        db.add(SoilProfile(parcel_id=pid_with_soil, depth_cm="0-5cm", wrb_class="Cambisol", ph=6.5, soc=25.0, cec=20.0, nitrogen=2.1))
        db.commit()
    finally:
        db.close()

    # 1. /soil: auth + ownership + honest fallback disclosure vs stored SoilGrids row
    assert client.get(f"/api/parcels/{pid_no_soil}/soil").status_code == 401
    assert client.get(f"/api/parcels/{pid_no_soil}/soil", headers=headers_b).status_code == 403

    soil_fb = client.get(f"/api/parcels/{pid_no_soil}/soil", headers=headers_a)
    assert soil_fb.status_code == 200
    assert soil_fb.json()["provenance"]["status"] == "ESTIMATED"
    assert soil_fb.json()["provenance"]["reproducibility"]["has_db_profile"] is False
    assert "fallback" in soil_fb.json()["provenance"]["source"].lower()

    soil_db = client.get(f"/api/parcels/{pid_with_soil}/soil", headers=headers_a)
    assert soil_db.status_code == 200
    assert soil_db.json()["provenance"]["status"] == "ESTIMATED"
    assert soil_db.json()["provenance"]["reproducibility"]["has_db_profile"] is True
    assert "soilgrids" in soil_db.json()["provenance"]["source"].lower()

    # 2. /recommendation: auth + ownership + multi-source ESTIMATED provenance
    assert client.get(f"/api/parcels/{pid_with_soil}/recommendation").status_code == 401
    assert client.get(f"/api/parcels/{pid_with_soil}/recommendation", headers=headers_b).status_code == 403
    rec_resp = client.get(f"/api/parcels/{pid_with_soil}/recommendation", headers=headers_a)
    assert rec_resp.status_code == 200
    rec_body = rec_resp.json()
    assert rec_body["provenance"]["status"] == "ESTIMATED"
    assert rec_body["provenance"]["status"] != "REAL"
    assert len(rec_body["provenance"]["reproducibility"]["component_sources"]) >= 2

    # 3. /economics: auth + ownership + static estimate disclosure
    assert client.get(f"/api/parcels/{pid_with_soil}/economics").status_code == 401
    assert client.get(f"/api/parcels/{pid_with_soil}/economics", headers=headers_b).status_code == 403
    econ_resp = client.get(f"/api/parcels/{pid_with_soil}/economics", headers=headers_a)
    assert econ_resp.status_code == 200
    econ_body = econ_resp.json()
    assert econ_body["provenance"]["status"] == "ESTIMATED"
    assert econ_body["provenance"]["reproducibility"]["prices_are_internal_estimate"] is True

    # 4. /restoration/plan (dynamic): honest fallback disclosure when Tavily unavailable
    assert client.get(f"/api/restoration/plan?parcel_id={pid_no_soil}").status_code == 401
    assert client.get(f"/api/restoration/plan?parcel_id={pid_no_soil}", headers=headers_b).status_code == 403
    rest_resp = client.get(f"/api/restoration/plan?parcel_id={pid_no_soil}", headers=headers_a)
    assert rest_resp.status_code == 200
    rest_body = rest_resp.json()
    assert rest_body["provenance"]["status"] == "ESTIMATED"
    assert rest_body["engine_source"] != "tavily_live_web_intelligence"
    if rest_body["engine_source"] == "internal_static_reference_fallback":
        assert "fallback" in rest_body["provenance"]["source"].lower()
        assert rest_body["provenance"]["reproducibility"]["live_web_search_used"] is False

    # 5. /restoration/plan without parcel -> UNAVAILABLE + English message
    rest_empty = client.get("/api/restoration/plan", headers=headers_b)
    assert rest_empty.status_code == 200
    assert rest_empty.json()["provenance"]["status"] == "UNAVAILABLE"
    assert rest_empty.json()["message"] == "No parcel available for this user."
