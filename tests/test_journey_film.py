"""Cinematic film endpoint — data contract, identity consistency and honesty rules.

GET /api/journey/film composes the existing journey slices into the automatic
3D homepage payload. Rules under test:

- one real parcel identity shared by every slice;
- the ordered ten-beat automatic scene list with durations and data bindings;
- REAL / ESTIMATED / SIMULATED / UNAVAILABLE vocabulary preserved;
- unavailable external sources carry an explicit blocker (no fabricated data);
- numeric agronomic fields keep units and plausible ranges.
"""
from fastapi.testclient import TestClient

from app.main import app

ALLOWED = {"REAL", "ESTIMATED", "SIMULATED", "UNAVAILABLE"}
EXPECTED_SCENE_KEYS = [
    "planet", "approach", "parcel", "weather", "soil",
    "recommendation", "farm", "growth", "harvest", "finale",
]
REQUIRED_BINDING_FIELDS = {
    "parcel.latitude", "parcel.longitude", "parcel.area_ha",
    "climate.current.temperature_2m",
    "climate.forecast_days[].rain_mm",
    "climate.forecast_days[].wind_max_kmh",
    "soil.profile_rows[].ph",
    "recommendation.top[0].name", "recommendation.top[].score",
    "farm.comparison.rows[0].metrics.yield_t_ha",
    "growth.baseline.timeline[].stage",
    "growth.baseline.timeline[].root_depth_cm",
    "market.economics.crops_economics[0].expected_yield_t",
    "market.economics.crops_economics[0].price_eur_t",
    "market.economics.crops_economics[0].net_margin_eur",
    "market.fx.rate", "market.risk.risk_level",
}

client = TestClient(app)


def _film():
    return client.get("/api/journey/film").json()


def test_film_endpoint_public_well_formed():
    response = client.get("/api/journey/film")
    assert response.status_code == 200
    payload = response.json()
    assert payload["contract_version"].startswith("cinematic-film-v")
    assert payload["auto_presentation"] is True
    assert payload["visitor_controls"] is False
    assert isinstance(payload["scenes"], list)
    assert isinstance(payload["bindings"], list)
    assert isinstance(payload["slices"], dict)


def test_ten_ordered_automatic_scenes_with_durations():
    payload = _film()
    keys = [scene["key"] for scene in payload["scenes"]]
    assert keys == EXPECTED_SCENE_KEYS
    for index, scene in enumerate(payload["scenes"], start=1):
        assert scene["index"] == index
        assert isinstance(scene["duration_s"], (int, float)) and scene["duration_s"] > 0
        assert scene["slice"] in payload["slices"] or scene["slice"] == "context"
        assert scene["visual_kind"] == "webgl_3d"
        assert scene["title"]


def test_single_parcel_identity_shared_by_all_slices():
    payload = _film()
    identity = payload["parcel_identity"]
    assert identity["country"] == "LUX"
    assert -90 < identity["latitude"] < 90
    assert -180 < identity["longitude"] < 180
    for key, slice_payload in payload["slices"].items():
        assert slice_payload["film_parcel_id"] == identity["parcel_id"], key
        coords = slice_payload["film_coordinates"]
        assert abs(coords["latitude"] - identity["latitude"]) < 1e-9
        assert abs(coords["longitude"] - identity["longitude"]) < 1e-9
    if identity["area_ha"] is not None:
        assert identity["area_ha"] > 0


def test_slice_statuses_use_canonical_vocabulary():
    payload = _film()
    for key, slice_payload in payload["slices"].items():
        assert slice_payload.get("data_status") in ALLOWED, key
    assert set(payload["status_counts"].keys()) == ALLOWED
    assert sum(payload["status_counts"].values()) == len(payload["slices"])


def test_bindings_cover_required_fields_with_units():
    payload = _film()
    bound = {b["backend_field"] for b in payload["bindings"]}
    missing = REQUIRED_BINDING_FIELDS - bound
    assert not missing, f"missing bindings: {missing}"
    for binding in payload["bindings"]:
        assert binding["scene"] in EXPECTED_SCENE_KEYS
        assert binding["visual_property"]
        assert binding["transform"]
        assert binding["unit"]
    # No duplicate (scene, field) mappings.
    pairs = [(b["scene"], b["backend_field"]) for b in payload["bindings"]]
    assert len(pairs) == len(set(pairs))


def test_unavailable_sources_carry_exact_blockers():
    payload = _film()
    gates = {gate["key"]: gate for gate in payload["sources_inventory"]}
    assert gates, "source inventory must be published"
    for gate in gates.values():
        assert gate["data_status"] in ALLOWED
        if gate["data_status"] == "UNAVAILABLE":
            assert gate["blocker"] and len(gate["blocker"]) > 20
        else:
            assert gate["blocker"] is None or gate["blocker"] == ""


def test_missing_live_weather_is_not_invented():
    payload = _film()
    climate = payload["slices"]["climate"]
    gates = {gate["key"]: gate for gate in payload["sources_inventory"]}
    if not climate.get("current") and not climate.get("forecast_days"):
        assert gates["open_meteo_live"]["data_status"] == "UNAVAILABLE"


def test_recommendation_top_keeps_scores_in_range():
    payload = _film()
    top = payload["slices"]["recommendation"].get("top") or []
    for item in top:
        assert item["name"]
        assert 0 <= item["score"] <= 100
        assert isinstance(item.get("reasons"), dict)


def test_growth_timeline_has_twelve_steps_and_known_stages():
    payload = _film()
    baseline = payload["slices"]["growth"].get("baseline") or {}
    timeline = baseline.get("timeline") or []
    allowed_stages = {"germination", "vegetative", "flowering", "maturity"}
    if payload["slices"]["growth"].get("data_status") == "SIMULATED":
        assert len(timeline) == 12
        for step in timeline:
            assert step["stage"] in allowed_stages
            assert 0 <= step["canopy_proxy"] <= 1
            assert step["root_depth_cm"] >= 0
            assert step["rain_mm"] >= 0


def test_market_economics_preserves_price_yield_margin_fields():
    payload = _film()
    economics = payload["slices"]["market"].get("economics") or {}
    crops = economics.get("crops_economics") or []
    for crop in crops:
        for field in ("yield_t_ha", "price_eur_t", "net_margin_eur", "expected_yield_t"):
            assert field in crop
        assert crop["yield_t_ha"] > 0
        assert crop["price_eur_t"] > 0
    fx = payload["slices"]["market"].get("fx") or {}
    assert fx.get("data_status") in ALLOWED


def test_parcel_observations_block_is_well_formed():
    payload = _film()
    obs = payload["observations"]
    assert obs["data_status"] in ALLOWED
    assert isinstance(obs["variables"], list)
    assert isinstance(obs["count"], int)


def test_film_is_deterministic_identity_across_requests():
    first = _film()
    second = _film()
    assert first["parcel_identity"]["parcel_id"] == second["parcel_identity"]["parcel_id"]
    assert [s["key"] for s in first["scenes"]] == [s["key"] for s in second["scenes"]]


def test_units_manifest_covers_scientific_quantities():
    payload = _film()
    units = payload["units"]
    for key in ("coordinates", "area", "temperature", "rainfall", "wind", "yield", "economics"):
        assert key in units and units[key]
