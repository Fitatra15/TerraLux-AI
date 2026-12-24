"""Axis 4 — Agricultural Knowledge Engine: site-adapted, provenance-linked advice.

The engine fuses parcel soil/climate/EO snapshots (Mission 1–2) with structured crop
profiles and curated references. Every block carries a data status; unavailable inputs
are listed under ``missing_knowledge`` instead of being filled with invented values.
No pesticide or fertilizer dosage advice is emitted (existing guardrail policy).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models import Parcel, Plant, PlantCountry
from app.provenance import DataStatus, build_provenance

logger = logging.getLogger("terralux.knowledge.engine")


def _season_context(parcel: Parcel, payload: Dict[str, Any]) -> Dict[str, Any]:
    month = int(payload.get("planting_month") or datetime.now(timezone.utc).month)
    southern = (parcel.latitude or 0) < 0
    if southern:
        hemisphere = "southern"
        label = {
            1: "Warm / wet season (southern-hemisphere summer heuristic)",
            12: "Warm / wet season (southern-hemisphere summer heuristic)",
        }.get(month, "Cooler / dry season window (heuristic; verify local calendar)")
    else:
        hemisphere = "northern"
        label = {
            7: "Warm growing season (northern-hemisphere summer heuristic)",
            1: "Cold season / dormancy heuristic",
        }.get(month, "Transitional season window (heuristic; verify local calendar)")
    return {
        "month": month,
        "hemisphere": hemisphere,
        "label": label,
        "data_status": "ESTIMATED",
        "note": "Calendar heuristic only; official local agroclimatic calendars are required for sowing dates.",
    }


def _crop_options(parcel: Parcel, db: Session, soil: Dict[str, Any],
                   climate: Dict[str, Any]) -> List[Dict[str, Any]]:
    country = parcel.country or ("MDG" if (parcel.latitude or 0) < 0 else "LUX")
    plants = (
        db.query(Plant)
        .join(PlantCountry, Plant.id == PlantCountry.plant_id)
        .filter(PlantCountry.country_code == country)
        .all()
    )
    options: List[Dict[str, Any]] = []
    mean_temp = climate.get("mean_temperature_c")
    annual_rain = climate.get("annual_rain_mm")
    ph = soil.get("ph")
    for plant in plants:
        checks: Dict[str, Dict[str, Any]] = {}
        reasons: List[str] = []
        if mean_temp is None:
            checks["temperature"] = {"fits": None, "reason": "Climate series unavailable; temperature fit not evaluated."}
        else:
            fits = plant.temp_min <= mean_temp <= plant.temp_max if plant.temp_min and plant.temp_max else None
            checks["temperature"] = {"fits": fits,
                                      "observed_c": mean_temp,
                                      "band_c": [plant.temp_min, plant.temp_max]}
            reasons.append(f"Mean temperature {mean_temp:.1f} °C vs band {plant.temp_min}–{plant.temp_max} °C.")
        if annual_rain is None:
            checks["rainfall"] = {"fits": None, "reason": "Rainfall series unavailable; rainfall fit not evaluated."}
        else:
            fits = plant.rain_min <= annual_rain <= plant.rain_max if plant.rain_min and plant.rain_max else None
            checks["rainfall"] = {"fits": fits, "observed_mm": annual_rain,
                                   "band_mm": [plant.rain_min, plant.rain_max]}
        if ph is None:
            checks["soil_ph"] = {"fits": None, "reason": "No measured pH in stored soil profile."}
        else:
            fits = plant.ph_min <= ph <= plant.ph_max if plant.ph_min and plant.ph_max else None
            checks["soil_ph"] = {"fits": fits, "observed_ph": ph, "band_ph": [plant.ph_min, plant.ph_max]}
        score = sum(1 for c in checks.values() if c.get("fits") is True)
        options.append({
            "crop_id": plant.id,
            "name_en": plant.name_en,
            "scientific_name": plant.scientific_name,
            "family": plant.family,
            "type": plant.type,
            "fit_score": score,
            "checks": checks,
            "reasons": reasons,
            "data_status": "ESTIMATED",
        })
    options.sort(key=lambda o: o["fit_score"], reverse=True)
    return options[:6]


def _practices(parcel: Parcel, soil: Dict[str, Any], climate: Dict[str, Any],
               season: Dict[str, Any], payload: Dict[str, Any],
               options: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    practices: List[Dict[str, Any]] = []
    irrigation_available = bool(payload.get("irrigation_available", False))

    practices.append({
        "key": "planting_window",
        "title": "Planting window",
        "data_status": "ESTIMATED",
        "basis": season,
        "recommendation": (
            f"Calendar heuristic: {season['label']}. Confirm sowing date with the local agricultural "
            "extension service and the chosen variety's thermal-time requirement."
        ),
        "caveats": ["No calibrated GDD planting window is available for this parcel.",
                    "Frost risk (temperate zone) must be checked against local frost dates."],
    })

    if climate.get("status") == "REAL" and climate.get("annual_rain_mm") is not None:
        water_note = (
            f"Observed annual reference rainfall ≈ {climate['annual_rain_mm']:.0f} mm from {climate.get('source')}."
        )
        status = "ESTIMATED"
    else:
        water_note = "Rainfall reference series unavailable; rainfed feasibility cannot be asserted."
        status = "UNAVAILABLE"
    practices.append({
        "key": "water_strategy",
        "title": "Water strategy",
        "data_status": status,
        "basis": {"irrigation_available": irrigation_available, "climate_status": climate.get("status")},
        "recommendation": (
            water_note + (" Supplemental irrigation appears feasible if infrastructure exists; schedule by soil moisture, not fixed calendars."
                          if irrigation_available else
                          " Rainfed system: prefer drought-tolerant crops and water-harvesting contours until irrigation data exist.")
        ),
        "caveats": ["FAO-56 ET0-based scheduling requires daily weather data and soil water-holding capacity.",
                    "No irrigation volume prescription is issued without a soil water balance."],
        "references": ["ref_fao56", "ref_nasa_power"],
    })

    ph = soil.get("ph")
    if ph is not None:
        ph_note = "Slightly acidic to neutral range; maintain organic matter additions." if 5.5 <= ph <= 7.0 else (
            "Acidic profile: validate with a laboratory analysis before any amendment." if ph < 5.5
            else "Alkaline profile: validate micronutrient availability with laboratory analysis."
        )
        soil_status = "ESTIMATED"
    else:
        ph_note = "No stored soil pH; physical sampling and laboratory analysis are required before amendment decisions."
        soil_status = "UNAVAILABLE"
    practices.append({
        "key": "soil_fertility",
        "title": "Soil fertility note",
        "data_status": soil_status,
        "basis": {"soil_status": soil.get("status"), "ph": ph, "source": soil.get("source")},
        "recommendation": ph_note,
        "caveats": ["No fertilizer dose or product recommendation is provided (guardrail).",
                    "SoilGrids values are 250 m model estimates, not parcel lab results."],
        "references": ["ref_soilgrids", "ref_fao_ecocrop"],
    })

    best = options[0] if options else None
    practices.append({
        "key": "rotation",
        "title": "Rotation and break crops",
        "data_status": "ESTIMATED",
        "basis": {"top_option": best["name_en"] if best else None},
        "recommendation": (
            "Include a legume (Fabaceae) break after cereal or tuber crops where rainfall permits; "
            "rotate families to reduce host-specific pest pressure."
        ),
        "caveats": ["Rotation suitability depends on market outlets and local equipment.",
                    "No crop guarantee is implied by the family-break rule."],
    })
    return practices


def advise_parcel(parcel: Parcel, db: Session, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    payload = payload or {}
    from app.agronomy_service import _climate_snapshot, _eo_snapshot, _soil_snapshot

    soil = _soil_snapshot(parcel, db)
    climate = _climate_snapshot(parcel)
    eo = _eo_snapshot(parcel, db)
    season = _season_context(parcel, payload)
    options = _crop_options(parcel, db, soil, climate)
    practices = _practices(parcel, soil, climate, season, payload, options)

    missing: List[Dict[str, str]] = []
    for key, snap in [("soil_profile", soil), ("climate_series", climate), ("eo_vigor", eo)]:
        if snap.get("status") != "REAL":
            missing.append({"component": key, "reason": snap.get("reasons") or ["Component unavailable; advice is conditional."]})
    for practice in practices:
        if practice["data_status"] == "UNAVAILABLE":
            missing.append({"component": practice["key"], "reason": practice["caveats"][0]})

    # Local Axis 3 scientific records matched to the leading crop (metadata only).
    scientific: List[Dict[str, Any]] = []
    try:
        from app.science.retrieval import search_science
        query_terms = " ".join(
            o["name_en"] or o["scientific_name"] or "" for o in options[:2]
        ).strip() or "agronomy soil water"
        science = search_science(query_terms, db=db, top_k=3, allow_live=False)
        scientific = [
            {
                "title": r.get("title"), "year": r.get("year"), "url": r.get("url") or r.get("landing_url"),
                "doi": r.get("doi"), "data_status": r.get("data_status"),
                "license": (r.get("license") or {}).get("spdx") or (r.get("license") or {}).get("access_status"),
                "fulltext_policy": r.get("fulltext_policy"),
            }
            for r in science.get("results", [])
        ]
    except Exception as exc:  # pragma: no cover - evidence layer must not break advice
        logger.warning("Knowledge engine science lookup degraded: %s", exc)

    provenance = [build_provenance(
        source="Agricultural Knowledge Engine (rules + structured crop profiles)",
        status=DataStatus.ESTIMATED,
        method="site_context_fused_advisory_blocks",
        uncertainty="Adaptive heuristic advice; components retain their own REAL/ESTIMATED/UNAVAILABLE status.",
        limitations=[
            "No yield, profit or dosage guarantee.",
            "Confirm practices with local extension services (ASTA Luxembourg / DRAE Madagascar).",
            "Scientific records are metadata/abstract references; open the publisher source for details.",
        ],
        model_or_method_version="knowledge-engine-v1.0",
        reproducibility={"components": {"soil": soil.get("status"), "climate": climate.get("status"),
                                         "eo": eo.get("status")}},
    ).model_dump()]

    return {
        "parcel_id": parcel.id,
        "data_status": DataStatus.ESTIMATED.value,
        "site_context": {"soil": soil, "climate": climate, "eo_vigor": eo},
        "season": season,
        "crop_options": options,
        "practices": practices,
        "missing_knowledge": missing,
        "scientific_references": scientific,
        "curated_references": ["ref_fao_ecocrop", "ref_fao56", "ref_soilgrids", "ref_nasa_power"],
        "provenance": provenance,
        "disclaimer": (
            "Decision support only. Not an agronomic prescription, pesticide recommendation or "
            "certified yield forecast. Missing evidence is reported, not filled with assumptions."
        ),
    }
