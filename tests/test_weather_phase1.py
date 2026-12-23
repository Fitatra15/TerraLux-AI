"""
Phase 1 — Tests du moteur météo et des risques sanitaires.
Les appels réseau sont remplacés par des fichiers (monkeypatch) : on vérifie
le câblage des routes, la structure des réponses et la limitation à 16 jours.
"""
from fastapi.testclient import TestClient

from app.main import app
from app.db import SessionLocal
from app.models import Parcel
import app.weather_service as ws

client = TestClient(app)


def _owned_parcel_id(user_id: str) -> str:
    db = SessionLocal()
    try:
        p = Parcel(
            user_id=user_id,
            name="Phase 1 Weather Parcel",
            latitude=-13.2,
            longitude=49.05,
            country="MDG",
            region="Diana",
            area_ha=3.0,
        )
        db.add(p)
        db.commit()
        db.refresh(p)
        return p.id
    finally:
        db.close()


def test_weather_current_returns_structure(monkeypatch):
    def fake_current(lat, lon, days=7):
        return {
            "data_mode": "live",
            "current": {"temperature_c": 27.4, "relative_humidity_pct": 84},
            "forecast_days": [{"date": "2026-12-09", "rain_mm": 4.0}],
            "soil_moisture": {"sport_lis_percentile": 55.0, "is_drought_alert": False},
        }

    monkeypatch.setattr(ws, "get_current_and_forecast", fake_current)
    monkeypatch.setattr(
        "app.realtime_weather.get_realtime_soil_moisture_sport_lis",
        lambda lat, lon: {"sport_lis_percentile": 55.0},
    )
    resp = client.get("/api/weather/current", params={"lat": -13.2, "lng": 49.05})
    assert resp.status_code == 200
    data = resp.json()
    assert data["current"]["temperature_c"] == 27.4
    assert "soil_moisture" in data


def test_weather_reference_uses_parcel_coordinates(monkeypatch, user_a):
    user_a_id, headers_a = user_a
    captured = {}

    def fake_reference(lat, lon):
        captured["lat"], captured["lon"] = lat, lon
        return {
            "data_mode": "live",
            "period": {"start": "2025-12-04", "end": "2026-12-04"},
            "total_rain_mm": 1820.5,
            "mean_temperature_c": 26.9,
            "mean_relative_humidity_pct": 82.0,
            "dry_days_lt_1mm": 96,
            "wet_days_ge_10mm": 61,
        }

    monkeypatch.setattr(ws, "get_reference_12_months", fake_reference)
    resp = client.get("/api/weather/reference", params={"parcel_id": _owned_parcel_id(user_a_id)}, headers=headers_a)
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_rain_mm"] == 1820.5
    assert captured["lat"] is not None


def test_weather_forecast_clamps_to_16_days(monkeypatch, user_a):
    user_a_id, headers_a = user_a
    captured = {}

    def fake_forecast(lat, lon, days=16):
        captured["days"] = days
        return {"forecast_days": [{"date": f"2026-12-{10+i}"} for i in range(days)]}

    monkeypatch.setattr(ws, "get_current_and_forecast", fake_forecast)
    resp = client.get(
        "/api/weather/forecast", params={"parcel_id": _owned_parcel_id(user_a_id), "days": 40}, headers=headers_a
    )
    # Query bornée ge=1, le=16 côté FastAPI : 40 renvoie 422 (validation) ou est ramené à 16.
    assert resp.status_code in (200, 422)
    if resp.status_code == 200:
        assert captured["days"] <= 16


def test_disease_risks_are_rule_based_and_structured(monkeypatch, user_a):
    user_a_id, headers_a = user_a
    monkeypatch.setattr(
        ws,
        "get_recent_environment",
        lambda lat, lon, days=14: {
            "mean_temperature_c": 25.5,
            "mean_relative_humidity_pct": 91.0,
            "humid_days_rh_ge_90pct": 4,
            "period": {"start": "2026-11-20", "end": "2026-12-04"},
        },
    )
    resp = client.get(f"/api/parcels/{_owned_parcel_id(user_a_id)}/diseases", headers=headers_a)
    assert resp.status_code == 200
    risks = resp.json()
    assert len(risks) >= 1
    for risk in risks:
        assert risk["risk_level"] in ("low", "medium", "high")
        assert 0.0 <= risk["confidence"] <= 1.0
        assert risk.get("reason")
        assert risk.get("source")


def test_stage_brief_limits_long_horizon_and_shows_window(monkeypatch, user_a):
    user_a_id, headers_a = user_a
    monkeypatch.setattr(
        ws,
        "get_reference_12_months",
        lambda lat, lon: {
            "data_mode": "live",
            "total_rain_mm": 1700.0,
            "mean_temperature_c": 27.0,
            "mean_relative_humidity_pct": 83.0,
            "period": {"start": "2025-12-04", "end": "2026-12-04"},
        },
    )
    resp = client.get(
        "/api/weather/stage-brief",
        params={"parcel_id": _owned_parcel_id(user_a_id), "stage": "flowering"},
        headers=headers_a,
    )
    assert resp.status_code == 200
    brief = resp.json()
    assert brief["stage"]
    assert "temperature_c" in brief["agronomic_window"]
    assert brief["known_risks"]
    assert "16" in brief["forecast_limit_note"]
    assert brief["reference_12m"]["total_rain_mm"] == 1700.0


def test_photo_upload_supports_leaf_and_soil_types(user_a):
    import io
    from PIL import Image

    user_a_id, headers_a = user_a
    pid = _owned_parcel_id(user_a_id)
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), color=(110, 82, 48)).save(buf, format="JPEG")
    valid_jpeg = buf.getvalue()

    resp = client.post(
        f"/parcels/{pid}/photo",
        files={"file": ("soil.jpg", valid_jpeg, "image/jpeg")},
        data={"photo_type": "soil", "caption": "Topsoil, 0–20 cm"},
        headers=headers_a,
    )
    assert resp.status_code == 200, resp.text
    item = resp.json()
    assert item["photo_type"] == "soil"
    assert item["caption"] == "Topsoil, 0–20 cm"

    listing = client.get(f"/parcels/{pid}/photos", headers=headers_a)
    assert listing.status_code == 200
    photos = listing.json()
    assert any(p["photo_type"] == "soil" for p in photos)


def test_phase1_and_phase3_private_routes_enforce_auth_and_ownership(user_a, user_b):
    user_a_id, headers_a = user_a
    _, headers_b = user_b
    pid_a = _owned_parcel_id(user_a_id)

    private_gets = [
        f"/api/weather/forecast?parcel_id={pid_a}",
        f"/api/weather/reference?parcel_id={pid_a}",
        f"/api/weather/stage-brief?parcel_id={pid_a}&stage=flowering",
        f"/api/reforestation/plan?parcel_id={pid_a}",
        f"/api/tourism/attractions?parcel_id={pid_a}",
        f"/api/parcels/{pid_a}/gps-check",
        f"/api/parcels/{pid_a}/diseases",
    ]
    for url in private_gets:
        assert client.get(url).status_code == 401, f"Anonymous access must be 401: {url}"
        assert client.get(url, headers=headers_b).status_code == 403, f"Foreign access must be 403: {url}"
        # Sanity check: unauthenticated /weather/current (no parcel_id) remains accessible
    assert client.get("/api/reforestation/species?country=MDG").status_code == 200
