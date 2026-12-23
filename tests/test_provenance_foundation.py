"""
Tests for Mission 0.6 unified provenance & traceability foundation (`app/provenance.py`).
"""
from app.provenance import (
    DataStatus,
    ProvenanceRecord,
    build_module_provenance_catalog,
    build_provenance,
    map_legacy_data_mode,
)


def test_legacy_data_mode_mapping():
    assert map_legacy_data_mode("live") == DataStatus.REAL
    assert map_legacy_data_mode("observed") == DataStatus.REAL
    assert map_legacy_data_mode("reference_catalog") == DataStatus.ESTIMATED
    assert map_legacy_data_mode("rule-engine-local") == DataStatus.ESTIMATED
    assert map_legacy_data_mode("estimate") == DataStatus.ESTIMATED
    assert map_legacy_data_mode("demo") == DataStatus.SIMULATED
    assert map_legacy_data_mode("simulated") == DataStatus.SIMULATED
    assert map_legacy_data_mode("degraded") == DataStatus.UNAVAILABLE
    assert map_legacy_data_mode("not_deployed") == DataStatus.UNAVAILABLE
    assert map_legacy_data_mode(None) == DataStatus.UNAVAILABLE
    assert map_legacy_data_mode("unknown_custom_mode") == DataStatus.UNAVAILABLE


def test_build_provenance_stamps_utc_and_validates_fields():
    rec = build_provenance(
        source="Open-Meteo Forecast API",
        status=DataStatus.REAL,
        method="remote_weather_api",
        resolution="daily up to 16 days",
        geographic_coverage="Global",
        limitations=["Capped at 16 days."],
        model_or_method_version="weather_service-v1",
        stamp_now=True,
    )
    assert isinstance(rec, ProvenanceRecord)
    assert rec.status == DataStatus.REAL
    assert rec.acquired_at is not None and "T" in rec.acquired_at
    assert rec.model_or_method_version == "weather_service-v1"


def test_module_provenance_catalog_enforces_scientific_honesty():
    catalog = build_module_provenance_catalog()
    expected_keys = {
        "weather_current_forecast",
        "climate_reference_12m",
        "soil_profile",
        "crop_recommendations",
        "disease_watch",
        "leaf_vision_image_qa",
        "leaf_vision_disease_model",
        "economics_and_market",
        "reforestation_biomass",
        "resilience_passport",
        "rupture_simulation",
    }
    assert expected_keys <= set(catalog.keys())

    # Critical honesty invariants: never mislabel estimates/simulations/unavailable as REAL
    assert catalog["soil_profile"]["status"] == "ESTIMATED"
    assert catalog["crop_recommendations"]["status"] == "ESTIMATED"
    assert catalog["disease_watch"]["status"] == "ESTIMATED"
    assert catalog["economics_and_market"]["status"] == "ESTIMATED"
    assert catalog["reforestation_biomass"]["status"] == "ESTIMATED"
    assert catalog["resilience_passport"]["status"] == "ESTIMATED"
    assert catalog["rupture_simulation"]["status"] == "SIMULATED"
    assert catalog["leaf_vision_disease_model"]["status"] == "UNAVAILABLE"

    for key, entry in catalog.items():
        assert entry["source"], f"{key} missing source"
        assert entry["method"], f"{key} missing method"
        assert entry["status"] in {"REAL", "ESTIMATED", "SIMULATED", "UNAVAILABLE"}
        assert entry["uncertainty"], f"{key} missing uncertainty statement"
        assert len(entry["limitations"]) >= 1, f"{key} missing limitations"
