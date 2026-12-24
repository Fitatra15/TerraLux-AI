"""Deterministic time-stepped digital twin simulator.

Model (deliberately transparent and auditable):
- 12 monthly steps; root-zone water balance (rainfall infiltration, FAO-style ET demand,
  storage cap, deficit accumulation).
- Growth: monthly GDD accumulation; stress index from cumulative deficit ratio plus
  scenario lodging/waterlogging losses.
- Yield: reference potential yield reduced by stress; ESTIMATED +/-15% uncertainty band.
- Economics: yield x reference price x scenario multiplier minus indicative input cost.

All outputs are labelled ``SIMULATED``. Inputs retain their own provenance status.
"""
from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Optional

from app.digital_twin.assumptions import (
    build_assumptions,
    DEFAULT_MONTHLY_GDD_CD,
)

KC_CURVE = [0.35, 0.55, 0.85, 1.10, 1.15, 1.10, 1.00, 0.85, 0.70, 0.55, 0.45, 0.40]
YIELD_UNCERTAINTY_LOW = 0.85
YIELD_UNCERTAINTY_HIGH = 1.15
INFILTRATION_RATIO = 0.60  # effective rainfall after runoff and canopy interception


def _seed(parcel_id: str, scenario_type: str, name: str) -> int:
    digest = hashlib.sha256(f"{parcel_id}:{scenario_type}:{name}".encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def run_scenario(
    parcel,
    db,
    scenario_type: str,
    *,
    name: Optional[str] = None,
    overrides: Optional[Dict[str, Any]] = None,
    target_plant_id: Optional[str] = None,
) -> Dict[str, Any]:
    assumptions = build_assumptions(
        parcel, db, scenario_type, overrides=overrides, target_plant_id=target_plant_id
    )
    params = assumptions["params"]
    awc_mm = next(
        (a["value"] for a in assumptions["manifest"] if a["key"] == "soil_storage_mm"),
        54.0,
    )
    area_ha = float(getattr(parcel, "area_ha", None) or 1.0)
    crop = assumptions["crop"] or {}

    storage = 0.5 * awc_mm
    cumulative_deficit = 0.0
    satisfaction_gaps: List[float] = []
    timeline: List[Dict[str, Any]] = []
    cumulative_gdd = 0.0

    for month in range(12):
        rainfall = assumptions["monthly_rainfall_mm"][month] * float(params.get("rainfall_mult", 1.0))
        if scenario_type == "cyclone" and month == int(params.get("storm_month", 2)):
            rainfall += float(params.get("storm_add_mm", 0.0))
        et0 = assumptions["monthly_et0_mm"][month]
        kc = KC_CURVE[month]
        demand = et0 * kc
        infiltration = rainfall * INFILTRATION_RATIO
        available = storage + infiltration
        ratio = min(1.0, available / demand) if demand > 0 else 1.0
        aet = demand * ratio
        runoff = max(0.0, available - aet - awc_mm)
        storage = min(awc_mm, max(0.0, available - aet))
        deficit = demand * (1.0 - ratio)
        cumulative_deficit += deficit
        satisfaction_gaps.append(1.0 - ratio)
        cumulative_gdd += DEFAULT_MONTHLY_GDD_CD[month]
        timeline.append({
            "month": month + 1,
            "rainfall_mm": round(rainfall, 1),
            "et0_mm": round(et0, 1),
            "kc": kc,
            "demand_mm": round(demand, 1),
            "water_satisfaction_ratio": round(ratio, 3),
            "aet_mm": round(aet, 1),
            "runoff_mm": round(runoff, 1),
            "storage_mm": round(storage, 1),
            "deficit_mm": round(deficit, 1),
            "cumulative_gdd_cd": round(cumulative_gdd, 0),
            "data_status": "SIMULATED",
        })

    mean_deficit_ratio = sum(satisfaction_gaps) / len(satisfaction_gaps)
    stress_penalty = 0.55 * mean_deficit_ratio
    stress_penalty += float(params.get("lodging_loss", 0.0))
    stress_penalty += float(params.get("waterlogging_loss", 0.0))
    stress_penalty = min(stress_penalty, 0.85)

    potential_yield = float(crop.get("yield_t_ha") or 2.2)
    yield_t_ha = potential_yield * (1.0 - stress_penalty)
    yield_low = yield_t_ha * YIELD_UNCERTAINTY_LOW
    yield_high = yield_t_ha * YIELD_UNCERTAINTY_HIGH
    total_yield_t = yield_t_ha * area_ha

    price = float(crop.get("price_eur_t") or 250.0) * float(params.get("price_mult", 1.0))
    input_cost_ha = float(crop.get("input_cost_eur_ha") or 600.0)
    revenue_eur = total_yield_t * price
    costs_eur = input_cost_ha * area_ha
    margin_eur = revenue_eur - costs_eur
    margin_low = (total_yield_t * YIELD_UNCERTAINTY_LOW * price) - costs_eur
    margin_high = (total_yield_t * YIELD_UNCERTAINTY_HIGH * price) - costs_eur

    summary = {
        "potential_yield_t_ha": round(potential_yield, 2),
        "yield_t_ha": round(yield_t_ha, 2),
        "yield_low_t_ha": round(yield_low, 2),
        "yield_high_t_ha": round(yield_high, 2),
        "total_yield_t": round(total_yield_t, 2),
        "stress_index": round(stress_penalty, 3),
        "mean_deficit_ratio": round(mean_deficit_ratio, 3),
        "mean_water_limit_ratio": round(mean_deficit_ratio, 3),
        "cumulative_deficit_mm": round(cumulative_deficit, 1),
        "final_storage_mm": round(storage, 1),
        "reference_price_eur_t": round(price, 2),
        "revenue_eur": round(revenue_eur, 2),
        "costs_eur": round(costs_eur, 2),
        "margin_eur": round(margin_eur, 2),
        "margin_low_eur": round(margin_low, 2),
        "margin_high_eur": round(margin_high, 2),
        "area_ha": area_ha,
        "data_status": "SIMULATED",
    }

    provenance = [
        {"component": a["key"], "data_status": a["data_status"], "source": a["source"]}
        for a in assumptions["manifest"]
    ]
    provenance.append({
        "component": "simulation_outputs",
        "data_status": "SIMULATED",
        "source": "deterministic monthly water/growth/economics model (12 steps)",
        "note": "Scenario outputs are what-if projections, not measurements or yield guarantees.",
    })

    return {
        "name": name or scenario_type,
        "scenario_type": scenario_type,
        "conclusion_status": "SIMULATED",
        "seed": _seed(parcel.id, scenario_type, name or scenario_type),
        "assumptions": assumptions["manifest"],
        "params": params,
        "climate_status": assumptions["climate_status"],
        "plant_id": assumptions["plant_id"],
        "plant_name": assumptions["plant_name"],
        "timeline": timeline,
        "summary": summary,
        "provenance": provenance,
    }


def compare_scenarios(scenarios: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Side-by-side metrics and deltas; first scenario acts as the reference baseline."""
    if len(scenarios) < 2:
        raise ValueError("Comparison requires at least two saved scenarios.")
    base = scenarios[0]
    metric_keys = [
        "yield_t_ha", "yield_low_t_ha", "yield_high_t_ha", "total_yield_t",
        "stress_index", "mean_deficit_ratio", "mean_water_limit_ratio",
        "cumulative_deficit_mm", "reference_price_eur_t",
        "revenue_eur", "costs_eur", "margin_eur", "margin_low_eur", "margin_high_eur",
    ]
    rows = []
    for sc in scenarios:
        s = sc["summary"]
        row = {"scenario_id": sc.get("id"), "name": sc["name"], "scenario_type": sc["scenario_type"],
               "data_status": "SIMULATED", "metrics": {k: s.get(k) for k in metric_keys},
               "climate_status": sc.get("climate_status")}
        if sc is not base:
            deltas = {}
            for k in metric_keys:
                bv = base["summary"].get(k)
                v = s.get(k)
                if isinstance(bv, (int, float)) and isinstance(v, (int, float)) and bv != 0:
                    deltas[k] = {"absolute": round(v - bv, 3),
                                 "relative_pct": round((v - bv) / abs(bv) * 100, 1)}
                else:
                    deltas[k] = {"absolute": v, "relative_pct": None}
            row["deltas_vs_baseline"] = deltas
        rows.append(row)

    assumption_diff = []
    base_keys = {a["key"]: a.get("value") for a in base["assumptions"]}
    for sc in scenarios[1:]:
        for a in sc["assumptions"]:
            if a["key"] in base_keys and base_keys[a["key"]] != a.get("value"):
                assumption_diff.append({
                    "scenario": sc["name"], "key": a["key"],
                    "baseline": base_keys[a["key"]], "candidate": a.get("value"),
                })

    return {
        "conclusion_status": "SIMULATED",
        "reference_scenario_id": base.get("id"),
        "rows": rows,
        "assumption_changes": assumption_diff,
        "disclaimer": (
            "All figures are SIMULATED what-if projections with explicit uncertainty bands; "
            "they are not measured yields, certified outcomes, or carbon-credit claims."
        ),
    }
