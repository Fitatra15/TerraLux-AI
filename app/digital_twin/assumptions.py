"""Assumption manifest builder for the digital twin.

Every assumption records: key, human label, value, unit, data_status, source and
rationale. Missing external evidence is marked UNAVAILABLE or ESTIMATED with a named
default; nothing is silently promoted to REAL.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models import Parcel, Plant, Recommendation, SoilProfile

SCENARIO_TYPES = {"baseline", "drought", "cyclone", "crop_swap", "price_shock"}

# Conservative tropical root-zone / monthly reference defaults (ESTIMATED).
DEFAULT_SOIL_STORAGE_MM = 90.0
DEFAULT_MONTHLY_RAINFALL_MM = [240, 260, 280, 255, 215, 140, 92, 84, 105, 150, 195, 230]
DEFAULT_MONTHLY_ET0_MM = [135, 132, 138, 132, 120, 102, 94, 92, 98, 108, 120, 130]
DEFAULT_MONTHLY_GDD_CD = [452, 468, 505, 522, 498, 430, 378, 360, 388, 438, 482, 505]

SCENARIO_DEFAULTS: Dict[str, Dict[str, Any]] = {
    "baseline": {"rainfall_mult": 1.00, "price_mult": 1.00, "lodging_loss": 0.0, "waterlogging_loss": 0.0},
    "drought": {"rainfall_mult": 0.60, "price_mult": 1.08, "lodging_loss": 0.0, "waterlogging_loss": 0.0},
    "cyclone": {"rainfall_mult": 1.00, "storm_month": 2, "storm_add_mm": 120.0,
                "price_mult": 1.00, "lodging_loss": 0.12, "waterlogging_loss": 0.08},
    "crop_swap": {"rainfall_mult": 1.00, "price_mult": 1.00, "lodging_loss": 0.0, "waterlogging_loss": 0.0},
    "price_shock": {"rainfall_mult": 1.00, "price_mult": 0.82, "lodging_loss": 0.0, "waterlogging_loss": 0.0},
}


def _crop_for_parcel(parcel: Parcel, db: Session, target_plant_id: Optional[str]):
    plant = None
    if target_plant_id:
        plant = db.query(Plant).filter(Plant.id == target_plant_id).first()
    if plant is None:
        top = (
            db.query(Recommendation)
            .filter(Recommendation.parcel_id == parcel.id)
            .order_by(Recommendation.score.desc())
            .first()
        )
        plant = top.plant if top else db.query(Plant).first()
    return plant


def build_assumptions(
    parcel: Parcel,
    db: Session,
    scenario_type: str,
    *,
    overrides: Optional[Dict[str, Any]] = None,
    target_plant_id: Optional[str] = None,
) -> Dict[str, Any]:
    if scenario_type not in SCENARIO_TYPES:
        raise ValueError(f"Unknown scenario_type '{scenario_type}'.")
    overrides = overrides or {}
    manifest: List[Dict[str, Any]] = []

    # --- Soil / root zone -------------------------------------------------
    profile = (
        db.query(SoilProfile)
        .filter(SoilProfile.parcel_id == parcel.id)
        .order_by(SoilProfile.depth_cm.asc())
        .first()
    )
    soil_status = "REAL" if profile is not None else "ESTIMATED"
    manifest.append({
        "key": "soil_profile_present",
        "label": "Measured soil profile available",
        "value": profile is not None,
        "unit": "boolean",
        "data_status": soil_status,
        "source": profile.source if profile else "no soil profile on record",
        "rationale": "Profile rows come from SoilGrids v2 point extraction; absence triggers a conservative default.",
    })
    awc_mm = float(overrides.get("soil_storage_mm", DEFAULT_SOIL_STORAGE_MM))
    manifest.append({
        "key": "soil_storage_mm",
        "label": "Root-zone available water storage",
        "value": round(awc_mm, 1),
        "unit": "mm",
        "data_status": "ESTIMATED",
        "source": "agronomic texture default (0.6 m root zone)",
        "rationale": "Texture-derived water-holding capacity estimate; refine with lab analysis for REAL status.",
    })

    # --- Climate reference -------------------------------------------------
    climate_status = "UNAVAILABLE"
    monthly_rain = list(DEFAULT_MONTHLY_RAINFALL_MM)
    monthly_et0 = list(DEFAULT_MONTHLY_ET0_MM)
    try:
        from app.climate_service import fetch_nasa_power_daily

        series = fetch_nasa_power_daily(parcel.latitude, parcel.longitude, days=365)
        if series.get("data_status") == "REAL" and series.get("daily"):
            climate_status = "REAL"
            # Aggregate observed daily rainfall into monthly means when present.
            monthly_rain = [0.0] * 12
            for day in series["daily"]:
                d = day.get("date")
                if isinstance(d, str):
                    month = int(d[5:7]) - 1
                    monthly_rain[month] += float(day.get("rain_mm") or day.get("precip_mm") or 0)
            # Months without observations fall back to the conservative default profile.
            monthly_rain = [
                monthly_rain[i] if monthly_rain[i] > 0 else DEFAULT_MONTHLY_RAINFALL_MM[i]
                for i in range(12)
            ]
        else:
            climate_status = "UNAVAILABLE"
    except Exception:
        climate_status = "UNAVAILABLE"
    manifest.append({
        "key": "climate_reference_status",
        "label": "Observed NASA POWER climate series",
        "value": climate_status,
        "unit": "status",
        "data_status": climate_status,
        "source": "NASA POWER daily API (cached)" if climate_status == "REAL" else "external climate API unavailable",
        "rationale": "Simulation uses conservative monthly defaults when observed history cannot be fetched.",
    })

    # --- Crop economics ----------------------------------------------------
    plant = _crop_for_parcel(parcel, db, target_plant_id)
    crop = None
    if plant is not None:
        from app.economics import get_crop_economic_data

        crop = get_crop_economic_data(plant, parcel.country or "MDG")
        manifest.extend([
            {"key": "crop_name", "label": "Modelled crop", "value": plant.name_en or plant.name_fr,
             "unit": "name", "data_status": "ESTIMATED", "source": "recommendation engine v3",
             "rationale": "Top-scoring permitted crop for this parcel and country."},
            {"key": "potential_yield_t_ha", "label": "Potential yield (reference)",
             "value": crop["yield_t_ha"], "unit": "t/ha", "data_status": "ESTIMATED",
             "source": crop.get("crop_key") and "internal economics reference table" or "default crop constant",
             "rationale": "Reference yield band; actual simulated yield is reduced by stress and uncertainty."},
            {"key": "price_eur_t", "label": "Reference farm-gate price",
             "value": crop["price_eur_t"], "unit": "EUR/t", "data_status": "ESTIMATED",
             "source": "economics reference table",
             "rationale": "Static reference price; live market feed remains separate and labelled REAL/ESTIMATED."},
            {"key": "input_cost_eur_ha", "label": "Indicative input cost",
             "value": crop["input_cost_eur_ha"], "unit": "EUR/ha", "data_status": "ESTIMATED",
             "source": "economics reference table", "rationale": "Seeds, labour and fertilisers budget estimate."},
        ])
    else:
        manifest.append({
            "key": "crop_name", "label": "Modelled crop", "value": None, "unit": "name",
            "data_status": "UNAVAILABLE", "source": "empty crop catalog",
            "rationale": "No plant row available; crop-swap scenario cannot be parameterised.",
        })

    # --- Scenario shock parameters ----------------------------------------
    params = dict(SCENARIO_DEFAULTS[scenario_type])
    params.update({k: v for k, v in overrides.items() if k not in ("soil_storage_mm",)})
    for key, value in params.items():
        manifest.append({
            "key": f"shock_{key}",
            "label": f"Scenario parameter {key}",
            "value": value,
            "unit": "mixed",
            "data_status": "SIMULATED",
            "source": f"scenario '{scenario_type}' assumption set",
            "rationale": "Controlled what-if parameter; not an observed measurement.",
        })

    return {
        "scenario_type": scenario_type,
        "manifest": manifest,
        "params": params,
        "climate_status": climate_status,
        "monthly_rainfall_mm": monthly_rain,
        "monthly_et0_mm": monthly_et0,
        "crop": crop,
        "plant_id": plant.id if plant else None,
        "plant_name": (plant.name_en or plant.name_fr) if plant else None,
    }
