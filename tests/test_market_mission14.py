"""Mission 1.4 — Market Intelligence tests.

Covers live quote normalization/cache, ESTIMATED reference band separation, FX adapter
and fallback labels, economics integration, and IDOR isolation.
"""
from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Parcel, Plant

client = TestClient(app)


class _Resp:
    def __init__(self, code, payload):
        self.status_code = code
        self._p = payload

    def json(self):
        return self._p


def _register(prefix: str):
    email = f"mkt_{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    pw = "StrongPassword123!"
    assert client.post("/api/auth/register", json={"email": email, "password": pw}).status_code == 201
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return r.json()["user_id"], {"Authorization": f"Bearer {r.json()['access_token']}"}


def _make_parcel(headers):
    r = client.post(
        "/api/parcels",
        headers=headers,
        json={"name": "Market Parcel", "latitude": 49.602, "longitude": 6.122, "area_ha": 4.0},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------------------------------------------------------------------
# Live quote adapter
# ---------------------------------------------------------------------

def test_live_price_real_parse_and_cache(tmp_path: Path, monkeypatch):
    from app import market_service as ms

    monkeypatch.setattr(ms, "MARKET_API_BASE_URL", "https://market.example.test")
    monkeypatch.setattr(ms, "MARKET_API_KEY", "")

    calls = {"n": 0}

    def fake_get(url, params=None, headers=None, timeout=None):
        calls["n"] += 1
        return _Resp(200, {"price": 320.5, "currency": "EUR", "unit": "tonne", "date": "2026-12-24"})

    first = ms.fetch_live_price("Winter wheat", country="LUX", cache_dir=tmp_path, getter=fake_get)
    assert first["data_status"] == "REAL"
    assert first["quote"]["price"] == pytest.approx(320.5)
    assert first["quote"]["currency"] == "EUR"

    second = ms.fetch_live_price("Winter wheat", country="LUX", cache_dir=tmp_path, getter=fake_get)
    assert second["data_status"] == "REAL"
    assert second["cache_hit"] is True
    assert calls["n"] == 1


def test_live_price_unavailable_without_provider_or_payload(tmp_path: Path, monkeypatch):
    from app import market_service as ms

    monkeypatch.setattr(ms, "MARKET_API_BASE_URL", "")
    off = ms.fetch_live_price("Rice", cache_dir=tmp_path)
    assert off["data_status"] == "UNAVAILABLE"
    assert off["quote"] is None
    assert off["configured"] is False

    monkeypatch.setattr(ms, "MARKET_API_BASE_URL", "https://market.example.test")
    bad = ms.fetch_live_price("Rice", cache_dir=tmp_path, getter=lambda **k: _Resp(200, {"unexpected": True}))
    assert bad["data_status"] == "UNAVAILABLE"
    assert bad["quote"] is None


def test_quote_separates_real_live_from_estimated_band(monkeypatch):
    from app import market_service as ms

    def fake_live(product_key, *, country=None, getter=None, **kwargs):
        return {
            "data_status": "REAL",
            "quote": {"price": 330.0, "currency": "EUR", "unit": "tonne", "source_url": "https://x/q"},
            "configured": True,
            "error": None,
        }

    monkeypatch.setattr(ms, "fetch_live_price", fake_live)
    db = SessionLocal()
    try:
        plant = db.query(Plant).first()
        quote = ms.get_crop_price_quote(plant, "LUX", include_estimate=True)
        assert quote["data_status"] == "REAL"
        assert quote["live_quote"]["price"] == pytest.approx(330.0)
        assert quote["estimate_band"]["data_status"] == "ESTIMATED"
        statuses = {p["status"] for p in quote["provenance"]}
        assert statuses == {"REAL", "ESTIMATED"}

        quote_no_est = ms.get_crop_price_quote(plant, "LUX", include_estimate=False)
        assert quote_no_est["estimate_band"] is None
    finally:
        db.close()


# ---------------------------------------------------------------------
# FX adapter
# ---------------------------------------------------------------------

def test_fx_real_feed_and_estimated_static_fallback(tmp_path: Path, monkeypatch):
    from app import market_service as ms

    def fake_get(url, params=None, headers=None, timeout=None):
        return _Resp(200, {"rates": {"MGA": 4950.2, "USD": 1.08}, "time_last_update_utc": "2026-12-24"})

    real = ms.fetch_fx_rate("EUR", "MGA", cache_dir=tmp_path, getter=fake_get)
    assert real["data_status"] == "REAL"
    assert real["rate"] == pytest.approx(4950.2)

    monkeypatch.setattr(ms, "FX_API_BASE_URL", "")
    est = ms.fetch_fx_rate("EUR", "MGA", cache_dir=tmp_path / "fallback")
    assert est["data_status"] == "ESTIMATED"
    assert est["provider"] == "static_internal_reference_table"

    unsupported = ms.fetch_fx_rate("EUR", "JPY", cache_dir=tmp_path / "unsupported")
    assert unsupported["data_status"] == "UNAVAILABLE"


# ---------------------------------------------------------------------
# API surface and security
# ---------------------------------------------------------------------

def test_fx_endpoint_requires_auth():
    assert client.get("/api/market/fx?base=EUR&target=MGA").status_code == 401


def test_market_prices_endpoint_owner_scoped_and_honest(monkeypatch):
    _, headers_a = _register("prices")
    parcel_id = _make_parcel(headers_a)
    _, headers_b = _register("prices_b")

    db = SessionLocal()
    try:
        plant = db.query(Plant).filter(Plant.name_fr == "Blé d'hiver").first()
        crop_id = str(plant.id) if plant else None
    finally:
        db.close()

    r = client.get(f"/api/parcels/{parcel_id}/market/prices?crop_id={crop_id}", headers=headers_a)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["data_status"] in {"REAL", "ESTIMATED", "UNAVAILABLE"}
    # Without a configured provider the ESTIMATED band must be explicit, never REAL.
    if not body["provider_configured"]:
        assert body["data_status"] == "ESTIMATED"
        assert body["live_quote"] is None
        assert body["estimate_band"]["data_status"] == "ESTIMATED"

    assert client.get(f"/api/parcels/{parcel_id}/market/prices", headers=headers_b).status_code == 403
    assert client.get(f"/api/parcels/{parcel_id}/market/prices").status_code == 401


def test_economics_live_prices_flag_attaches_quote_block():
    _, headers = _register("econ")
    parcel_id = _make_parcel(headers)
    r = client.get(f"/api/parcels/{parcel_id}/economics?live_prices=true", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["live_prices_enabled"] is True
    assert body["data_status"] == "ESTIMATED"
    for item in body["crops_economics"]:
        assert "market_quote" in item


def test_assess_market_risk_rejects_unknown_parcel():
    from app.economics import assess_market_risk
    db = SessionLocal()
    try:
        with pytest.raises(ValueError):
            assess_market_risk("nonexistent-parcel-id", "Riz pluvial", db)
    finally:
        db.close()
