"""
TerraLux AI — Multimodal Context Fusion (Mission 0.5, English-only)

Combines genuine computer-vision predictions (when available) with recorded
parcel observations (weather/climate and soil). Never fabricates missing
weather, soil, or vision confidence scores.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Observation, Parcel, SoilProfile

logger = logging.getLogger("terralux.context_fusion")


def calculate_disease_plausibility(
    disease_id: str,
    weather_data: Dict[str, Optional[float]],
    soil_data: Dict[str, Optional[float]],
) -> Tuple[Optional[float], Optional[float], str]:
    """
    Evaluates climate and soil plausibility strictly from available observations.
    Returns (climate_plausibility_or_None, soil_plausibility_or_None, explanation).
    """
    rh = weather_data.get("humidity")
    temp = weather_data.get("temp")
    rain_14d = weather_data.get("rain_recent")
    ph = soil_data.get("ph")
    nitrogen = soil_data.get("nitrogen")

    disease_key = (disease_id or "").lower()
    clim_score: Optional[float] = None
    soil_score: Optional[float] = None
    parts: List[str] = []

    if "mildiou" in disease_key or "blight" in disease_key:
        if rh is not None and temp is not None:
            clim_score = 0.95 if (rh >= 85.0 and 15.0 <= temp <= 27.0) else (0.70 if rh >= 75.0 else 0.35)
            parts.append(
                f"Recorded NASA POWER conditions ({rh:.1f}% RH, {temp:.1f} °C) "
                f"{'strongly favor' if clim_score >= 0.85 else 'moderately match' if clim_score >= 0.6 else 'do not strongly favor'} blight development."
            )
        if ph is not None:
            soil_score = 0.80 if ph < 6.8 else 0.60
            parts.append(f"Recorded SoilGrids pH ({ph:.1f}) was factored into the soil context.")

    elif "fusariose" in disease_key or "fusarium" in disease_key:
        if rain_14d is not None:
            clim_score = 0.90 if rain_14d < 15.0 else 0.40
            parts.append(f"Recent rainfall ({rain_14d:.1f} mm) was evaluated for vascular wilt stress.")
        if ph is not None:
            soil_score = 0.92 if ph < 6.0 else 0.45
            parts.append(f"Recorded SoilGrids pH ({ph:.1f}) indicates {'elevated' if ph < 6.0 else 'lower'} Fusarium susceptibility.")

    elif "carence" in disease_key or "azot" in disease_key or "nitrogen" in disease_key:
        if rh is not None and temp is not None:
            clim_score = 0.70
        if nitrogen is not None:
            soil_score = 0.95 if nitrogen < 1.2 else 0.30
            parts.append(f"Recorded SoilGrids total nitrogen ({nitrogen:.2f} g/kg) was evaluated for chlorosis plausibility.")

    elif "rouille" in disease_key or "rust" in disease_key:
        if rh is not None and temp is not None:
            clim_score = 0.90 if (rh >= 88.0 and 18.0 <= temp <= 25.0) else 0.50
            parts.append(
                f"Recorded NASA POWER conditions ({temp:.1f} °C, {rh:.0f}% RH) were assessed for rust spore germination."
            )
        if ph is not None:
            soil_score = 0.75

    elif "pyriculariose" in disease_key or "blast" in disease_key:
        if rh is not None and temp is not None:
            clim_score = 0.92 if (rh >= 80.0 and temp >= 24.0) else 0.50
            parts.append(
                f"Recorded NASA POWER tropical conditions ({temp:.1f} °C, {rh:.0f}% RH) were assessed for rice blast risk."
            )
        if ph is not None:
            soil_score = 0.85 if ph <= 6.2 else 0.60
            parts.append(f"Recorded SoilGrids pH ({ph:.1f}) was included in soil plausibility.")

    else:
        if rh is not None and temp is not None:
            clim_score = 0.65
            parts.append(f"Recorded NASA POWER climate ({temp:.1f} °C, {rh:.1f}% RH) noted for general context.")
        if ph is not None:
            soil_score = 0.65
            parts.append(f"Recorded SoilGrids pH ({ph:.1f}) noted for general context.")

    if not parts:
        explanation = "No recorded NASA POWER or SoilGrids observations are available in the database for this parcel."
    else:
        explanation = " ".join(parts)

    return clim_score, soil_score, explanation


def contextualize_diagnosis(image_result: Dict[str, Any], parcel_id: str, db: Session) -> Dict[str, Any]:
    """
    Fuses genuine vision predictions with real DB observations.
    When no valid vision prediction exists (e.g., model_unavailable, poor_quality,
    unsupported_subject, no_image, insufficient_evidence), NEVER computes a fake
    contextual confidence score.
    """
    status = str(image_result.get("status") or "model_unavailable")
    raw_conf = image_result.get("confidence")
    model_info = image_result.get("model_info")
    image_quality = image_result.get("image_quality")
    symptom_indicators = image_result.get("symptom_indicators")
    limitations = list(image_result.get("limitations") or [])
    next_steps = list(image_result.get("next_steps") or [])
    data_sources: List[str] = ["pillow_numpy_image_qa"] if image_quality else []

    # Non-prediction statuses: return honest result without fabricated fusion math
    if status not in {"predicted", "uncertain"} or raw_conf is None:
        if status == "model_unavailable":
            explanation = (
                "Image quality and foliage checks passed, but no validated plant-disease classification "
                "model is currently deployed. No disease diagnosis or contextual confidence score was generated."
            )
        elif status == "poor_quality":
            explanation = image_result.get("warning") or "Image quality is insufficient for reliable analysis."
        elif status == "unsupported_subject":
            explanation = image_result.get("warning") or "The image does not appear to show plant foliage."
        elif status == "no_image":
            explanation = "No leaf photograph was uploaded for visual analysis."
        else:
            explanation = image_result.get("warning") or "Insufficient visual evidence to produce a reliable prediction."

        return {
            "status": status,
            "final_diagnosis": str(image_result.get("label") or "Inconclusive"),
            "image_confidence": None,
            "climate_plausibility": None,
            "soil_plausibility": None,
            "contextual_confidence": None,
            "explanation": explanation,
            "warning": image_result.get("warning"),
            "top_3_image": image_result.get("top_3") or [],
            "model_info": model_info,
            "image_quality": image_quality,
            "symptom_indicators": symptom_indicators,
            "data_sources_used": data_sources,
            "limitations": limitations,
            "next_steps": next_steps,
        }

    # Genuine model prediction path: fetch REAL parcel observations only (no silent defaults)
    obs_rh = (
        db.query(Observation)
        .filter(Observation.parcel_id == parcel_id, Observation.variable.in_(["humidity", "RH2M"]))
        .first()
    )
    obs_temp = (
        db.query(Observation)
        .filter(Observation.parcel_id == parcel_id, Observation.variable.in_(["temp", "T2M"]))
        .first()
    )
    soil_profile = (
        db.query(SoilProfile)
        .filter(SoilProfile.parcel_id == parcel_id, SoilProfile.depth_cm.in_(["0-5", "0-5cm"]))
        .first()
    )

    weather_data: Dict[str, Optional[float]] = {
        "humidity": float(obs_rh.value) if obs_rh and obs_rh.value is not None else None,
        "temp": float(obs_temp.value) if obs_temp and obs_temp.value is not None else None,
        "rain_recent": None,
    }
    soil_data: Dict[str, Optional[float]] = {
        "ph": float(soil_profile.ph) if soil_profile and soil_profile.ph is not None else None,
        "nitrogen": float(soil_profile.nitrogen) if soil_profile and soil_profile.nitrogen is not None else None,
    }

    if model_info and model_info.get("name"):
        data_sources.append(f"cv_model:{model_info['name']}")
    if weather_data["humidity"] is not None or weather_data["temp"] is not None:
        data_sources.append("nasa_power_db_observations")
    if soil_data["ph"] is not None or soil_data["nitrogen"] is not None:
        data_sources.append("soilgrids_db_profile")

    image_conf = float(raw_conf)
    disease_id = str(image_result.get("disease_id") or "")
    disease_label = str(image_result.get("label") or "Model prediction")

    clim_plaus, soil_plaus, context_explanation = calculate_disease_plausibility(disease_id, weather_data, soil_data)

    # Renormalize weights strictly across available signals (never invent missing scores)
    weighted_sum = settings.WEIGHT_FUSION_IMAGE * image_conf
    total_weight = settings.WEIGHT_FUSION_IMAGE
    if clim_plaus is not None:
        weighted_sum += settings.WEIGHT_FUSION_CLIMATE * clim_plaus
        total_weight += settings.WEIGHT_FUSION_CLIMATE
    else:
        limitations.append("Recent climate observations missing from database; climate plausibility was not scored.")
    if soil_plaus is not None:
        weighted_sum += settings.WEIGHT_FUSION_SOIL * soil_plaus
        total_weight += settings.WEIGHT_FUSION_SOIL
    else:
        limitations.append("SoilGrids profile missing from database; soil plausibility was not scored.")

    contextual_conf = round(weighted_sum / total_weight, 2)

    warning = image_result.get("warning")
    if contextual_conf < 0.50:
        warning = (
            "Uncertain diagnosis. Combined image confidence and available agro-climatic evidence "
            "are below 50%. Consult an agronomic technician before taking action."
        )

    return {
        "status": status,
        "final_diagnosis": disease_label,
        "image_confidence": round(image_conf, 2),
        "climate_plausibility": round(clim_plaus, 2) if clim_plaus is not None else None,
        "soil_plausibility": round(soil_plaus, 2) if soil_plaus is not None else None,
        "contextual_confidence": contextual_conf,
        "explanation": context_explanation,
        "warning": warning,
        "top_3_image": image_result.get("top_3") or [],
        "model_info": model_info,
        "image_quality": image_quality,
        "symptom_indicators": symptom_indicators,
        "data_sources_used": data_sources,
        "limitations": limitations,
        "next_steps": next_steps,
    }
