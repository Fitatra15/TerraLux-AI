"""
TerraLux AI — Unified Data Provenance & Traceability Foundation (Mission 0.6)

Reuses and normalizes existing provenance conventions across the repository
(`data_mode`, `source`, `data_sources`, `engine_version`, `price_reference_date`,
`model_info`, `LLMAudit`, `BacktestRun`, `ResiliencePassport`) without introducing
a duplicate persistence table or breaking existing API payloads.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class DataStatus(str, Enum):
    """Canonical scientific provenance status across all TerraLux engines."""

    REAL = "REAL"
    ESTIMATED = "ESTIMATED"
    SIMULATED = "SIMULATED"
    UNAVAILABLE = "UNAVAILABLE"


class ProvenanceRecord(BaseModel):
    """Structured provenance envelope attachable to any observation, estimate, or output."""

    source: str
    status: DataStatus
    acquired_at: Optional[str] = None
    method: str
    resolution: Optional[str] = None
    geographic_coverage: Optional[str] = None
    uncertainty: Optional[str] = None
    limitations: List[str] = Field(default_factory=list)
    model_or_method_version: Optional[str] = None
    reproducibility: Dict[str, Any] = Field(default_factory=dict)


_LEGACY_DATA_MODE_MAP: Dict[str, DataStatus] = {
    "live": DataStatus.REAL,
    "observed": DataStatus.REAL,
    "real": DataStatus.REAL,
    "field_survey": DataStatus.REAL,
    "estimate": DataStatus.ESTIMATED,
    "estimated": DataStatus.ESTIMATED,
    "reference_catalog": DataStatus.ESTIMATED,
    "rule-engine-local": DataStatus.ESTIMATED,
    "rule_based": DataStatus.ESTIMATED,
    "model_prediction": DataStatus.ESTIMATED,
    "demo": DataStatus.SIMULATED,
    "simulated": DataStatus.SIMULATED,
    "simulation": DataStatus.SIMULATED,
    "synthetic": DataStatus.SIMULATED,
    "degraded": DataStatus.UNAVAILABLE,
    "unavailable": DataStatus.UNAVAILABLE,
    "missing": DataStatus.UNAVAILABLE,
    "not_deployed": DataStatus.UNAVAILABLE,
    "model_unavailable": DataStatus.UNAVAILABLE,
}


def map_legacy_data_mode(data_mode: Optional[str]) -> DataStatus:
    """Maps legacy TerraLux `data_mode` strings to the canonical DataStatus enum."""
    if not data_mode:
        return DataStatus.UNAVAILABLE
    return _LEGACY_DATA_MODE_MAP.get(data_mode.strip().lower(), DataStatus.UNAVAILABLE)


def build_provenance(
    *,
    source: str,
    status: DataStatus,
    method: str,
    acquired_at: Optional[str] = None,
    resolution: Optional[str] = None,
    geographic_coverage: Optional[str] = None,
    uncertainty: Optional[str] = None,
    limitations: Optional[List[str]] = None,
    model_or_method_version: Optional[str] = None,
    reproducibility: Optional[Dict[str, Any]] = None,
    stamp_now: bool = False,
) -> ProvenanceRecord:
    """Builds a validated ProvenanceRecord with optional UTC acquisition timestamp."""
    ts = acquired_at
    if ts is None and stamp_now:
        ts = datetime.now(timezone.utc).isoformat()
    return ProvenanceRecord(
        source=source,
        status=status,
        acquired_at=ts,
        method=method,
        resolution=resolution,
        geographic_coverage=geographic_coverage,
        uncertainty=uncertainty,
        limitations=list(limitations or []),
        model_or_method_version=model_or_method_version,
        reproducibility=dict(reproducibility or {}),
    )


def build_module_provenance_catalog() -> Dict[str, Dict[str, Any]]:
    """
    Canonical provenance matrix for current TerraLux modules.
    Ensures UI, APIs, and reports never confuse REAL, ESTIMATED, SIMULATED,
    and UNAVAILABLE outputs.
    """
    catalog = {
        "weather_current_forecast": build_provenance(
            source="Open-Meteo Forecast API (CC BY 4.0)",
            status=DataStatus.REAL,
            method="remote_weather_api_with_16d_cap",
            resolution="Point coordinate, daily up to 16 days",
            geographic_coverage="Global (validated for Luxembourg and Diana, Madagascar)",
            uncertainty="Numerical weather model error increases rapidly beyond day 7; capped at 16 days.",
            limitations=["Falls back to UNAVAILABLE (degraded mode) when upstream API is unreachable."],
            model_or_method_version="weather_service-v1",
        ),
        "climate_reference_12m": build_provenance(
            source="NASA POWER Daily Agroclimatology (public domain)",
            status=DataStatus.REAL,
            method="satellite_reanalysis_rolling_12m_d_minus_4",
            resolution="0.5° × 0.625° grid, daily",
            geographic_coverage="Global",
            uncertainty="Reanalysis grid cell average; may differ from local microclimates.",
            limitations=["Baseline comparison only; not a weather forecast."],
            model_or_method_version="weather_service-v1",
        ),
        "soil_profile": build_provenance(
            source="ISRIC SoilGrids v2.0 (CC BY 4.0)",
            status=DataStatus.ESTIMATED,
            method="digital_soil_mapping_multi_depth_0_30cm",
            resolution="250 m raster grid",
            geographic_coverage="Global",
            uncertainty="Model-predicted soil property maps, not lab-tested parcel soil samples.",
            limitations=["Confirm pH, SOC, and nitrogen with physical laboratory analysis before major amendments."],
            model_or_method_version="soil_intelligence-v1",
        ),
        "crop_recommendations": build_provenance(
            source="FAO ECOCROP + NASA POWER + ISRIC SoilGrids",
            status=DataStatus.ESTIMATED,
            method="weighted_rule_engine",
            resolution="Parcel level (point coordinates)",
            geographic_coverage="Luxembourg and Diana region (Madagascar)",
            uncertainty="Local backtest Top-3 = 91.7% on 24 demo rows; not a statistically validated production guarantee.",
            limitations=["Trial priority ranking only; never guarantees crop yield."],
            model_or_method_version="rules-v2",
        ),
        "disease_watch": build_provenance(
            source="Rule-based weather crop watch (NASA POWER 14d)",
            status=DataStatus.ESTIMATED,
            method="crop_weather_threshold_rules",
            resolution="Parcel level, rolling 14-day window",
            geographic_coverage="Luxembourg and Diana region (Madagascar)",
            uncertainty="Environmental favorability score, not pathogen detection.",
            limitations=["Requires field inspection and confirmation by ASTA (LU) or DRAE (MG)."],
            model_or_method_version="weather_service-v1",
        ),
        "leaf_vision_image_qa": build_provenance(
            source="User-uploaded leaf image (Pillow + NumPy)",
            status=DataStatus.REAL,
            method="laplacian_sharpness_exposure_exg_hsv_screening",
            resolution="Input image native resolution (analyzed up to 512 px)",
            geographic_coverage="Uploaded parcel photo",
            uncertainty="Color-tissue ratios are visual heuristics only, not pathogen identification.",
            limitations=["Does not diagnose diseases."],
            model_or_method_version="cv-pipeline-0.5.0",
        ),
        "leaf_vision_disease_model": build_provenance(
            source="OnnxLeafModelBackend (not currently deployed)",
            status=DataStatus.UNAVAILABLE,
            method="onnx_cpu_image_classification",
            resolution="224 × 224 px (planned)",
            geographic_coverage="Pending validated class manifest",
            uncertainty="No validated weights or held-out field metrics currently deployed.",
            limitations=["Returns status='model_unavailable' until a verified ONNX model artifact is configured."],
            model_or_method_version="pending",
        ),
        "economics_and_market": build_provenance(
            source="2025-2026 indicative reference catalog (Statec/ASTA, INSTAT/DRAE)",
            status=DataStatus.ESTIMATED,
            method="static_price_band_planning_simulation",
            resolution="Country/crop level",
            geographic_coverage="Luxembourg (EUR) and Madagascar (MGA)",
            uncertainty="Fixed indicative FX rate (EUR_TO_MGA=5000) and wide price bands; excludes taxes, insurance, transport.",
            limitations=["Not real-time commodity pricing unless a live market feed is integrated."],
            model_or_method_version="economics-v1",
        ),
        "reforestation_biomass": build_provenance(
            source="Internal ecozone multi-use species catalog",
            status=DataStatus.ESTIMATED,
            method="catalog_mean_tco2_ha_yr_times_estimated_area",
            resolution="Parcel level (12% assumed wooded share)",
            geographic_coverage="Luxembourg and Diana region (Madagascar)",
            uncertainty="Indicative planning estimate only.",
            limitations=["Not certified; carbon credits require a recognized standard (e.g., VCS, Plan Vivo) and external auditor."],
            model_or_method_version="restoration_service-v1",
        ),
        "resilience_passport": build_provenance(
            source="TerraLux internal 4-pillar scoring engine",
            status=DataStatus.ESTIMATED,
            method="weighted_composite_score_with_sha256_integrity_seal",
            resolution="Parcel level",
            geographic_coverage="Luxembourg and Diana region (Madagascar)",
            uncertainty="Internal advisory score band; SHA-256 seal proves document integrity only.",
            limitations=["Not a bank, insurer, or carbon-registry certification."],
            model_or_method_version="rules-v2",
        ),
        "rupture_simulation": build_provenance(
            source="Internal spatial stress propagation model",
            status=DataStatus.SIMULATED,
            method="haversine_scenario_propagation",
            resolution="User parcel set",
            geographic_coverage="User-owned parcels only",
            uncertainty="Scenario simulation, not a deterministic catastrophe forecast.",
            limitations=["Output must always be labeled as a simulation."],
            model_or_method_version="rupture_twin-v1",
        ),
        "eo_spectral_engine": build_provenance(
            source="TerraLux pure-NumPy spectral computation engine (offline/synthetic inputs)",
            status=DataStatus.SIMULATED,
            method="ndvi_ndmi_ndwi_evi_with_scl_qc_and_geojson_masking",
            resolution="10 m (B02/B03/B04/B08) / 20 m native (B11/SCL; explicit resampling policy)",
            geographic_coverage="Validated parcel polygon masks (EPSG:4326)",
            uncertainty="No real Sentinel-2 observations connected yet; test/reference runs are strictly SIMULATED.",
            limitations=[
                "Offline computation foundation only (Mission 1.1-B).",
                "Operational coverage defaults (20% stats, 60% change detection) are not agronomic health proofs.",
            ],
            model_or_method_version="eo-indices-v1.1.0",
        ),
        "eo_sentinel2_acquisition": build_provenance(
            source="Copernicus Data Space Ecosystem (CDSE STAC v1 + Process API)",
            status=DataStatus.UNAVAILABLE,
            method="stac_discovery_public_plus_oauth2_process_api",
            resolution="10 m (B02/B03/B04/B08) / 20 m native (B11/SCL)",
            geographic_coverage="Global (Luxembourg and Diana region)",
            uncertainty="Public STAC scene discovery is live; band acquisition requires Copernicus CDSE OAuth2 credentials.",
            limitations=[
                "Never marks a STAC metadata hit as an acquired or processed observation.",
                "Durable raster preview storage requires S3/MinIO (Mission 0.4); only scalar metrics are persisted in DB.",
            ],
            model_or_method_version="cdse-s2l2a-v1.0.0",
        ),
        "science_literature_layer": build_provenance(
            source="OpenAlex, Crossref, Semantic Scholar, Europe PMC, CORE, DOAJ (metadata/abstracts only)",
            status=DataStatus.ESTIMATED,
            method="provider_connector_canonical_normalization_dedup_index",
            resolution="Record level (publications / datasets)",
            geographic_coverage="Global indexes (coverage varies by source)",
            uncertainty="Index metadata and publisher-provided abstracts; peer-review status not re-verified.",
            limitations=[
                "Full text and paywalled articles are never scraped; links carry licence/access status.",
                "CORE stays UNAVAILABLE until CORE_API_KEY is configured.",
            ],
            model_or_method_version="science-retrieval-v1.0",
        ),
        "science_data_catalog": build_provenance(
            source="NASA POWER, Open-Meteo, SoilGrids, CDSE, GBIF, World Bank WDI, local FAO ECOCROP mirror",
            status=DataStatus.ESTIMATED,
            method="provider_independent_catalogue_with_health_reliability_ledger",
            resolution="Mixed: point grids, national aggregates and local descriptors",
            geographic_coverage="Global (selected domains); operational status evaluated per source",
            uncertainty="Source availability, quotas and coverage gaps vary; failed calls are reported UNAVAILABLE.",
            limitations=["No dataset value is fabricated when a connector is unreachable."],
            model_or_method_version="science-catalog-v1.0",
        ),
        "knowledge_engine": build_provenance(
            source="FAO ECOCROP mirror + ISRIC SoilGrids + NASA POWER + curated reference register",
            status=DataStatus.ESTIMATED,
            method="structured_profile_fused_site_context_advisory_blocks",
            resolution="Parcel level",
            geographic_coverage="Luxembourg and Diana region (Madagascar); global catalogue extension ready",
            uncertainty="Rule-based adaptation; missing local variety and calibration data are listed explicitly.",
            limitations=["No fertilizer/pesticide dosage or certified prescription advice."],
            model_or_method_version="knowledge-engine-v1.0",
        ),
        "growth_twin_3d": build_provenance(
            source="Process-based GDD phenology and three-layer soil-water balance heuristic",
            status=DataStatus.SIMULATED,
            method="monthly_gdd_bucket_water_balance_scenario_simulation",
            resolution="Parcel-level monthly scenario",
            geographic_coverage="User-owned parcels",
            uncertainty="Heuristic simulation with labelled constants; not a calibrated agronomic model.",
            limitations=[
                "Yield/water/profit figures are comparative scenario outputs, not predictions.",
                "Field trials and local data are required before any recommendation decision.",
            ],
            model_or_method_version="crop-growth-twin-v1.0",
        ),
    }
    return {k: v.model_dump() for k, v in catalog.items()}


def _db_scheme(database_url: Optional[str]) -> str:
    """Extracts database backend scheme only (never leaks host, user, or password)."""
    if not database_url:
        return "unknown"
    raw = str(database_url).strip().lower()
    if raw.startswith("sqlite"):
        return "sqlite"
    if raw.startswith("postgres"):
        return "postgresql"
    return "other"


def build_weather_current_provenance(weather_payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Builds an honest, runtime-accurate ProvenanceRecord for GET /api/weather/current.
    Maps actual `data_mode` ('live' -> REAL, 'degraded'/missing -> UNAVAILABLE) and
    never invents timestamps or coordinates.
    """
    raw_mode = weather_payload.get("data_mode")
    status = map_legacy_data_mode(raw_mode)
    fetched_at = weather_payload.get("fetched_at") or None
    coords = weather_payload.get("coordinates") if isinstance(weather_payload.get("coordinates"), dict) else None
    fc_days = weather_payload.get("forecast_days")
    days_count = len(fc_days) if isinstance(fc_days, list) else 0
    source = str(weather_payload.get("source") or "Open-Meteo Forecast API (source unreported)")

    limitations = ["Forecast horizon capped at 16 days; degraded mode returns empty data when upstream is unreachable."]
    uncertainty = (
        "Numerical weather model error grows beyond day 7."
        if status == DataStatus.REAL
        else "Upstream weather data unavailable; no observation or forecast was synthesized."
    )
    return build_provenance(
        source=source,
        status=status,
        acquired_at=fetched_at,
        method="remote_weather_api_with_16d_cap",
        resolution=f"Point coordinate, {days_count} daily step(s)" if days_count else "Point coordinate, daily (up to 16 days)",
        geographic_coverage=(
            f"lat={coords.get('latitude')}, lng={coords.get('longitude')}"
            if coords and coords.get("latitude") is not None and coords.get("longitude") is not None
            else None
        ),
        uncertainty=uncertainty,
        limitations=limitations,
        model_or_method_version="weather_service-v1",
        reproducibility={"data_mode": raw_mode, "forecast_days_returned": days_count},
    ).model_dump()


def build_weather_reference_provenance(ref_payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Provenance for GET /api/weather/reference (NASA POWER rolling 12-month baseline).
    Maps `live` -> REAL, `degraded`/missing -> UNAVAILABLE.
    """
    raw_mode = ref_payload.get("data_mode")
    status = map_legacy_data_mode(raw_mode)
    period = ref_payload.get("period") if isinstance(ref_payload.get("period"), dict) else {}
    period_str = f"{period.get('start')} to {period.get('end')}" if period.get("start") and period.get("end") else None
    source = str(ref_payload.get("source") or "NASA POWER Daily Agroclimatology (source unreported)")
    uncertainty = (
        "Satellite reanalysis grid cell average (0.5° × 0.625°); not a weather forecast or on-site gauge."
        if status == DataStatus.REAL
        else "NASA POWER climate reference unavailable; no baseline values were invented."
    )
    return build_provenance(
        source=source,
        status=status,
        acquired_at=None,
        method="satellite_reanalysis_rolling_12m_d_minus_4",
        resolution="0.5° × 0.625° grid, daily",
        geographic_coverage=f"Rolling 12-month window ({period_str})" if period_str else None,
        uncertainty=uncertainty,
        limitations=["Historical reference baseline only; never a deterministic forecast."],
        model_or_method_version="weather_service-v1",
        reproducibility={
            "data_mode": raw_mode,
            "period": period or None,
            "days_observed": ref_payload.get("days_observed"),
        },
    ).model_dump()


def build_disease_watch_provenance(env_payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Provenance for GET /api/parcels/{id}/diseases (rule-based weather crop watch).
    Always ESTIMATED (environmental favorability rules, never a pathogen test)
    or UNAVAILABLE when upstream recent climate observations are missing.
    """
    env_mode = env_payload.get("data_mode")
    has_obs = (
        env_payload.get("mean_temperature_c") is not None
        or env_payload.get("mean_relative_humidity_pct") is not None
    )
    if env_mode == "degraded" or not has_obs:
        status = DataStatus.UNAVAILABLE
        uncertainty = "Recent climate observations unavailable; disease-watch rules cannot be evaluated reliably."
    else:
        status = DataStatus.ESTIMATED
        uncertainty = "Rule-based environmental favorability score, not confirmed pathogen detection."

    period = env_payload.get("period") if isinstance(env_payload.get("period"), dict) else {}
    period_str = f"{period.get('start')} to {period.get('end')}" if period.get("start") and period.get("end") else None
    source = str(env_payload.get("source") or "Rule-based weather crop watch (NASA POWER 14d)")
    return build_provenance(
        source=source,
        status=status,
        acquired_at=None,
        method="crop_weather_threshold_rules",
        resolution="Parcel level, rolling 14-day window",
        geographic_coverage=period_str,
        uncertainty=uncertainty,
        limitations=[
            "Not a certified phytosanitary diagnosis.",
            "Confirm in the field and consult ASTA (Luxembourg) or DRAE (Madagascar) before treatment.",
        ],
        model_or_method_version="weather_service-v1",
        reproducibility={"env_data_mode": env_mode, "period": period or None},
    ).model_dump()


def build_reforestation_plan_provenance(plan_payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Provenance for GET /api/reforestation/plan (multi-use catalog + internal biomass estimate).
    Always ESTIMATED — never certified carbon credits or field-measured biomass.
    """
    country = plan_payload.get("country")
    area_ha = plan_payload.get("area_ha")
    planted_ha = plan_payload.get("planted_area_ha_estimate")
    return build_provenance(
        source="TerraLux internal ecozone multi-use species catalog",
        status=DataStatus.ESTIMATED,
        acquired_at=None,
        method="catalog_mean_tco2_ha_yr_times_estimated_area",
        resolution="Parcel-level planning estimate (12% assumed companion-tree share)",
        geographic_coverage=str(country) if country else None,
        uncertainty="Indicative planning estimate; actual survival, growth, and biomass depend on local site conditions.",
        limitations=[
            "Not certified; carbon credits require a recognized standard (e.g., VCS, Plan Vivo) and external auditor.",
            "Species selection should be checked against local land-tenure and protected-species rules.",
        ],
        model_or_method_version="restoration_service-v1",
        reproducibility={
            "data_mode": plan_payload.get("data_mode"),
            "area_ha": area_ha,
            "planted_area_ha_estimate": planted_ha,
        },
    ).model_dump()


def build_passport_provenance(passport_obj: Any) -> Dict[str, Any]:
    """
    Provenance for GET/POST /api/passport/{parcel_id}.
    Always ESTIMATED — internal composite score; SHA-256 proves document integrity only.
    """
    sources_raw = getattr(passport_obj, "data_sources", None)
    if isinstance(sources_raw, list) and sources_raw:
        source_str = ", ".join(str(s) for s in sources_raw)
    else:
        source_str = "TerraLux internal 4-pillar engine (source list unavailable)"
    issued_at = getattr(passport_obj, "issued_at", None)
    issued_iso = issued_at.isoformat() if hasattr(issued_at, "isoformat") else (str(issued_at) if issued_at else None)
    engine_ver = getattr(passport_obj, "engine_version", None) or "unknown"
    content_hash = getattr(passport_obj, "content_hash", None)
    return build_provenance(
        source=source_str,
        status=DataStatus.ESTIMATED,
        acquired_at=issued_iso,
        method="weighted_composite_score_with_sha256_integrity_seal",
        resolution="Parcel level (4-pillar composite)",
        geographic_coverage="Single registered parcel",
        uncertainty="Internal advisory score band; not externally audited or bankable.",
        limitations=[
            "SHA-256 seal proves document integrity only, not legal title authenticity or external certification.",
            "Requires independent review by a bank, insurer, or carbon registry for financing use.",
        ],
        model_or_method_version=str(engine_ver),
        reproducibility={
            "engine_version": str(engine_ver),
            "content_hash_prefix": str(content_hash)[:12] if content_hash else None,
        },
    ).model_dump()


def build_rupture_simulation_provenance(sim_payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Provenance for POST /api/rupture/simulate.
    Always SIMULATED — spatial stress propagation scenario, never a real-world measurement.
    """
    return build_provenance(
        source="TerraLux internal spatial stress propagation model",
        status=DataStatus.SIMULATED,
        acquired_at=datetime.now(timezone.utc).isoformat(),
        method="haversine_scenario_propagation",
        resolution="User-owned parcel graph (15 km interaction radius)",
        geographic_coverage=str(sim_payload.get("region") or sim_payload.get("country") or "Unspecified"),
        uncertainty="Hypothetical stress scenario; does not predict exact failure dates or real-world yields.",
        limitations=[
            "Output is a scenario simulation, not an empirical observation or catastrophe forecast.",
            "Parameters are restricted strictly to the authenticated user's parcels.",
        ],
        model_or_method_version="rupture_twin-v1",
        reproducibility={
            "simulation_id": sim_payload.get("simulation_id"),
            "stress_type": sim_payload.get("stress_type"),
            "duration_days": sim_payload.get("duration_days"),
        },
    ).model_dump()


def build_soil_profile_provenance(soil_payload: Dict[str, Any], *, has_db_profile: bool, depths_present: List[str]) -> Dict[str, Any]:
    """
    Provenance for GET /api/parcels/{id}/soil.
    Always ESTIMATED: even stored SoilGrids v2.0 maps are model predictions, never lab samples.
    When no DB row exists, regional fallback defaults are explicitly disclosed.
    """
    if has_db_profile:
        source = "ISRIC SoilGrids v2.0 stored profile (CC BY 4.0)"
        uncertainty = "Digital soil mapping model estimate (250 m raster); not a laboratory soil test for this parcel."
        limitations = [
            "Confirm pH, organic carbon, and nitrogen with physical lab analysis before major amendments.",
            "Missing deeper horizons use scaled approximations of the surface layer.",
        ]
    else:
        source = "TerraLux regional soil fallback defaults (no parcel-specific SoilGrids profile stored)"
        uncertainty = "High uncertainty: generic regional defaults used because no parcel soil record is stored in the database."
        limitations = [
            "Values are regional fallback defaults, not parcel-level SoilGrids queries or lab measurements.",
            "Physical soil sampling or live SoilGrids ingestion is required before agronomic decisions.",
        ]
    return build_provenance(
        source=source,
        status=DataStatus.ESTIMATED,
        acquired_at=None,
        method="weighted_multi_depth_soil_richness_index",
        resolution="250 m raster grid (0-30 cm)" if has_db_profile else "Regional default (country-level fallback)",
        geographic_coverage=str(soil_payload.get("wrb_class") or "Unknown soil class"),
        uncertainty=uncertainty,
        limitations=limitations,
        model_or_method_version="soil_intelligence-v1",
        reproducibility={
            "has_db_profile": has_db_profile,
            "depths_present": list(depths_present),
            "weights": {"0-5cm": 0.50, "5-15cm": 0.30, "15-30cm": 0.20},
        },
    ).model_dump()


def build_recommendation_provenance(parcel_id: str, engine_version: str, top3_count: int) -> Dict[str, Any]:
    """
    Provenance for GET /api/parcels/{id}/recommendation.
    Always ESTIMATED: combines multiple sources (FAO ECOCROP + NASA POWER + SoilGrids/defaults)
    inside a weighted rule engine. Never marks the composite output as REAL.
    """
    return build_provenance(
        source="Weighted rule engine combining FAO ECOCROP, NASA POWER, and ISRIC SoilGrids (or defaults)",
        status=DataStatus.ESTIMATED,
        acquired_at=None,
        method="weighted_agronomic_suitability_scoring",
        resolution="Parcel level (point coordinates)",
        geographic_coverage="Single registered parcel",
        uncertainty="Local demo backtest Top-3 = 91.7% on 24 rows (Top-1 = 20.8%); not a statistically validated production guarantee.",
        limitations=[
            "Composite ranking combines heterogeneous inputs of differing provenance (external climate, estimated soil, static crop thresholds).",
            "Trial priority ranking only — never guarantees yield or profitability.",
        ],
        model_or_method_version=engine_version,
        reproducibility={
            "parcel_id": parcel_id,
            "engine_version": engine_version,
            "top_n_returned": top3_count,
            "component_sources": ["NASA POWER", "ISRIC SoilGrids (or regional default)", "FAO ECOCROP"],
        },
    ).model_dump()


def build_economics_provenance(econ_payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Provenance for GET /api/parcels/{id}/economics.
    Always ESTIMATED: uses static 2025-2026 indicative price bands and fixed EUR/MGA FX rate.
    """
    country = econ_payload.get("country")
    ref_date = econ_payload.get("price_reference_date")
    return build_provenance(
        source="TerraLux 2025-2026 indicative reference catalog (Statec/ASTA, INSTAT/DRAE references)",
        status=DataStatus.ESTIMATED,
        acquired_at=None,
        method="static_price_band_margin_calculation",
        resolution="Country/crop reference scaled by registered parcel area",
        geographic_coverage=str(country) if country else None,
        uncertainty="Indicative ±15% price band and fixed FX rate (EUR_TO_MGA=5000); not live commodity quotations.",
        limitations=[
            "Excludes taxes, insurance, transport, storage losses, quality grades, and FX fluctuations.",
            "Confirm current local market prices before any financial or commercial commitment.",
            f"Reference period: {ref_date or 'unspecified'}.",
        ],
        model_or_method_version="economics-v1",
        reproducibility={
            "price_reference_date": ref_date,
            "currency": econ_payload.get("currency"),
            "area_ha": econ_payload.get("area_ha"),
            "prices_are_internal_estimate": True,
        },
    ).model_dump()


def build_dynamic_restoration_provenance(plan_payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Provenance for GET /api/restoration/plan (dynamic engine).
    Always ESTIMATED: mixes candidate species pool with either live Tavily search
    or internal static reference fallback. Never marks fallback snippets as live web search.
    """
    engine_source = str(plan_payload.get("engine_source") or "unavailable")
    is_live_tavily = engine_source == "tavily_live_api"
    soil_ctx = plan_payload.get("soil_context") if isinstance(plan_payload.get("soil_context"), dict) else {}
    has_soil_db = bool(soil_ctx.get("has_db_profile", False))

    if is_live_tavily:
        source = "Tavily live web search + internal regional species pool + SoilGrids/default soil context"
        uncertainty = "Web snippets retrieved dynamically; species ranking still uses internal compatibility heuristics."
        limitations = [
            "Web search snippets are not peer-reviewed planting permits.",
            "Soil context uses regional defaults when no parcel SoilGrids profile is stored." if not has_soil_db else "SoilGrids values are 250 m model estimates, not lab samples.",
            "Biomass/carbon figures are indicative estimates, not certified credits.",
        ]
    else:
        source = "Internal static agroforestry reference fallback (Tavily live search unavailable/unconfigured)"
        uncertainty = "Static reference snippets matched against an internal candidate list; not a live web query."
        limitations = [
            "Tavily API key is not configured or live web search failed; fallback reference entries were used.",
            "Soil context uses regional defaults when no parcel SoilGrids profile is stored." if not has_soil_db else "SoilGrids values are 250 m model estimates, not lab samples.",
            "Not certified; verify protected-species and land-tenure rules locally.",
        ]

    parcel_info = plan_payload.get("parcel") if isinstance(plan_payload.get("parcel"), dict) else {}
    return build_provenance(
        source=source,
        status=DataStatus.ESTIMATED,
        acquired_at=datetime.now(timezone.utc).isoformat() if is_live_tavily else None,
        method="tavily_search_plus_rule_ranking" if is_live_tavily else "static_reference_fallback_plus_rule_ranking",
        resolution="Parcel level (region/eco-zone candidate pool)",
        geographic_coverage=str(parcel_info.get("country") or "Unspecified"),
        uncertainty=uncertainty,
        limitations=limitations,
        model_or_method_version="dynamic_engine-v1",
        reproducibility={
            "engine_source": engine_source,
            "live_web_search_used": is_live_tavily,
            "has_soil_db_profile": has_soil_db,
            "query_used": plan_payload.get("query_used"),
        },
    ).model_dump()


def build_runtime_provenance_report() -> Dict[str, Any]:
    """
    Returns an honest, runtime-aware provenance report for GET /api/system/provenance.
    Exposes zero secrets, credentials, internal URLs, or personal user data.
    """
    import os
    from app.config import settings
    from app.leaf_diagnosis import get_model_status

    groq_configured = bool(settings.GROQ_API_KEY or os.getenv("GROQ_API_KEY"))
    openai_configured = bool(settings.OPENAI_API_KEY or os.getenv("OPENAI_API_KEY"))
    ollama_configured = bool(settings.OLLAMA_URL or os.getenv("OLLAMA_URL") or os.getenv("OLLAMA_HOST"))
    tavily_configured = bool(settings.TAVILY_API_KEY or os.getenv("TAVILY_API_KEY"))

    llm_provider = (
        "groq" if groq_configured
        else ("openai" if openai_configured else ("ollama" if ollama_configured else "rule-engine-local"))
    )
    llm_external_configured = groq_configured or openai_configured or ollama_configured

    cv_status = get_model_status()
    cv_loaded = cv_status.get("status") == "loaded"

    db_backend = _db_scheme(settings.DATABASE_URL)
    storage_backend = settings.STORAGE_BACKEND

    catalog = build_module_provenance_catalog()

    # Override leaf CV model entry with genuine live deployment state
    if cv_loaded:
        catalog["leaf_vision_disease_model"] = build_provenance(
            source=f"{cv_status.get('name')} ({cv_status.get('dataset_provenance') or 'provenance undocumented'})",
            status=DataStatus.ESTIMATED,
            method="onnx_cpu_image_classification",
            resolution="Configured ONNX input tensor",
            geographic_coverage="Restricted to manifest validated_classes",
            uncertainty="Probabilistic model prediction; field verification required.",
            limitations=["Not a certified phytosanitary diagnosis."],
            model_or_method_version=str(cv_status.get("version") or "unknown"),
            reproducibility={
                "backend": cv_status.get("backend"),
                "architecture": cv_status.get("architecture"),
                "pipeline_version": cv_status.get("pipeline_version"),
                "eval_metrics": cv_status.get("eval_metrics"),
            },
        ).model_dump()

    module_runtime_meta: Dict[str, Dict[str, Any]] = {
        "weather_current_forecast": {
            "implemented": True,
            "operational_state": "operational",
            "data_currency": "current",
            "source_connected": True,
        },
        "climate_reference_12m": {
            "implemented": True,
            "operational_state": "operational",
            "data_currency": "historical",
            "source_connected": True,
        },
        "soil_profile": {
            "implemented": True,
            "operational_state": "operational",
            "data_currency": "estimated",
            "source_connected": True,
        },
        "crop_recommendations": {
            "implemented": True,
            "operational_state": "experimental",
            "data_currency": "estimated",
            "source_connected": True,
        },
        "disease_watch": {
            "implemented": True,
            "operational_state": "operational",
            "data_currency": "estimated",
            "source_connected": True,
        },
        "leaf_vision_image_qa": {
            "implemented": True,
            "operational_state": "operational",
            "data_currency": "current",
            "source_connected": True,
        },
        "leaf_vision_disease_model": {
            "implemented": True,
            "operational_state": "operational" if cv_loaded else "unavailable",
            "data_currency": "estimated" if cv_loaded else "unavailable",
            "source_connected": cv_loaded,
        },
        "economics_and_market": {
            "implemented": True,
            "operational_state": "experimental",
            "data_currency": "estimated",
            "source_connected": tavily_configured,
        },
        "reforestation_biomass": {
            "implemented": True,
            "operational_state": "experimental",
            "data_currency": "estimated",
            "source_connected": True,
        },
        "resilience_passport": {
            "implemented": True,
            "operational_state": "experimental",
            "data_currency": "estimated",
            "source_connected": True,
        },
        "rupture_simulation": {
            "implemented": True,
            "operational_state": "experimental",
            "data_currency": "simulated",
            "source_connected": False,
        },
        "science_literature_layer": {
            "implemented": True,
            "operational_state": "experimental",
            "data_currency": "estimated",
            "source_connected": True,
        },
        "science_data_catalog": {
            "implemented": True,
            "operational_state": "experimental",
            "data_currency": "estimated",
            "source_connected": True,
        },
        "knowledge_engine": {
            "implemented": True,
            "operational_state": "experimental",
            "data_currency": "estimated",
            "source_connected": True,
        },
        "growth_twin_3d": {
            "implemented": True,
            "operational_state": "experimental",
            "data_currency": "simulated",
            "source_connected": False,
        },
    }

    modules: Dict[str, Dict[str, Any]] = {}
    status_summary: Dict[str, int] = {s.value: 0 for s in DataStatus}

    for key, prov in catalog.items():
        meta = module_runtime_meta.get(key, {
            "implemented": True,
            "operational_state": "experimental",
            "data_currency": "unavailable",
            "source_connected": False,
        })
        st = prov["status"]
        status_summary[st] = status_summary.get(st, 0) + 1
        modules[key] = {
            **meta,
            "data_status": st,
            "provenance": prov,
        }

    return {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "runtime_environment": {
            "database_backend": db_backend,
            "database_persistent_production_ready": db_backend == "postgresql",
            "storage_backend": storage_backend,
            "storage_durable_cloud_configured": storage_backend == "s3",
            "llm_provider": llm_provider,
            "llm_external_configured": llm_external_configured,
            "tavily_search_configured": tavily_configured,
            "leaf_cv_model_status": cv_status.get("status"),
            "leaf_cv_pipeline_version": cv_status.get("pipeline_version"),
        },
        "status_summary": status_summary,
        "modules": modules,
        "policy_notes": [
            "Only genuinely observed or live upstream readings are tagged REAL.",
            "Rule-based scores, SoilGrids maps, and catalog benchmarks are tagged ESTIMATED.",
            "Scenario propagation outputs are tagged SIMULATED.",
            "Undeployed ML models and unreachable upstream feeds are tagged UNAVAILABLE.",
        ],
    }
