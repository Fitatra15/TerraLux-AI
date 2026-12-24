"""Mission 1.1-F — Sentinel-1 SAR foundation tests.

The connector must expose honest readiness metadata only: no network call,
no backscatter numbers, no fabricated availability.
"""
from fastapi.testclient import TestClient

from app.main import app
from app.eo.connectors.s1_radar import describe_s1_readiness, is_s1_configured, S1_BLOCKERS

client = TestClient(app)


def test_s1_readiness_is_honestly_unavailable():
    descriptor = describe_s1_readiness()
    assert descriptor["sar_ready"] is False
    assert descriptor["configured"] is False
    assert descriptor["sar_status"] == "UNAVAILABLE"
    assert descriptor["collection"] == "sentinel-1-grd"
    assert descriptor["required_bands"] == ["VV", "VH"]
    assert len(descriptor["blockers"]) == len(S1_BLOCKERS) >= 3
    assert descriptor["provenance"]["status"] == "UNAVAILABLE"
    # No numeric SAR measurements may be present in the descriptor.
    banned = ("vv_db", "vh_db", "backscatter_mean", "rtc")
    assert not any(key in descriptor for key in banned)


def test_is_s1_configured_false_without_processor():
    assert is_s1_configured() is False


def test_eo_status_exposes_sar_readiness(auth_headers):
    anonymous = client.get("/api/eo/status")
    assert anonymous.status_code == 401

    resp = client.get("/api/eo/status", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    s1 = body["sentinel1_sar"]
    assert s1["sar_ready"] is False
    assert s1["sar_status"] == "UNAVAILABLE"
    assert isinstance(s1["blockers"], list) and s1["blockers"]
