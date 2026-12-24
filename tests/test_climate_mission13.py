"""Mission 1.3 — Climate Intelligence tests (GDD, ET0 water balance, anomalies, alerts).

Pure arithmetic is deterministic; network access is replaced by injected responses.
"""
from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _register(prefix: str):
    email = f"clim_{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    pw = "StrongPassword123!"
    assert client.post("/api/auth/register", json={"email": email, "password": pw}).status_code == 201
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return r.json()["user_id"], {"Authorization": f"Bearer {r.json()['access_token']}"}


def _make_parcel(headers):
    r = client.post(
        "/api/parcels",
        headers=headers,
        json={"name": "Clim Parcel", "latitude": -12.28, "longitude": 49.29, "area_ha": 6.0},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------------------------------------------------------------------
# Pure science
# ---------------------------------------------------------------------

def test_gdd_simple_base_method():
    from app.climate_service import daily_gdd
    assert daily_gdd(30.0, 20.0, 10.0) == pytest.approx(15.0)
    assert daily_gdd(18.0, 10.0, 10.0) == pytest.approx(4.0)
    assert daily_gdd(8.0, 2.0, 10.0) == 0.0


def test_hargreaves_et0_positive_for_hot_dry_day():
    from app.climate_service import hargreaves_et0
    et0 = hargreaves_et0(32.0, 18.0, -12.0, 6)
    assert et0 > 0.5
    assert hargreaves_et0(10.0, 10.0, -12.0, 6) == 0.0


def test_water_balance_deficit_dry_spell_and_surplus_wet_spell():
    from app.climate_service import water_balance_series
    dry = [
        {"date": f"2026-{6 + (d // 28):02d}-{(d % 28) + 1:02d}", "tmax_c": 30.0, "tmin_c": 20.0, "rain_mm": 0.0}
        for d in range(1, 61)
    ]
    result = water_balance_series(dry, lat=-12.0)
    assert result["cumulative_deficit_mm"] > 20.0
    assert result["final_storage_mm"] < result["field_capacity_mm"]

    wet = [
        {"date": f"2026-{6 + (d // 28):02d}-{(d % 28) + 1:02d}", "tmax_c": 26.0, "tmin_c": 18.0, "rain_mm": 25.0}
        for d in range(1, 15)
    ]
    wet_result = water_balance_series(wet, lat=-12.0)
    assert wet_result["cumulative_surplus_mm"] > 0.0


# ---------------------------------------------------------------------
# Fetcher with injected responses
# ---------------------------------------------------------------------

def _nasa_payload(n_days: int = 40, rain_zero: bool = False, frost: bool = False):
    tmax, tmin, rain, rh = {}, {}, {}, {}
    for i in range(n_days):
        key = f"2026{(i % 12) + 1:02d}{(i % 28) + 1:02d}"
        tmax[key] = 28.0
        tmin[key] = 18.0
        rain[key] = 0.2 if rain_zero else 6.0
        rh[key] = 75.0
    if frost:
        tmin["20260610"] = 0.5
        tmax["20260610"] = 6.0
    return {"properties": {"parameter": {"T2M_MAX": tmax, "T2M_MIN": tmin, "PRECTOTCORR": rain, "RH2M": rh}}}


class _Resp:
    def __init__(self, code, payload):
        self.status_code = code
        self._p = payload

    def json(self):
        return self._p


def test_fetcher_real_parse_cache_and_failure(tmp_path: Path):
    from app import climate_service as cs

    calls = {"n": 0}

    def fake_get(url, params=None, timeout=None):
        calls["n"] += 1
        return _Resp(200, _nasa_payload())

    first = cs.fetch_nasa_power_daily(-12.28, 49.29, days=40, cache_dir=tmp_path, getter=fake_get)
    assert first["data_status"] == "REAL"
    assert first["days_observed"] == 40
    assert calls["n"] == 1

    second = cs.fetch_nasa_power_daily(-12.28, 49.29, days=40, cache_dir=tmp_path, getter=fake_get)
    assert second["data_status"] == "REAL"
    assert second["cache_hit"] is True
    assert calls["n"] == 1

    def fail_get(url, params=None, timeout=None):
        return _Resp(500, {})

    bad = cs.fetch_nasa_power_daily(-12.28, 49.29, days=40, cache_dir=tmp_path / "bad", getter=fail_get, max_retries=0)
    assert bad["data_status"] == "UNAVAILABLE"
    assert bad["daily"] == []

def test_alerts_frost_drought_and_provenance_status():
    from app import climate_service as cs

    series = _nasa_payload(n_days=40, rain_zero=True)["properties"]["parameter"]
    daily = [
        {
            "date": f"2026-06-{i + 1:02d}",
            "tmax_c": series["T2M_MAX"][k],
            "tmin_c": series["T2M_MIN"][k],
            "rain_mm": series["PRECTOTCORR"][k],
        }
        for i, k in enumerate(sorted(series["T2M_MIN"]))
    ]
    # Inject a frost day under a 10°C base
    daily[10]["tmin_c"] = 0.5
    daily[10]["tmax_c"] = 6.0

    result = cs.climate_alerts(daily, base_temp_c=10.0)
    assert result["status"] == "REAL"
    types = {a["type"] for a in result["alerts"]}
    assert "frost_chill" in types
    assert "agricultural_drought" in types
    for alert in result["alerts"]:
        assert alert["evidence"]


# ---------------------------------------------------------------------
# API surface
# ---------------------------------------------------------------------

def _patch_real_series(monkeypatch, days: int = 40, rain_zero: bool = False):
    from app import climate_service as cs

    def fake_fetch(lat, lon, *, days=365, **kwargs):
        payload = _nasa_payload(n_days=days, rain_zero=rain_zero)["properties"]["parameter"]
        daily = [
            {
                "date": f"2026-06-{i + 1:02d}",
                "tmax_c": payload["T2M_MAX"][k],
                "tmin_c": payload["T2M_MIN"][k],
                "rain_mm": payload["PRECTOTCORR"][k],
                "rh_pct": 75.0,
            }
            for i, k in enumerate(sorted(payload["T2M_MIN"]))
        ]
        return {"data_status": "REAL", "daily": daily, "days_observed": len(daily), "error": None}

    monkeypatch.setattr(cs, "fetch_nasa_power_daily", fake_fetch)


def test_climate_endpoints_real_payloads_and_owner_isolation(monkeypatch):
    _patch_real_series(monkeypatch)
    _, headers_a = _register("api")
    parcel_id = _make_parcel(headers_a)
    _, headers_b = _register("other")

    gdd = client.get(f"/api/parcels/{parcel_id}/climate/gdd", headers=headers_a)
    assert gdd.status_code == 200, gdd.text
    assert gdd.json()["data_status"] == "REAL"
    assert gdd.json()["cumulative_gdd"] > 0

    wb = client.get(f"/api/parcels/{parcel_id}/climate/water-balance", headers=headers_a)
    assert wb.status_code == 200
    assert wb.json()["data_status"] == "REAL"
    assert "cumulative_deficit_mm" in wb.json()

    an = client.get(f"/api/parcels/{parcel_id}/climate/anomalies", headers=headers_a)
    assert an.status_code == 200
    assert an.json()["status"] == "REAL"

    al = client.get(f"/api/parcels/{parcel_id}/climate/alerts", headers=headers_a)
    assert al.status_code == 200
    assert al.json()["status"] == "REAL"
    assert isinstance(al.json()["alerts"], list)

    assert client.get(f"/api/parcels/{parcel_id}/climate/gdd", headers=headers_b).status_code == 403
    assert client.get(f"/api/parcels/{parcel_id}/climate/gdd").status_code == 401


def test_climate_endpoints_honest_unavailable_when_upstream_down(monkeypatch):
    from app import climate_service as cs

    def fake_down(lat, lon, *, days=365, **kwargs):
        return {"data_status": "UNAVAILABLE", "daily": [], "error": "HTTP 503", "days_observed": 0}

    monkeypatch.setattr(cs, "fetch_nasa_power_daily", fake_down)
    _, headers = _register("down")
    parcel_id = _make_parcel(headers)

    gdd = client.get(f"/api/parcels/{parcel_id}/climate/gdd", headers=headers)
    assert gdd.status_code == 200
    assert gdd.json()["data_status"] == "UNAVAILABLE"
    assert gdd.json()["gdd"] is None
    wb = client.get(f"/api/parcels/{parcel_id}/climate/water-balance", headers=headers)
    assert wb.json()["data_status"] == "UNAVAILABLE"
    assert wb.json()["water_balance"] is None
