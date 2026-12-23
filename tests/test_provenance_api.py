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
