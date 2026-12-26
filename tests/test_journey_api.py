"""Public cinematic journey API — read-only composition over existing engines.

Honesty contract: every payload exposes a data_status in
{REAL, ESTIMATED, SIMULATED, UNAVAILABLE}; upstream failures degrade to
UNAVAILABLE slices rather than HTTP 500s.
"""
from fastapi.testclient import TestClient

from app.main import app

ALLOWED_STATUS = {"REAL", "ESTIMATED", "SIMULATED", "UNAVAILABLE"}

client = TestClient(app)

ENDPOINTS = [
    "context", "climate", "soil", "recommendation", "farm", "growth", "market",
]


def test_journey_endpoints_public_and_well_formed():
    for endpoint in ENDPOINTS:
        response = client.get(f"/api/journey/{endpoint}")
        assert response.status_code == 200, f"{endpoint} -> {response.status_code}"
        payload = response.json()
        assert isinstance(payload, dict)
        assert payload.get("data_status") in ALLOWED_STATUS, endpoint
        assert isinstance(payload.get("provenance", []), list)


def test_context_exposes_seven_stages_and_demo_parcel():
    payload = client.get("/api/journey/context").json()
    assert len(payload["stages"]) == 7
    assert [stage["index"] for stage in payload["stages"]] == list(range(1, 8))
    parcel = payload["parcel"]
    assert parcel["country"] == "LUX"
    assert -90 < parcel["latitude"] < 90 and -180 < parcel["longitude"] < 180
    assert len(payload["sources"]) >= 3


def test_climate_payload_combines_live_reference_and_alerts():
    payload = client.get("/api/journey/climate").json()
    assert isinstance(payload["current"], dict)
    assert isinstance(payload["forecast_days"], list)
    assert "reference_12m" in payload
    assert isinstance(payload["alerts"], dict)
    assert isinstance(payload["coordinates"]["latitude"], float)


def test_soil_payload_reports_profile_rows_or_degraded_status():
    payload = client.get("/api/journey/soil").json()
    assert isinstance(payload["profile_rows"], list)
    assert payload["data_status"] in ALLOWED_STATUS


def test_recommendation_payload_lists_rankings_or_degrades():
    payload = client.get("/api/journey/recommendation").json()
    assert isinstance(payload["top"], list)
    if payload["top"]:
        top = payload["top"][0]
        assert {"name", "score", "reasons"} <= set(top)
        assert 0 <= top["score"] <= 100


def test_farm_payload_simulates_two_scenarios():
    payload = client.get("/api/journey/farm").json()
    assert payload["data_status"] in {"SIMULATED", "UNAVAILABLE"}
    if payload["data_status"] == "SIMULATED":
        rows = payload["comparison"]["rows"]
        assert len(rows) == 2
        metrics = rows[0]["metrics"]
        assert "yield_t_ha" in metrics
        assert "margin_eur" in metrics


def test_growth_payload_has_twelve_month_timeline_and_compare_rows():
    payload = client.get("/api/journey/growth").json()
    assert payload["data_status"] in {"SIMULATED", "UNAVAILABLE"}
    if payload["data_status"] == "SIMULATED":
        assert len(payload["baseline"]["timeline"]) == 12
        assert len(payload["comparison"]["rows"]) == 2
        first = payload["comparison"]["rows"][0]
        assert "simulated_yield_t_ha" in first
        assert "water_total_mm" in first


def test_market_payload_labels_economic_value_classes():
    payload = client.get("/api/journey/market").json()
    assert payload["economics"].get("data_status") in ALLOWED_STATUS
    assert payload["fx"].get("data_status") in ALLOWED_STATUS
    crops = payload["economics"].get("crops_economics") or []
    for crop in crops:
        for field in ("yield_t_ha", "price_eur_t", "net_margin_eur"):
            assert field in crop
