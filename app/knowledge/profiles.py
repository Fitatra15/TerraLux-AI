"""Axis 4 — Structured crop and variety knowledge profiles.

A profile assembles everything known for a crop from the local FAO ECOCROP mirror,
economic reference table and disease catalogue. Unknown or absent agronomic parameters
are explicitly listed under ``missing_knowledge``; no default agronomic number is
silently promoted to a measured fact.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models import Disease, Plant
from app.provenance import DataStatus, build_provenance

# Generic phenology bands (ESTIMATED teaching defaults, not variety-calibrated GDD).
GENERIC_STAGES: List[Dict[str, Any]] = [
    {"key": "germination", "label": "Germination and establishment", "gdd_from_cd": 0, "gdd_to_cd": 150,
     "root_depth_cm": 10, "canopy_proxy": 0.15, "data_status": "ESTIMATED"},
    {"key": "vegetative", "label": "Vegetative leaf growth", "gdd_from_cd": 150, "gdd_to_cd": 900,
     "root_depth_cm": 35, "canopy_proxy": 0.60, "data_status": "ESTIMATED"},
    {"key": "flowering", "label": "Flowering and reproductive development", "gdd_from_cd": 900, "gdd_to_cd": 1300,
     "root_depth_cm": 50, "canopy_proxy": 1.00, "data_status": "ESTIMATED"},
    {"key": "maturity", "label": "Maturity and ripening", "gdd_from_cd": 1300, "gdd_to_cd": 99999,
     "root_depth_cm": 60, "canopy_proxy": 0.85, "data_status": "ESTIMATED"},
]


def _require(value: Any, field: str, missing: List[Dict[str, str]], note: str) -> Any:
    if value is None:
        missing.append({"field": field, "reason": note})
    return value


def build_crop_profile(plant: Plant, db: Optional[Session] = None,
                       country: str = "MDG") -> Dict[str, Any]:
    missing: List[Dict[str, str]] = []

    temp_min = _require(plant.temp_min, "temp_min_c", missing,
                         "No lower temperature threshold in the ECOCROP mirror.")
    temp_max = _require(plant.temp_max, "temp_max_c", missing,
                        "No upper temperature threshold in the ECOCROP mirror.")
    rain_min = _require(plant.rain_min, "rainfall_min_mm", missing,
                         "No annual rainfall band in the ECOCROP mirror.")
    rain_max = _require(plant.rain_max, "rainfall_max_mm", missing,
                         "No annual rainfall upper band in the ECOCROP mirror.")
    ph_min = _require(plant.ph_min, "ph_min", missing, "No lower pH threshold recorded.")
    ph_max = _require(plant.ph_max, "ph_max", missing, "No upper pH threshold recorded.")

    economic: Dict[str, Any] = {}
    try:
        from app.economics import get_crop_economic_data
        economic = get_crop_economic_data(plant, country)
    except Exception:
        missing.append({"field": "economics", "reason": "Economic reference table unavailable for this crop."})

    constraints: List[Dict[str, Any]] = []
    if db is not None and plant.family:
        for disease in db.query(Disease).filter(Disease.plant_family == plant.family).all():
            constraints.append({
                "name": disease.name,
                "source": disease.source,
                "favorable_humidity_min": disease.favorable_humidity_min,
                "favorable_temp_min": disease.favorable_temp_min,
                "favorable_temp_max": disease.favorable_temp_max,
                "data_status": "ESTIMATED",
                "note": "Environmental favorability only; not a pathogen diagnosis.",
            })

    # Variety-level knowledge is explicitly absent in the local mirror.
    missing.extend([
        {"field": "varieties", "reason": "Cultivar list, pedigree and regional performance are not in the local mirror."},
        {"field": "gdd_calibration", "reason": "Variety-specific thermal-time requirements are not calibrated."},
        {"field": "nutrient_uptake", "reason": "N/P/K uptake curves and fertilizer doses are not published (guardrail: no dosage advice)."},
        {"field": "planting_calendar_local", "reason": "Local planting windows require agroclimatic calendars for the target region."},
    ])

    profile = {
        "crop_id": plant.id,
        "data_status": DataStatus.ESTIMATED.value,
        "identity": {
            "name_en": plant.name_en,
            "name_fr": plant.name_fr,
            "scientific_name": plant.scientific_name,
            "family": plant.family,
            "type": plant.type,
        },
        "thresholds": {
            "temperature_c": {"min": temp_min, "max": temp_max, "data_status": "ESTIMATED",
                              "source": plant.source or "FAO ECOCROP mirror"},
            "annual_rainfall_mm": {"min": rain_min, "max": rain_max, "data_status": "ESTIMATED",
                                   "source": plant.source or "FAO ECOCROP mirror"},
            "soil_ph": {"min": ph_min, "max": ph_max, "data_status": "ESTIMATED",
                        "source": plant.source or "FAO ECOCROP mirror"},
        },
        "growth_stages": GENERIC_STAGES,
        "economics": {
            "reference_yield_t_ha": economic.get("yield_t_ha"),
            "reference_price_eur_t": economic.get("price_eur_t"),
            "price_band_eur_t": {"low": economic.get("price_low_eur_t"), "high": economic.get("price_high_eur_t")},
            "input_cost_eur_ha": economic.get("input_cost_eur_ha"),
            "market_risk": economic.get("risk_level"),
            "data_status": "ESTIMATED",
            "note": "Reference bands; not a yield forecast or market quotation.",
        },
        "known_constraints": constraints,
        "missing_knowledge": missing,
        "references": ["ref_fao_ecocrop", "ref_fao56", "ref_soilgrids", "ref_nasa_power"],
        "provenance": build_provenance(
            source="FAO ECOCROP local mirror + TerraLux economic reference table",
            status=DataStatus.ESTIMATED,
            method="structured_crop_profile_assembly",
            uncertainty="Threshold bands are advisory; local variety, soil and climate validation required.",
            limitations=[
                "No pesticide/fertilizer dosage recommendations are emitted.",
                "Yield and price figures are reference bands, not guarantees.",
            ],
            model_or_method_version="knowledge-engine-v1.0",
        ).model_dump(),
    }
    return profile


def list_crop_profiles(db: Session, *, country: str = "MDG") -> List[Dict[str, Any]]:
    summaries: List[Dict[str, Any]] = []
    for plant in db.query(Plant).order_by(Plant.name_en.asc()).all():
        profile = build_crop_profile(plant, db=db, country=country)
        summaries.append({
            "crop_id": plant.id,
            "name_en": plant.name_en,
            "scientific_name": plant.scientific_name,
            "family": plant.family,
            "type": plant.type,
            "data_status": profile["data_status"],
            "thresholds": profile["thresholds"],
            "missing_fields": [m["field"] for m in profile["missing_knowledge"]],
            "reference_yield_t_ha": profile["economics"].get("reference_yield_t_ha"),
        })
    return summaries
