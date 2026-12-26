"""TerraLux-AI public cinematic journey backend.

Read-only composition layer that reuses existing scientific services and engines
for the Luxembourg demonstration parcel. No new agronomic model is introduced:
- climate_service / weather_service  -> REAL Open-Meteo + NASA POWER data
- soilgrids_client + SoilProfile rows -> REAL soil evidence
- app.engine.get_recommendation       -> ESTIMATED rule-engine ranking
- digital_twin.simulator/growth       -> SIMULATED scenario projections
- economics / market_service          -> ESTIMATED reference economics; live
  quote only when a provider is configured, otherwise explicitly labelled.

Every payload carries a ``data_status`` and ``provenance`` entries using the
shared REAL / ESTIMATED / SIMULATED / UNAVAILABLE vocabulary.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models import Parcel, SoilProfile
from app.provenance import DataStatus, build_provenance

logger = logging.getLogger("terralux.journey")

JOURNEY_COORDINATES = {"latitude": 49.6116, "longitude": 6.1319, "country": "LUX"}

STAGES = [
    {"key": "earth", "index": 1, "title": "Earth observation",
     "subtitle": "From the planetary globe to Luxembourg's fields."},
    {"key": "satellite", "index": 2, "title": "Satellite intelligence",
     "subtitle": "Parcels, vegetation signatures and field structure."},
    {"key": "climate", "index": 3, "title": "Climate intelligence",
     "subtitle": "Temperature, water and seasonality for the selected location."},
    {"key": "crops", "index": 4, "title": "Crop recommendation",
     "subtitle": "Suitability scoring from soil, climate and rotation evidence."},
    {"key": "farm", "index": 5, "title": "Digital farm",
     "subtitle": "Parcel layout, soil layers and irrigation scenarios."},
    {"key": "growth", "index": 6, "title": "Crop growth simulation",
     "subtitle": "Phenology, roots, soil moisture and water stress over a season."},
    {"key": "market", "index": 7, "title": "Market intelligence",
     "subtitle": "Yield, price band, costs and indicative margin."},
]


def select_demo_parcel(db: Session) -> Optional[Parcel]:
    """Pick the Luxembourg demonstration parcel with the richest local record."""
    lux = db.query(Parcel).filter(Parcel.country == "LUX")
    parcel = lux.filter(Parcel.name.ilike("%esch%")).first()
    if parcel is None:
        parcel = lux.order_by(Parcel.latitude.asc()).first()
    if parcel is None:
        parcel = db.query(Parcel).order_by(Parcel.latitude.asc()).first()
    return parcel


def _dump_provenance(records: List[Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for record in records:
        try:
            out.append(record.model_dump())
        except AttributeError:
            out.append(dict(record))
    return out


def get_context(db: Session) -> Dict[str, Any]:
    parcel = select_demo_parcel(db)
    provenance = []
    parcel_payload: Dict[str, Any] = {
        "available": parcel is not None,
        "name": getattr(parcel, "name", None) or "Luxembourg demonstration site",
        "country": getattr(parcel, "country", None) or "LUX",
        "region_natural": getattr(parcel, "region_natural", None),
        "canton": getattr(parcel, "canton", None),
        "area_ha": getattr(parcel, "area_ha", None),
        "elevation_m": getattr(parcel, "elevation_m", None),
        "slope_pct": getattr(parcel, "slope_pct", None),
        "latitude": getattr(parcel, "latitude", None) or JOURNEY_COORDINATES["latitude"],
        "longitude": getattr(parcel, "longitude", None) or JOURNEY_COORDINATES["longitude"],
    }
    if parcel is not None:
        provenance.append(build_provenance(
            source="Seeded Luxembourg demonstration parcel (local SQLite record)",
            status=DataStatus.REAL,
            method="demo_seed_record",
            uncertainty="Reference parcel for the public journey; not a privately owned farm.",
            limitations=["Parcel coordinates are demonstration points, not a commissioned survey."],
            model_or_method_version="seed-v1",
        ))
    else:
        parcel_payload["latitude"] = JOURNEY_COORDINATES["latitude"]
        parcel_payload["longitude"] = JOURNEY_COORDINATES["longitude"]
        provenance.append(build_provenance(
            source="Fixed Luxembourg reference coordinates (49.6116 N, 6.1319 E)",
            status=DataStatus.ESTIMATED,
            method="geographic_reference",
            limitations=["No parcel record available; downstream modules use reference constants."],
        ))

    return {
        "journey": "TerraLux agricultural intelligence chain",
        "stages": STAGES,
        "parcel": parcel_payload,
        "coordinates": JOURNEY_COORDINATES,
        "data_status": "REAL" if parcel is not None else "ESTIMATED",
        "provenance": _dump_provenance(provenance),
        "sources": [
            "Open-Meteo public forecast API (no key)",
            "NASA POWER agroclimatology daily series (D-4 lag)",
            "ISRIC SoilGrids v2.0 (CC BY 4.0)",
            "FAO ECOCROP reference catalog",
            "TerraLux rule-engine v2, digital-twin water/growth model",
        ],
    }


def get_climate(db: Session, parcel: Optional[Parcel]) -> Dict[str, Any]:
    lat = getattr(parcel, "latitude", None) or JOURNEY_COORDINATES["latitude"]
    lon = getattr(parcel, "longitude", None) or JOURNEY_COORDINATES["longitude"]
    provenance: List[Any] = []

    live: Dict[str, Any] = {}
    try:
        from app.weather_service import get_current_and_forecast
        live = get_current_and_forecast(lat, lon, days=16)
        live_status = DataStatus.REAL if live.get("data_mode") == "live" else DataStatus.UNAVAILABLE
        provenance.append(build_provenance(
            source=live.get("source", "Open-Meteo forecast API"),
            status=live_status,
            method="open_meteo_current_forecast",
            acquired_at=live.get("fetched_at"),
            geographic_coverage=f"{lat:.4f}, {lon:.4f}",
            uncertainty="Grid-point model analysis; local topography can shift values.",
            limitations=[live.get("horizon_note", "Forecast capped at 16 days.")],
            model_or_method_version="open-meteo-adapter-v1",
        ))
    except Exception as exc:  # pragma: no cover - network degradation path
        logger.warning("Journey live weather degraded: %s", exc)
        live = {"data_mode": "degraded", "current": {}, "forecast_days": []}

    reference: Dict[str, Any] = {}
    try:
        from app.weather_service import get_reference_12_months
        reference = get_reference_12_months(lat, lon)
        ref_status = DataStatus.REAL if reference.get("data_mode") == "live" else DataStatus.UNAVAILABLE
        provenance.append(build_provenance(
            source=reference.get("source", "NASA POWER 12-month reference"),
            status=ref_status,
            method="nasa_power_reference_12m",
            uncertainty="0.5° reanalysis grid; not station measurements.",
            limitations=["Reference climatology, not a forecast."],
            model_or_method_version="nasa-power-adapter-v1",
        ))
    except Exception as exc:  # pragma: no cover
        logger.warning("Journey climate reference degraded: %s", exc)
        reference = {"data_mode": "degraded"}

    series: Dict[str, Any] = {}
    gdd: Dict[str, Any] = {}
    balance: Dict[str, Any] = {}
    anomalies: Dict[str, Any] = {"status": "UNAVAILABLE"}
    alerts: Dict[str, Any] = {"status": "UNAVAILABLE", "alerts": []}
    try:
        from app.climate_service import (
            fetch_nasa_power_daily, gdd_series, water_balance_series,
            recent_anomalies, climate_alerts,
        )
        series = fetch_nasa_power_daily(lat, lon, days=365)
        daily = series.get("daily", [])
        if daily:
            gdd = gdd_series(daily, 10.0)
            balance = water_balance_series(daily, lat)
            anomalies = recent_anomalies(daily, recent_days=30)
            alerts = climate_alerts(daily, tropical=False)
        series_status = DataStatus(series.get("data_status", "UNAVAILABLE"))
        provenance.append(build_provenance(
            source=series.get("source", "NASA POWER daily agroclimatology"),
            status=series_status,
            method="nasa_power_daily_gdd_water_balance",
            acquired_at=series.get("fetched_at"),
            resolution="0.5° × 0.625° reanalysis grid",
            geographic_coverage=f"{lat:.4f}, {lon:.4f}",
            limitations=series.get("limitations", []),
            model_or_method_version="climate-service-v1.3",
        ))
    except Exception as exc:  # pragma: no cover
        logger.warning("Journey climate series degraded: %s", exc)

    return {
        "coordinates": {"latitude": lat, "longitude": lon},
        "current": live.get("current", {}),
        "forecast_days": live.get("forecast_days", []),
        "short_term_alerts": live.get("short_term_alerts", []),
        "reference_12m": reference,
        "gdd": gdd,
        "water_balance": balance,
        "anomalies": anomalies,
        "alerts": alerts,
        "days_observed": series.get("days_observed", 0),
        "data_status": "REAL" if any(
            p["status"] == DataStatus.REAL.value for p in _dump_provenance(provenance)
        ) else "ESTIMATED",
        "provenance": _dump_provenance(provenance),
    }


def get_soil(db: Session, parcel: Optional[Parcel]) -> Dict[str, Any]:
    lat = getattr(parcel, "latitude", None) or JOURNEY_COORDINATES["latitude"]
    lon = getattr(parcel, "longitude", None) or JOURNEY_COORDINATES["longitude"]
    provenance: List[Any] = []

    rows: List[Dict[str, Any]] = []
    if parcel is not None:
        profiles = (
            db.query(SoilProfile)
            .filter(SoilProfile.parcel_id == parcel.id)
            .order_by(SoilProfile.depth_cm.asc())
            .all()
        )
        for p in profiles:
            rows.append({
                "depth_cm": p.depth_cm,
                "ph": p.ph, "clay_pct": p.clay, "sand_pct": p.sand, "silt_pct": p.silt,
                "soc_pct": p.soc, "nitrogen": p.nitrogen, "cec": p.cec,
                "wrb_class": p.wrb_class, "richness_index": p.richness_index,
                "source": p.source, "uncertainty": p.uncertainty,
            })
        if rows:
            provenance.append(build_provenance(
                source="SoilGrids-derived seed profiles (demo parcel record)",
                status=DataStatus.REAL,
                method="soil_profile_table",
                uncertainty="250 m grid estimates downscaled to the demo point.",
                limitations=["Lab sampling required before fertiliser prescriptions."],
                model_or_method_version="soil-seed-v1",
            ))

    soilgrids: Dict[str, Any] = {}
    try:
        from app.soilgrids_client import fetch_soilgrids_point, topsoil_summary
        soilgrids = fetch_soilgrids_point(lat, lon)
        soilgrids["topsoil"] = topsoil_summary(soilgrids)
        sg_status = DataStatus(soilgrids.get("data_status", "UNAVAILABLE"))
        provenance.append(build_provenance(
            source=soilgrids.get("source", "ISRIC SoilGrids v2.0"),
            status=sg_status,
            method="soilgrids_point_extraction",
            acquired_at=soilgrids.get("fetched_at"),
            resolution="250 m grid",
            geographic_coverage=f"{lat:.4f}, {lon:.4f}",
            limitations=soilgrids.get("limitations", []),
            model_or_method_version="soilgrids-adapter-v1",
        ))
    except Exception as exc:  # pragma: no cover
        logger.warning("Journey SoilGrids degraded: %s", exc)
        soilgrids = {"data_status": "UNAVAILABLE", "limitations": ["SoilGrids service unreachable."]}

    return {
        "coordinates": {"latitude": lat, "longitude": lon},
        "profile_rows": rows,
        "soilgrids": soilgrids,
        "data_status": "REAL" if rows or soilgrids.get("data_status") == "REAL" else "UNAVAILABLE",
        "provenance": _dump_provenance(provenance),
    }


def get_recommendation(db: Session, parcel: Optional[Parcel]) -> Dict[str, Any]:
    provenance: List[Any] = []
    items: List[Dict[str, Any]] = []
    engine_version = "unavailable"

    if parcel is not None:
        try:
            from app.engine import get_recommendation
            recs = get_recommendation(parcel.id, db)
            for item in recs:
                data = item.model_dump() if hasattr(item, "model_dump") else dict(item)
                items.append(data)
            engine_version = "rules-v2"
            provenance.append(build_provenance(
                source="TerraLux recommendation engine (climate 40% · soil 30% · rotation 30%)",
                status=DataStatus.ESTIMATED,
                method="multicriteria_rule_score",
                uncertainty="Suitability score; not a yield guarantee or economic certification.",
                limitations=[
                    "Scores use reference crop ranges and parcel-level snapshots; local variety trials are still required.",
                ],
                model_or_method_version=engine_version,
            ))
        except Exception as exc:  # pragma: no cover - empty catalog / degraded DB
            logger.warning("Journey recommendation degraded: %s", exc)
            items = []
            provenance.append(build_provenance(
                source="Recommendation engine",
                status=DataStatus.UNAVAILABLE,
                method="multicriteria_rule_score",
                limitations=[f"Engine response unavailable: {type(exc).__name__}"],
            ))

    soil = get_soil(db, parcel)
    climate = get_climate(db, parcel)

    return {
        "parcel_id": getattr(parcel, "id", None),
        "engine_version": engine_version,
        "top": items,
        "soil_snapshot": soil,
        "climate_snapshot": {
            "current": climate.get("current", {}),
            "reference_12m": climate.get("reference_12m", {}),
        },
        "data_status": "ESTIMATED" if items else "UNAVAILABLE",
        "provenance": _dump_provenance(provenance),
    }


def get_farm(db: Session, parcel: Optional[Parcel]) -> Dict[str, Any]:
    provenance: List[Any] = []
    payload: Dict[str, Any] = {"baseline": None, "drought": None, "comparison": None,
                              "data_status": "UNAVAILABLE"}
    if parcel is None:
        provenance.append(build_provenance(
            source="Digital farm scenario model",
            status=DataStatus.UNAVAILABLE,
            method="twin_water_balance",
            limitations=["No parcel record for scenario initialization."],
        ))
        payload["provenance"] = _dump_provenance(provenance)
        return payload

    try:
        from app.digital_twin.simulator import run_scenario, compare_scenarios
        baseline = run_scenario(parcel, db, "baseline", name="Baseline rainfed parcel")
        drought = run_scenario(parcel, db, "drought", name="Drought stress scenario")
        comparison = compare_scenarios([baseline, drought])
        payload.update({
            "baseline": baseline,
            "drought": drought,
            "comparison": comparison,
            "data_status": "SIMULATED",
        })
        provenance.extend(baseline.get("provenance", []))
        provenance.append(build_provenance(
            source="Digital twin monthly water-balance simulator",
            status=DataStatus.SIMULATED,
            method="bucket_water_balance_gdd",
            uncertainty="Heuristic what-if projection; not a field measurement.",
            limitations=comparison.get("disclaimer", []) if isinstance(comparison.get("disclaimer"), list)
            else ["Scenario figures are projections, not certified yields."],
            model_or_method_version="twin-simulator-v1.0",
        ))
    except Exception as exc:  # pragma: no cover
        logger.warning("Journey farm scenario degraded: %s", exc)
        provenance.append(build_provenance(
            source="Digital twin simulator",
            status=DataStatus.UNAVAILABLE,
            method="twin_water_balance",
            limitations=[f"Scenario engine unavailable: {type(exc).__name__}"],
        ))

    payload["provenance"] = _dump_provenance(provenance)
    return payload


def get_growth(db: Session, parcel: Optional[Parcel]) -> Dict[str, Any]:
    provenance: List[Any] = []
    payload: Dict[str, Any] = {"baseline": None, "irrigated": None, "comparison": None,
                               "data_status": "UNAVAILABLE"}
    if parcel is None:
        provenance.append(build_provenance(
            source="Crop growth digital twin",
            status=DataStatus.UNAVAILABLE,
            method="gdd_phenology_three_layer_water_balance",
            limitations=["No parcel record for growth initialization."],
        ))
        payload["provenance"] = _dump_provenance(provenance)
        return payload

    try:
        from app.digital_twin.growth import run_growth_scenario, compare_scenarios
        baseline_scenario = {
            "scenario_name": "Rainfed baseline",
            "irrigation_enabled": False,
            "planting_month": 3,
        }
        irrigated_scenario = {
            "scenario_name": "Irrigated support",
            "irrigation_enabled": True,
            "irrigation_events_per_month": 2,
            "planting_month": 3,
        }
        baseline = run_growth_scenario(parcel, db, baseline_scenario)
        irrigated = run_growth_scenario(parcel, db, irrigated_scenario)
        comparison = compare_scenarios(parcel, db, [baseline_scenario, irrigated_scenario])
        payload.update({
            "baseline": baseline,
            "irrigated": irrigated,
            "comparison": comparison,
            "data_status": "SIMULATED",
        })
        provenance.append(baseline.get("provenance", {}))
        provenance.append(build_provenance(
            source="Growth twin phenology model (seed → harvest)",
            status=DataStatus.SIMULATED,
            method="gdd_phenology_root_proxy",
            uncertainty="Visual phenology proxies; roots and canopy are not biometric measurements.",
            limitations=[baseline.get("disclaimer", "SIMULATED exploration output.")],
            model_or_method_version=baseline.get("provenance", {}).get("model_or_method_version",
                                                                       "crop-growth-twin-v1.0"),
        ))
    except Exception as exc:  # pragma: no cover
        logger.warning("Journey growth scenario degraded: %s", exc)
        provenance.append(build_provenance(
            source="Growth twin",
            status=DataStatus.UNAVAILABLE,
            method="gdd_phenology",
            limitations=[f"Growth engine unavailable: {type(exc).__name__}"],
        ))

    payload["provenance"] = _dump_provenance(provenance)
    return payload


def get_market(db: Session, parcel: Optional[Parcel]) -> Dict[str, Any]:
    provenance: List[Any] = []
    payload: Dict[str, Any] = {"economics": None, "risk": None, "fx": None,
                               "data_status": "UNAVAILABLE"}
    if parcel is None:
        provenance.append(build_provenance(
            source="Market economics module",
            status=DataStatus.UNAVAILABLE,
            method="indicative_economics",
            limitations=["No parcel record for economic calculation."],
        ))
        payload["provenance"] = _dump_provenance(provenance)
        return payload

    economics: Dict[str, Any] = {}
    try:
        from app.economics import calculate_expected_yield
        economics = calculate_expected_yield(parcel.id, db, live_prices=True)
        if economics.get("parcel_found", True) and not economics.get("error"):
            provenance.append(build_provenance(
                source="FAO ECOCROP reference economics band; Statec/MoA indicative context",
                status=DataStatus.ESTIMATED,
                method="yield_band_reference_price_cost",
                uncertainty="Indicative margins; prices must be confirmed against current local markets.",
                limitations=economics.get("sources", []),
                model_or_method_version="economics-v1.4",
            ))
    except Exception as exc:  # pragma: no cover
        logger.warning("Journey economics degraded: %s", exc)
        economics = {"data_status": "UNAVAILABLE", "error": type(exc).__name__}

    top_name = None
    items = economics.get("crops_economics") or []
    if items:
        top_name = items[0].get("crop_name")
    risk: Dict[str, Any] = {}
    if top_name:
        try:
            from app.economics import assess_market_risk
            risk = assess_market_risk(parcel.id, top_name, db)
            provenance.append(build_provenance(
                source="Indicative market-risk reference table",
                status=DataStatus(risk.get("data_status", "ESTIMATED")),
                method="risk_rule_band",
                limitations=risk.get("sources", []),
                model_or_method_version="market-risk-v1.4",
            ))
        except Exception as exc:  # pragma: no cover
            logger.warning("Journey market risk degraded: %s", exc)
            risk = {"data_status": "UNAVAILABLE", "error": type(exc).__name__}

    fx: Dict[str, Any] = {}
    try:
        from app.market_service import fetch_fx_rate
        fx = fetch_fx_rate("EUR", "MGA")
        provenance.append(build_provenance(
            source=fx.get("provider") or "FX reference",
            status=DataStatus(fx.get("data_status", "UNAVAILABLE")),
            method="fx_spot_adapter" if fx.get("data_status") == "REAL" else "static_reference_table",
            acquired_at=fx.get("quote_timestamp") or fx.get("fetched_at"),
            limitations=["No bank fees, spreads or forward rates included."],
            model_or_method_version="fx-adapter-v1.0",
        ))
    except Exception as exc:  # pragma: no cover
        logger.warning("Journey FX degraded: %s", exc)
        fx = {"data_status": "UNAVAILABLE", "error": type(exc).__name__}

    payload.update({
        "economics": economics,
        "risk": risk,
        "fx": fx,
        "data_status": economics.get("data_status", "UNAVAILABLE"),
    })
    payload["provenance"] = _dump_provenance(provenance)
    return payload
