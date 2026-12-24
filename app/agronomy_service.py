"""Mission 1.2 — Agricultural Intelligence service (rules-v3).

Domain rules-v3 layers on top of the stable legacy rule engine (``app.engine``) without
replacing it:

- Strict per-parcel data (no cross-parcel observation leakage).
- Explicit provenance status per component: REAL (live upstream), ESTIMATED (rules /
  model-predicted reference), UNAVAILABLE (missing upstream; component excluded from the
  weighted score rather than silently imputed).
- Components: soil (ISRIC SoilGrids / local profile), climate (NASA POWER rolling year),
  rotation history (rules), observed EO vigor (REAL Sentinel-2 NDVI only).
- Crop rotation planner with family-break rationale and an honest ESTIMATED label.
- ONNX leaf-vision capability report; predictions never fabricated when weights absent.

Scoring remains advisory (0–100). Engine version ``rules-v3``.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    CropHistory, EOObservation, Parcel, Plant, PlantCountry, SoilProfile,
)
from app.provenance import DataStatus, build_provenance
from app import engine as legacy_engine

logger = logging.getLogger("terralux.agronomy")

ENGINE_VERSION = "rules-v3"

# Component weights; unavailable components are renormalized over the available set.
BASE_WEIGHTS: Dict[str, float] = {
    "soil": 0.35,
    "climate": 0.30,
    "rotation_history": 0.20,
    "eo_vigor": 0.15,
}

_LEGUME_FAMILIES = {"Fabaceae", "Leguminosae"}
_BREAK_AFTER = {"Poaceae": "Fabaceae", "Euphorbiaceae": "Fabaceae", "Malvaceae": "Fabaceae", "Rubiaceae": "Fabaceae"}


# ---------------------------------------------------------------------------
# Data snapshots with provenance
# ---------------------------------------------------------------------------

def _soil_snapshot(parcel: Parcel, db: Session) -> Dict[str, Any]:
    profile = (
        db.query(SoilProfile)
        .filter(SoilProfile.parcel_id == parcel.id)
        .order_by(SoilProfile.depth_cm.asc())
        .first()
    )
    if profile is None:
        return {
            "status": DataStatus.UNAVAILABLE.value,
            "ph": None, "clay": None, "soc": None, "cec": None,
            "source": None, "reasons": ["No soil profile recorded for this parcel."],
        }
    live = (profile.source or "").strip() == "soilgrids_api"
    return {
        "status": DataStatus.REAL.value if live else DataStatus.ESTIMATED.value,
        "ph": profile.ph,
        "clay": profile.clay,
        "sand": profile.sand,
        "silt": profile.silt,
        "soc": profile.soc,
        "nitrogen": profile.nitrogen,
        "cec": profile.cec,
        "wrb_class": profile.wrb_class,
        "depth_cm": profile.depth_cm,
        "source": profile.source or "local_profile",
        "reasons": [],
    }


def _climate_snapshot(parcel: Parcel) -> Dict[str, Any]:
    from app.weather_service import get_reference_12_months

    ref = get_reference_12_months(parcel.latitude, parcel.longitude)
    live = ref.get("data_mode") == "live" and ref.get("mean_temperature_c") is not None
    return {
        "status": DataStatus.REAL.value if live else DataStatus.UNAVAILABLE.value,
        "mean_temperature_c": ref.get("mean_temperature_c"),
        "annual_rain_mm": ref.get("total_rain_mm"),
        "days_observed": ref.get("days_observed", 0),
        "source": ref.get("source"),
        "period": ref.get("period"),
        "reasons": [],
    }


def _eo_snapshot(parcel: Parcel, db: Session) -> Dict[str, Any]:
    latest = (
        db.query(EOObservation)
        .filter(
            EOObservation.parcel_id == parcel.id,
            EOObservation.index_name == "NDVI",
            EOObservation.data_status == "REAL",
            EOObservation.mean_val.isnot(None),
        )
        .order_by(EOObservation.acquired_at.desc())
        .first()
    )
    if latest is None:
        return {"status": DataStatus.UNAVAILABLE.value, "ndvi_mean": None, "scene_id": None, "reasons": ["No REAL NDVI observation persisted."]}
    return {
        "status": DataStatus.REAL.value,
        "ndvi_mean": latest.mean_val,
        "scene_id": latest.scene_id,
        "acquired_at": latest.acquired_at.isoformat() if latest.acquired_at else None,
        "quality_status": latest.quality_status,
        "reasons": [],
    }


def _rotation_snapshot(parcel: Parcel, db: Session) -> Dict[str, Any]:
    history = (
        db.query(CropHistory)
        .filter(CropHistory.parcel_id == parcel.id)
        .order_by(CropHistory.year.desc())
        .all()
    )
    families = [h.plant.family for h in history if h.plant]
    return {
        "status": DataStatus.ESTIMATED.value,
        "history_count": len(history),
        "recent_families": families,
        "reasons": [],
    }


# ---------------------------------------------------------------------------
# Component scoring
# ---------------------------------------------------------------------------

def _soil_component(plant: Plant, soil: Dict[str, Any]) -> Dict[str, Any]:
    if soil["status"] == DataStatus.UNAVAILABLE.value or soil.get("ph") is None:
        return {"score": None, "status": DataStatus.UNAVAILABLE.value, "positive": [], "negative": ["Soil properties unavailable; soil component excluded from weighting."]}
    score, pos, neg = legacy_engine.calculate_soil_score(plant, soil["ph"], soil.get("clay") or 25.0)
    return {"score": score, "status": soil["status"], "positive": pos, "negative": neg}


def _climate_component(plant: Plant, climate: Dict[str, Any]) -> Dict[str, Any]:
    if climate["status"] != DataStatus.REAL.value:
        return {"score": None, "status": DataStatus.UNAVAILABLE.value, "positive": [], "negative": ["NASA POWER annual reference unavailable; climate component excluded from weighting."]}
    score, pos, neg = legacy_engine.calculate_climate_score(
        plant,
        mean_temp=climate["mean_temperature_c"] or 20.0,
        annual_rain=climate["annual_rain_mm"] or 900.0,
    )
    return {"score": score, "status": DataStatus.REAL.value, "positive": pos, "negative": neg}


def _rotation_component(plant: Plant, parcel: Parcel, db: Session) -> Dict[str, Any]:
    current_year = datetime.now(timezone.utc).year
    penalty, reason = legacy_engine.calculate_rotation_penalty(plant, parcel.id, db, current_year)
    score = max(0.0, 100.0 - penalty)
    positive = [reason] if penalty == 0.0 else []
    negative = [reason] if penalty > 0.0 else []
    return {"score": score, "status": DataStatus.ESTIMATED.value, "positive": positive, "negative": negative}


def _eo_component(plant: Plant, eo: Dict[str, Any]) -> Dict[str, Any]:
    if eo["status"] != DataStatus.REAL.value or eo.get("ndvi_mean") is None:
        return {"score": None, "status": DataStatus.UNAVAILABLE.value, "positive": [], "negative": ["No REAL NDVI vigor observation; EO component excluded from weighting."]}
    ndvi = eo["ndvi_mean"]
    if ndvi >= 0.55:
        score = 88.0
        positive = [f"Latest REAL NDVI mean {ndvi:.2f} indicates active photosynthetic canopy ({eo['scene_id']})."]
        negative = []
    elif ndvi >= 0.30:
        score = 68.0
        positive = [f"Latest REAL NDVI mean {ndvi:.2f} moderate canopy vigor."]
        negative = ["Canopy vigor moderate; monitor moisture and pest pressure."]
    else:
        score = 42.0
        positive = []
        negative = [f"Latest REAL NDVI mean {ndvi:.2f} low canopy vigor; investigate stress before planting."]
    return {"score": score, "status": DataStatus.REAL.value, "positive": positive, "negative": negative}


def _renormalized_weights(available: Dict[str, bool]) -> Dict[str, float]:
    total = sum(w for key, w in BASE_WEIGHTS.items() if available.get(key))
    if total <= 0:
        return {}
    return {key: w / total for key, w in BASE_WEIGHTS.items() if available.get(key)}


# ---------------------------------------------------------------------------
# Main v3 recommendation
# ---------------------------------------------------------------------------

def recommend_crops_v3(parcel: Parcel, db: Session, limit: int = 5) -> Dict[str, Any]:
    country = parcel.country or ("MDG" if (parcel.latitude or 0.0) < 0 else "LUX")
    plants = (
        db.query(Plant)
        .join(PlantCountry, Plant.id == PlantCountry.plant_id)
        .filter(PlantCountry.country_code == country)
        .all()
    )

    soil = _soil_snapshot(parcel, db)
    climate = _climate_snapshot(parcel)
    eo = _eo_snapshot(parcel, db)
    rotation = _rotation_snapshot(parcel, db)

    snapshots = {"soil": soil, "climate": climate, "eo_vigor": eo, "rotation_history": rotation}
    available = {
        "soil": soil["status"] != DataStatus.UNAVAILABLE.value,
        "climate": climate["status"] == DataStatus.REAL.value,
        "eo_vigor": eo["status"] == DataStatus.REAL.value,
        "rotation_history": True,
    }
    weights = _renormalized_weights(available)

    candidates: List[Dict[str, Any]] = []
    for plant in plants:
        components: Dict[str, Dict[str, Any]] = {
            "soil": _soil_component(plant, soil),
            "climate": _climate_component(plant, climate),
            "rotation_history": _rotation_component(plant, parcel, db),
            "eo_vigor": _eo_component(plant, eo),
        }
        available_scores = [c["score"] for c in components.values() if c["score"] is not None]
        if not available_scores:
            continue
        total = round(
            sum(components[key]["score"] * weights[key] for key in weights),
            2,
        )
        positives: List[str] = []
        negatives: List[str] = []
        for comp in components.values():
            positives.extend(comp.get("positive", []))
            negatives.extend(comp.get("negative", []))

        candidates.append(
            {
                "plant_id": str(plant.id),
                "name": plant.name_en or plant.name_fr,
                "name_fr": plant.name_fr,
                "scientific_name": plant.scientific_name,
                "family": plant.family,
                "type": plant.type,
                "total_score": total,
                "components": {
                    key: {
                        "score": comp["score"],
                        "status": comp["status"],
                        "weight": round(weights.get(key, 0.0), 4),
                        "positive": comp.get("positive", []),
                        "negative": comp.get("negative", []),
                    }
                    for key, comp in components.items()
                },
                "positive_reasons": positives,
                "negative_reasons": negatives,
            }
        )

    candidates.sort(key=lambda c: c["total_score"], reverse=True)
    candidates = candidates[:limit]

    provenance_components = [
        build_provenance(
            source="ISRIC SoilGrids v2.0 / local parcel soil profile",
            status=DataStatus(soil["status"]) if soil["status"] in {s.value for s in DataStatus} else DataStatus.ESTIMATED,
            method="soil_layer_rules_v3",
            uncertainty="Digital soil-map estimate or declared profile; lab confirmation recommended.",
            limitations=["Not a laboratory soil analysis."],
            model_or_method_version=ENGINE_VERSION,
        ),
        build_provenance(
            source="NASA POWER rolling 12-month agrometeorology",
            status=DataStatus.REAL if climate["status"] == DataStatus.REAL.value else DataStatus.UNAVAILABLE,
            method="reference_year_rules_v3",
            uncertainty="Reanalysis grid-cell average; local microclimate may differ.",
            limitations=["Not a weather forecast."],
            model_or_method_version=ENGINE_VERSION,
        ),
        build_provenance(
            source="Crop rotation history rules",
            status=DataStatus.ESTIMATED,
            method="family_break_penalty_rules_v3",
            limitations=["Advisory rotation logic; actual pest pressure varies by field."],
            model_or_method_version=ENGINE_VERSION,
        ),
        build_provenance(
            source="Copernicus Sentinel-2 NDVI (REAL acquisitions only)",
            status=DataStatus.REAL if eo["status"] == DataStatus.REAL.value else DataStatus.UNAVAILABLE,
            method="observed_vigor_adjustment_v3",
            limitations=["NDVI is a greenness proxy, not a nutrient or yield measurement."],
            model_or_method_version=ENGINE_VERSION,
        ),
    ]

    return {
        "engine_version": ENGINE_VERSION,
        "parcel_id": str(parcel.id),
        "country": country,
        "weights_used": weights,
        "component_status": {key: snap["status"] for key, snap in snapshots.items()},
        "candidates": candidates,
        "provenance": [p.model_dump() for p in provenance_components],
        "model_capabilities": _leaf_model_capability(),
    }


def _leaf_model_capability() -> Dict[str, Any]:
    """Report ONNX vision model availability without fabricating predictions."""
    try:
        from app.leaf_diagnosis import get_model_status
        status = get_model_status()
    except Exception as exc:  # pragma: no cover - defensive
        return {
            "backend": "onnx",
            "status": "UNAVAILABLE",
            "available": False,
            "error": f"model status probe failed: {type(exc).__name__}",
        }
    return {
        "backend": "onnx",
        "status": status.get("model_status", "UNAVAILABLE"),
        "available": bool(status.get("model_available")),
        "model_path": status.get("model_path"),
        "notes": "Disease classification predictions are emitted only when a validated ONNX manifest and weights are configured.",
    }


# ---------------------------------------------------------------------------
# Rotation planner
# ---------------------------------------------------------------------------

def plan_rotation(parcel: Parcel, db: Session, seasons: int = 3) -> Dict[str, Any]:
    seasons = max(1, min(seasons, 6))
    country = parcel.country or ("MDG" if (parcel.latitude or 0.0) < 0 else "LUX")
    plants = (
        db.query(Plant)
        .join(PlantCountry, PlantCountry.plant_id == Plant.id)
        .filter(PlantCountry.country_code == country)
        .all()
    )
    by_family: Dict[str, List[Plant]] = {}
    for p in plants:
        by_family.setdefault(p.family or "Other", []).append(p)

    history = (
        db.query(CropHistory)
        .filter(CropHistory.parcel_id == parcel.id)
        .order_by(CropHistory.year.desc())
        .all()
    )
    last_family = history[0].plant.family if history and history[0].plant else None

    current_year = datetime.now(timezone.utc).year
    plan: List[Dict[str, Any]] = []
    previous_family = last_family
    used_families: List[str] = []

    for offset in range(seasons):
        year = current_year + offset
        desired_family = _BREAK_AFTER.get(previous_family or "", "Fabaceae" if offset % 2 == 0 else "Poaceae")
        pool = by_family.get(desired_family, [])
        if not pool:
            # fall back to the largest available family not used consecutively
            pool = sorted(
                [p for fam, items in by_family.items() if fam != previous_family for p in items],
                key=lambda p: (p.name_en or p.name_fr or ""),
            )
        chosen = pool[0] if pool else None
        if chosen is None:
            break
        rationale_parts: List[str] = []
        benefits: List[str] = []
        constraints: List[str] = []
        if previous_family and chosen.family != previous_family:
            rationale_parts.append(f"Family break after {previous_family} reduces pest and soil-borne disease carry-over.")
            benefits.append("Diversified root exudates and nutrient cycling.")
        if chosen.family in _LEGUME_FAMILIES:
            benefits.append("Atmospheric nitrogen fixation; reduces synthetic N demand for the following crop.")
        else:
            constraints.append("Match nutrient supply to removal; monitor residual nitrogen after legume phase.")
        if chosen.type in ("tuber",):
            constraints.append("Ensure well-drained soil; heavy clay limits tuber enlargement.")

        plan.append(
            {
                "year": year,
                "season": f"Year {offset + 1}",
                "plant_id": str(chosen.id),
                "name": chosen.name_en or chosen.name_fr,
                "scientific_name": chosen.scientific_name,
                "family": chosen.family,
                "type": chosen.type,
                "rationale": " ".join(rationale_parts) or "Balanced sequence within the permitted crop catalog.",
                "expected_benefits": benefits,
                "constraints": constraints,
            }
        )
        used_families.append(chosen.family or "")
        previous_family = chosen.family

    provenance = build_provenance(
        source="TerraLux rotation rules-v3 over FAO ECOCROP permitted catalog",
        status=DataStatus.ESTIMATED,
        method="family_break_sequence_planner",
        geographic_coverage=f"Country {country}; parcel {parcel.id}",
        uncertainty="Advisory planning sequence; local rotation must validate soil, market and equipment constraints.",
        limitations=[
            "Yield and price outcomes are not simulated here.",
            "Species introduction rules (invasive risk) must be checked before planting woody species.",
        ],
        model_or_method_version=ENGINE_VERSION,
    )

    return {
        "parcel_id": str(parcel.id),
        "country": country,
        "seasons": plan,
        "history_seed_family": last_family,
        "provenance": provenance.model_dump(),
    }
