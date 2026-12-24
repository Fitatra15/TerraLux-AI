"""Axis 4 — Interactive 3D agricultural digital twin: dynamic crop growth model.

Deterministic simulation over 12 monthly steps with three soil-water layers,
GDD-based phenology, root-depth progression, drought and irrigation scenarios,
and SIMULATED yield/water/cost/risk indicators.

Honesty rules:
- Every metric carries SIMULATED/ESTIMATED/UNAVAILABLE status; no output is a
  validated prediction. Assumptions are enumerated and versioned.
- The model consumes parcel climate/soil snapshots when available; missing inputs
  degrade to labelled constants rather than invented observations.
- Yield proxy multiplies a local reference band by a stress factor; it is never
  presented as measured production.
"""
from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models import Parcel, Plant
from app.provenance import DataStatus, build_provenance

# --- Model constants (ESTIMATED teaching parameters; versioned manifest) -------
SOIL_LAYER_DEFS = [
    {"key": "surface", "name": "Topsoil (0–10 cm)", "depth_cm": 10, "capacity_mm": 22.0,
     "extractable_fraction": 0.55},
    {"key": "mid", "name": "Root zone (10–30 cm)", "depth_cm": 20, "capacity_mm": 38.0,
     "extractable_fraction": 0.45},
    {"key": "deep", "name": "Subsoil (30–60 cm)", "depth_cm": 30, "capacity_mm": 55.0,
     "extractable_fraction": 0.35},
]
# Generic tropical/subtropical monthly rainfall seasonality index (heuristic).
SEASON_INDEX = [1.15, 1.10, 1.05, 1.00, 0.95, 0.85, 0.80, 0.82, 0.90, 1.00, 1.10, 1.18]
ET0_MM_MONTH = 105.0  # ESTIMATED reference evaporation demand
WATER_PRICE_EUR_PER_MM_HA = 4.0  # 1 mm over 1 ha ≈ 10 m³ at ≈0.40 €/m³, ESTIMATED
STRESS_PENALTY = 0.93
MODEL_VERSION = "crop-growth-twin-v1.0"

_GENERIC_STAGES = [
    {"key": "germination", "gdd_from": 0, "gdd_to": 150, "root_depth_cm": 10, "canopy_proxy": 0.15},
    {"key": "vegetative", "gdd_from": 150, "gdd_to": 900, "root_depth_cm": 35, "canopy_proxy": 0.60},
    {"key": "flowering", "gdd_from": 900, "gdd_to": 1300, "root_depth_cm": 50, "canopy_proxy": 1.00},
    {"key": "maturity", "gdd_from": 1300, "gdd_to": 999_999, "root_depth_cm": 60, "canopy_proxy": 0.85},
]


def _seed(parcel: Parcel, scenario: Dict[str, Any]) -> int:
    material = f"{parcel.id}|{scenario.get('scenario_name') or 'scenario'}|{scenario.get('plant_id') or 'none'}"
    return int(hashlib.sha256(material.encode()).hexdigest()[:8], 16)


def _stage_for_gdd(gdd: float) -> Dict[str, Any]:
    for stage in _GENERIC_STAGES:
        if stage["gdd_from"] <= gdd < stage["gdd_to"]:
            return stage
    return _GENERIC_STAGES[-1]


def run_growth_scenario(parcel: Parcel, db: Session, scenario: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    scenario = scenario or {}
    planting_month = int(scenario.get("planting_month", 1) or 1)
    irrigation_enabled = bool(scenario.get("irrigation_enabled", False))
    irrigation_mm_event = float(scenario.get("irrigation_mm_per_event", 12.0))
    irrigation_events = int(scenario.get("irrigation_events_per_month", 2))
    drought_factor = float(scenario.get("drought_factor", 1.0))
    climate_override = scenario.get("climate") or {}

    plant: Optional[Plant] = None
    if scenario.get("plant_id"):
        plant = db.query(Plant).filter(Plant.id == scenario["plant_id"]).first()
    if plant is None:
        plant = db.query(Plant).first()

    # --- Context snapshots (REAL where available, otherwise labelled) ----------
    soil_status = "UNAVAILABLE"
    climate_status = "UNAVAILABLE"
    annual_rain_mm: Optional[float] = None
    mean_temp_c: Optional[float] = None
    try:
        from app.agronomy_service import _climate_snapshot, _soil_snapshot
        climate_snap = _climate_snapshot(parcel)
        soil_snap = _soil_snapshot(parcel, db)
        climate_status = climate_snap.get("status", "UNAVAILABLE")
        soil_status = soil_snap.get("status", "UNAVAILABLE")
        annual_rain_mm = climate_snap.get("annual_rain_mm")
        mean_temp_c = climate_snap.get("mean_temperature_c")
    except Exception:
        climate_snap = {"status": "UNAVAILABLE", "reasons": ["Climate snapshot unavailable."]}
        soil_snap = {"status": "UNAVAILABLE", "reasons": ["Soil snapshot unavailable."]}
    annual_rain_mm = climate_override.get("annual_rain_mm", annual_rain_mm)
    mean_temp_c = climate_override.get("mean_temperature_c", mean_temp_c)

    rain_baseline = annual_rain_mm if isinstance(annual_rain_mm, (int, float)) else 1400.0
    rain_status = "REAL" if isinstance(annual_rain_mm, (int, float)) else "ESTIMATED"
    temp_baseline = mean_temp_c if isinstance(mean_temp_c, (int, float)) else 22.0
    temp_status = "REAL" if isinstance(mean_temp_c, (int, float)) else "ESTIMATED"

    # --- Water buckets --------------------------------------------------------
    buckets = [layer["capacity_mm"] * 0.6 for layer in SOIL_LAYER_DEFS]
    timeline: List[Dict[str, Any]] = []
    gdd = 0.0
    stress_months = 0
    irrigation_total_mm = 0.0
    rain_total_mm = 0.0

    for step in range(12):
        month = ((planting_month - 1 + step) % 12) + 1
        season = SEASON_INDEX[month - 1]
        rain_mm = max(0.0, (rain_baseline / 12.0) * season * drought_factor)
        irr_mm = (irrigation_events * irrigation_mm_event) if irrigation_enabled and step >= 1 else 0.0
        irrigation_total_mm += irr_mm
        rain_total_mm += rain_mm

        # Infiltration cascade surface -> mid -> deep.
        inflow = rain_mm + irr_mm
        for i, layer in enumerate(SOIL_LAYER_DEFS):
            capacity = layer["capacity_mm"]
            added = min(inflow, capacity - buckets[i])
            buckets[i] += max(0.0, added)
            inflow = max(0.0, inflow - added)
            if inflow <= 0:
                break

        # GDD accumulation and stage.
        monthly_gdd = max(0.0, (temp_baseline - 10.0) * 30.0)
        gdd += monthly_gdd
        stage = _stage_for_gdd(gdd)

        # Root extraction: surface always; mid after germination; deep after flowering start.
        uptake = ET0_MM_MONTH
        uptake_fracs = [0.45, 0.40, 0.15]
        if stage["key"] == "germination":
            uptake_fracs = [0.80, 0.20, 0.0]
        elif stage["key"] in {"vegetative", "flowering"}:
            uptake_fracs = [0.45, 0.40, 0.15]
        else:
            uptake_fracs = [0.30, 0.40, 0.30]
        layer_moisture: List[Dict[str, Any]] = []
        stressed = False
        for i, layer in enumerate(SOIL_LAYER_DEFS):
            available = buckets[i]
            extractable = available * layer["extractable_fraction"]
            used = min(available, uptake * uptake_fracs[i])
            buckets[i] -= used
            fraction = available / layer["capacity_mm"]
            if i < 2 and fraction < 0.35 and stage["key"] != "germination":
                stressed = True
            layer_moisture.append({
                "key": layer["key"], "name": layer["name"],
                "depth_cm": layer["depth_cm"], "moisture_mm": round(available, 1),
                "capacity_mm": layer["capacity_mm"],
                "fill_fraction": round(fraction, 3),
                "data_status": soil_status,
            })
        if stressed:
            stress_months += 1
        timeline.append({
            "step": step,
            "month": month,
            "gdd_cumulative_cd": round(gdd, 1),
            "stage": stage["key"],
            "stage_label": stage["key"].capitalize(),
            "canopy_proxy": stage["canopy_proxy"],
            "root_depth_cm": stage["root_depth_cm"],
            "rain_mm": round(rain_mm, 1),
            "irrigation_mm": round(irr_mm, 1),
            "layers": layer_moisture,
            "water_stress": stressed,
            "health_flag": "water_stressed" if stressed else "adequate",
            "data_status": "SIMULATED",
            "input_status": {"rainfall": rain_status, "temperature": temp_status, "soil": soil_status},
        })

    # --- Aggregated SIMULATED indicators -------------------------------------
    reference_yield = float(getattr(plant, "yield_t_ha", None) or 4.0)
    reference_price = float(getattr(plant, "price_eur_t", None) or 250.0)
    health_factor = STRESS_PENALTY ** stress_months
    simulated_yield = round(reference_yield * health_factor, 3)
    irrigation_cost = round(irrigation_total_mm * WATER_PRICE_EUR_PER_MM_HA, 2)
    simulated_revenue = round(simulated_yield * reference_price, 2)
    simulated_profit = round(simulated_revenue - irrigation_cost - 600.0, 2)
    risk = "High" if stress_months >= 4 else ("Medium" if stress_months >= 2 else "Low")

    provenance = build_provenance(
        source="Digital Twin growth model (simulation)",
        status=DataStatus.SIMULATED,
        method="gdd_phenology_three_layer_water_balance",
        uncertainty="Process-based heuristic simulation; not a calibrated field experiment.",
        limitations=[
            "Yield proxy multiplies a reference band by a stress factor; it is not measured production.",
            "No pest, lodging, fertilizer or market-price shock modules are included.",
            "Root and canopy values are visual proxies for the 3D scene, not biometric measurements.",
        ],
        model_or_method_version=MODEL_VERSION,
        reproducibility={
            "seed": _seed(parcel, scenario),
            "soil_layers": SOIL_LAYER_DEFS,
            "constants": {"et0_mm_month": ET0_MM_MONTH, "stress_penalty": STRESS_PENALTY,
                          "water_price_eur_mm_ha": WATER_PRICE_EUR_PER_MM_HA},
        },
    ).model_dump()

    assumptions = [
        {"key": "rainfall", "value": round(rain_baseline, 1), "unit": "mm/year", "data_status": rain_status,
         "note": "From NASA POWER snapshot when present; otherwise 1400 mm heuristic."},
        {"key": "temperature", "value": round(temp_baseline, 1), "unit": "°C mean", "data_status": temp_status,
         "note": "From climate snapshot when present; otherwise 22 °C heuristic."},
        {"key": "soil_layers", "value": [l["name"] for l in SOIL_LAYER_DEFS], "data_status": soil_status,
         "note": "Capacity constants; local SoilGrids/soil profile can refine them."},
        {"key": "reference_yield_t_ha", "value": reference_yield, "data_status": "ESTIMATED",
         "note": "FAO ECOCROP mirror reference band."},
        {"key": "phenology", "value": "Generic GDD bands; variety calibration missing.",
         "data_status": "ESTIMATED"},
    ]

    return {
        "parcel_id": parcel.id,
        "scenario": {
            "name": scenario.get("scenario_name") or "default scenario",
            "plant_id": plant.id if plant else None,
            "plant_name": plant.name_en if plant else None,
            "plant_scientific_name": plant.scientific_name if plant else None,
            "planting_month": planting_month,
            "irrigation_enabled": irrigation_enabled,
            "drought_factor": drought_factor,
        },
        "data_status": "SIMULATED",
        "timeline": timeline,
        "metrics": {
            "simulated_yield_t_ha": simulated_yield,
            "reference_yield_t_ha": reference_yield,
            "water_total_mm": round(rain_total_mm + irrigation_total_mm, 1),
            "rain_total_mm": round(rain_total_mm, 1),
            "irrigation_total_mm": round(irrigation_total_mm, 1),
            "irrigation_cost_eur_ha": irrigation_cost,
            "simulated_revenue_eur_ha": simulated_revenue,
            "simulated_profit_eur_ha": simulated_profit,
            "stress_months": stress_months,
            "risk_level": risk,
            "data_status": "SIMULATED",
        },
        "scene": {
            "soil_layers": SOIL_LAYER_DEFS,
            "current_step": len(timeline) - 1,
            "plant": {
                "stage": timeline[-1]["stage"],
                "canopy_proxy": timeline[-1]["canopy_proxy"],
                "root_depth_cm": timeline[-1]["root_depth_cm"],
                "health": timeline[-1]["health_flag"],
            },
            "controls": {"animation_default_enabled": True, "reduced_motion_toggle": True},
        },
        "assumptions": assumptions,
        "provenance": provenance,
        "disclaimer": (
            "SIMULATED scenario for exploration. Not a scientifically validated yield prediction: "
            "evidence-backed decisions require field measurements, local variety trials and official advisories."
        ),
    }


def compare_scenarios(parcel: Parcel, db: Session, scenarios: List[Dict[str, Any]]) -> Dict[str, Any]:
    runs = [run_growth_scenario(parcel, db, sc) for sc in scenarios]
    baseline = runs[0]["metrics"] if runs else {}
    rows = []
    for run in runs:
        m = run["metrics"]
        rows.append({
            "scenario_name": run["scenario"]["name"],
            "simulated_yield_t_ha": m["simulated_yield_t_ha"],
            "water_total_mm": m["water_total_mm"],
            "irrigation_total_mm": m["irrigation_total_mm"],
            "irrigation_cost_eur_ha": m["irrigation_cost_eur_ha"],
            "simulated_profit_eur_ha": m["simulated_profit_eur_ha"],
            "risk_level": m["risk_level"],
            "stress_months": m["stress_months"],
            "delta_vs_baseline": {
                "yield_t_ha": round(m["simulated_yield_t_ha"] - baseline.get("simulated_yield_t_ha", 0), 3),
                "water_mm": round(m["water_total_mm"] - baseline.get("water_total_mm", 0), 1),
                "profit_eur_ha": round(m["simulated_profit_eur_ha"] - baseline.get("simulated_profit_eur_ha", 0), 2),
            },
            "data_status": "SIMULATED",
        })
    return {
        "parcel_id": parcel.id,
        "rows": rows,
        "data_status": "SIMULATED",
        "provenance": build_provenance(
            source="Digital Twin scenario comparison",
            status=DataStatus.SIMULATED,
            method="multi_scenario_metric_compare",
            uncertainty="Comparisons are relative between heuristic scenarios, not absolute forecasts.",
            limitations=["Baseline is the first submitted scenario, not an observed control."],
            model_or_method_version=MODEL_VERSION,
        ).model_dump(),
    }
