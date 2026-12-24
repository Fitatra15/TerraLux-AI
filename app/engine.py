"""
TerraLux AI — Moteur de Décision Agronomique Explicable (engine.py)
Système expert agronomique :
1. Filtre pays (F9) strict via plant_countries
2. Scoring multicritère (0-100) : Climat (40%), Pédologie (30%), Rotation (30%)
3. Génération explicite de justifications scientifiques avec valeurs numériques et plages de référence
4. Top 3 des cultures recommandées persisté dans la table recommendations
"""
import logging
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)
from app.models import (
    Parcel, Plant, PlantCountry, SoilProfile, Observation,
    CropHistory, Recommendation
)
from app.schemas import CropRecommendationItem, RecommendationReason
from app.config import settings
from app.realtime_weather import get_realtime_weather_open_meteo
from app.economics import get_crop_economic_data, EUR_TO_MGA, _crop_label

def calculate_climate_score(plant: Plant, mean_temp: float, annual_rain: float) -> tuple[float, list[str], list[str]]:
    """
    Calcule l'adéquation climatique (0-100) et génère les justifications.
    Pondération : 50% température, 50% pluviométrie.
    """
    positives = []
    negatives = []

    # 1. Température
    t_min = plant.temp_min or 15.0
    t_max = plant.temp_max or 30.0
    t_opt = (t_min + t_max) / 2.0
    t_span = max(1.0, (t_max - t_min) / 2.0)

    if t_min <= mean_temp <= t_max:
        # Score entre 90 et 100 selon proximité du centre optimal
        proximity = 1.0 - (abs(mean_temp - t_opt) / t_span)
        temp_score = 90.0 + 10.0 * max(0.0, min(1.0, proximity))
        positives.append(f"Mean temperature {mean_temp:.1f}°C within the optimum range ({t_min:.1f}-{t_max:.1f}°C)")
    elif mean_temp < t_min:
        diff = t_min - mean_temp
        temp_score = max(0.0, 90.0 - diff * 15.0)
        negatives.append(f"Mean temperature {mean_temp:.1f}°C too low (optimum {t_min:.1f}-{t_max:.1f}°C)")
    else:
        diff = mean_temp - t_max
        temp_score = max(0.0, 90.0 - diff * 15.0)
        negatives.append(f"Mean temperature {mean_temp:.1f}°C too high (optimum {t_min:.1f}-{t_max:.1f}°C)")

    # 2. Pluviométrie
    r_min = plant.rain_min or 600.0
    r_max = plant.rain_max or 1500.0
    r_opt = (r_min + r_max) / 2.0
    r_span = max(50.0, (r_max - r_min) / 2.0)

    if r_min <= annual_rain <= r_max:
        r_prox = 1.0 - (abs(annual_rain - r_opt) / r_span)
        rain_score = 90.0 + 10.0 * max(0.0, min(1.0, r_prox))
        positives.append(f"Annual rainfall {annual_rain:.0f} mm within the optimal range ({r_min:.0f}-{r_max:.0f} mm)")
    elif annual_rain < r_min:
        diff = r_min - annual_rain
        rain_score = max(0.0, 90.0 - (diff / 10.0))
        negatives.append(f"Water deficit: {annual_rain:.0f} mm against a minimum requirement of {r_min:.0f} mm")
    else:
        diff = annual_rain - r_max
        rain_score = max(0.0, 90.0 - (diff / 15.0))
        negatives.append(f"Rainfall surplus: {annual_rain:.0f} mm (optimal range {r_min:.0f}-{r_max:.0f} mm)")

    # Climat : si la température OU la pluie est hors seuil létal/critique, pénalité sévère
    if mean_temp < (t_min - 10.0) or mean_temp > (t_max + 10.0):
        temp_score = 0.0
    if annual_rain < (r_min * 0.3) or annual_rain > (r_max * 2.5):
        rain_score = 0.0

    climate_score = 0.5 * temp_score + 0.5 * rain_score
    return round(climate_score, 1), positives, negatives

def calculate_soil_score(plant: Plant, ph: float, clay: float) -> tuple[float, list[str], list[str]]:
    """
    Calcule l'adéquation pédologique (0-100) et génère les justifications.
    """
    positives = []
    negatives = []

    ph_min = plant.ph_min or 5.5
    ph_max = plant.ph_max or 7.0
    ph_opt = (ph_min + ph_max) / 2.0
    ph_span = max(0.5, (ph_max - ph_min) / 2.0)

    if ph_min <= ph <= ph_max:
        ph_prox = 1.0 - (abs(ph - ph_opt) / ph_span)
        ph_score = 90.0 + 10.0 * max(0.0, min(1.0, ph_prox))
        positives.append(f"Surface pH {ph:.1f} ideal for this crop ({ph_min:.1f}-{ph_max:.1f})")
    elif ph < ph_min:
        diff = ph_min - ph
        ph_score = max(0.0, 90.0 - diff * 70.0)
        negatives.append(f"Soil too acidic: pH {ph:.1f} below tolerance ({ph_min:.1f}-{ph_max:.1f})")
    else:
        diff = ph - ph_max
        ph_score = max(0.0, 90.0 - diff * 70.0)
        negatives.append(f"Soil too alkaline: pH {ph:.1f} above tolerance ({ph_min:.1f}-{ph_max:.1f})")

    # Pénalité texture si sol très lourd pour tubercules/racines sensibles
    texture_penalty = 0.0
    if plant.type in ["tuber", "legume"] and clay > 44.0:
        if plant.name_fr == "Manioc":
            # Le manioc tolère les sols tropicaux lourds
            texture_penalty = 5.0 if clay > 52.0 else 0.0
        else:
            texture_penalty = 15.0
            negatives.append(f"Heavy clay texture ({clay:.0f}% clay) limiting root/tuber enlargement")
    elif clay >= 20.0:
        positives.append(f"Good water and nutrient retention capacity ({clay:.0f}% clay)")

    soil_score = max(0.0, ph_score - texture_penalty)
    return round(soil_score, 1), positives, negatives

def calculate_rotation_penalty(plant: Plant, parcel_id: str, db: Session, current_year: int) -> tuple[float, str]:
    """
    Règle de rotation des cultures :
    - Pénalité 100 (score = 0) si même famille cultivée l'année N-1
    - Pénalité 50 (score = 50) si même famille cultivée en N-2
    - Pénalité 0 (score = 100) sinon
    """
    history = db.query(CropHistory).filter(CropHistory.parcel_id == parcel_id).all()
    if not history:
        return 0.0, "No previous crop from the same botanical family recorded (free rotation)"

    family = plant.family
    same_family_prev_year = any(
        h.year == (current_year - 1) and h.plant and h.plant.family == family
        for h in history
    )
    if same_family_prev_year:
        return 100.0, f"Same botanical family ({family}) grown last year: high pest and disease carry-over risk"

    same_family_2years = any(
        h.year == (current_year - 2) and h.plant and h.plant.family == family
        for h in history
    )
    if same_family_2years:
        return 50.0, f"Same botanical family ({family}) present 2 years ago: moderately tight rotation"

    return 0.0, f"No {family} grown for 3 years: excellent break crop in the rotation"

def get_recommendation(parcel_id: str, db: Session) -> List[CropRecommendationItem]:
    """
    Point d'entrée du moteur TerraLux AI :
    Évalue toutes les plantes autorisées pour le pays de la parcelle.
    Retourne le Top 3 avec explications complètes.
    """
    parcel = db.query(Parcel).filter(Parcel.id == parcel_id).first()
    if not parcel:
        raise ValueError(f"Parcelle ID '{parcel_id}' introuvable.")

    country_code = parcel.country
    if not country_code or country_code == "UNKNOWN":
        country_code = "MDG" if parcel.latitude < 0 else "LUX"

    # 1. FILTRE PAYS STRICT (F9)
    plant_entries = (
        db.query(Plant)
        .join(PlantCountry, Plant.id == PlantCountry.plant_id)
        .filter(PlantCountry.country_code == country_code)
        .all()
    )

    if not plant_entries:
        raise ValueError(f"No plant registered for country '{country_code}' (F9 country filter).")

    # 2. Récupération des observations climatiques (NASA POWER)
    obs_temp = (
        db.query(Observation)
        .filter(Observation.parcel_id == parcel.id, Observation.variable == "temp")
        .order_by(Observation.date.desc())
        .first()
    )
    obs_rain = (
        db.query(Observation)
        .filter(Observation.parcel_id == parcel.id, Observation.variable == "rain")
        .order_by(Observation.date.desc())
        .first()
    )

    soil_profile = (
        db.query(SoilProfile)
        .filter(SoilProfile.parcel_id == parcel.id, SoilProfile.depth_cm.in_(["0-5", "0-5cm"]))
        .first()
    )

    # 3. Recent real-time weather (None when upstream is degraded; no certified-data claim).
    live_temp = None
    live_rain = None
    try:
        live_weather = get_realtime_weather_open_meteo(parcel.latitude, parcel.longitude)
        curr = live_weather.get("current", {})
        if curr.get("temperature_c") is not None:
            live_temp = float(curr["temperature_c"])
    except Exception:
        logger.debug("Realtime weather upstream degraded; falling back to calibrated observations.", exc_info=True)

    # Si pas d'observation directe, interpolation spatiale vers le point calibré le plus proche ayant des données
    if not obs_temp or not soil_profile:
        closest_parcel = (
            db.query(Parcel)
            .join(Observation, Parcel.id == Observation.parcel_id)
            .filter(Parcel.country == country_code, Parcel.id != parcel.id)
            .order_by(
                (Parcel.latitude - parcel.latitude) * (Parcel.latitude - parcel.latitude) +
                (Parcel.longitude - parcel.longitude) * (Parcel.longitude - parcel.longitude)
            )
            .first()
        )
        if closest_parcel:
            if not obs_temp:
                obs_temp = db.query(Observation).filter(Observation.parcel_id == closest_parcel.id, Observation.variable == "temp").first()
            if not obs_rain:
                obs_rain = db.query(Observation).filter(Observation.parcel_id == closest_parcel.id, Observation.variable == "rain").first()
            if not soil_profile:
                soil_profile = db.query(SoilProfile).filter(SoilProfile.parcel_id == closest_parcel.id, SoilProfile.depth_cm.in_(["0-5", "0-5cm"])).first()

    # Priorité aux observations directes et données récentes
    region_natural = getattr(parcel, "region_natural", None)
    if not region_natural and country_code == "LUX":
        from app.luxembourg_geo import get_region_from_city
        region_natural = get_region_from_city(parcel.name or "") or ("Oesling" if parcel.latitude > 49.90 else "Gutland")

    # Paramètres climatiques et pédologiques par défaut calibrés par région
    if country_code == "LUX":
        if region_natural == "Oesling":
            default_temp = 8.8
            default_rain = 980.0
            default_ph = 5.9
            default_clay = 19.0
        else:
            default_temp = 10.5
            default_rain = 845.0
            default_ph = 6.6
            default_clay = 24.0
    else:
        default_temp = 26.5
        default_rain = 1350.0
        default_ph = 5.8
        default_clay = 48.0

    mean_temp = obs_temp.value if obs_temp else (live_temp if live_temp is not None else default_temp)
    annual_rain = obs_rain.value if obs_rain else default_rain
    ph = soil_profile.ph if soil_profile and soil_profile.ph else default_ph
    clay = soil_profile.clay if soil_profile and soil_profile.clay else default_clay

    current_year = datetime.now(timezone.utc).year

    scored_crops = []

    for plant in plant_entries:
        # Climat (40%)
        clim_score, clim_pos, clim_neg = calculate_climate_score(plant, mean_temp, annual_rain)
        
        # Pédologie (30%)
        soil_score, soil_pos, soil_neg = calculate_soil_score(plant, ph, clay)
        
        # Rotation (30%)
        rot_penalty, rot_reason = calculate_rotation_penalty(plant, parcel.id, db, current_year)
        rot_score = max(0.0, 100.0 - rot_penalty)

        # Score global pondéré avec pondération de priorité agronomique et alimentaire
        base_score = (
            settings.WEIGHT_CLIMATE * clim_score +
            settings.WEIGHT_SOIL * soil_score +
            settings.WEIGHT_ROTATION * rot_score
        )

        # Facteur agronomique : valorise les cultures vivrières et de rente majeures
        priority_multiplier = 1.0
        if plant.type in ["cereal", "tree", "cash_crop", "vine", "oilseed"]:
            priority_multiplier = 1.05
        elif plant.type in ["tuber"]:
            priority_multiplier = 1.03
        elif plant.type in ["legume", "fruit"]:
            priority_multiplier = 1.01

        # Spécificités agro-climatiques régionales Luxembourg (Oesling vs Gutland)
        geo_positives = []
        geo_negatives = []
        if country_code == "LUX":
            if region_natural == "Oesling":
                if plant.name_fr in ["Pomme de terre", "Avoine", "Seigle", "Colza d'hiver"]:
                    priority_multiplier *= 1.08
                    geo_positives.append(
                        f"Oesling region (Ardennes plateau): cool climate ({mean_temp:.1f}°C) and schist-quartzite soil (pH {ph:.1f}) highly favorable to {_crop_label(plant.name_fr)} hardiness"
                    )
                elif plant.name_fr in ["Vigne", "Maïs ensilage"]:
                    priority_multiplier *= 0.82
                    geo_negatives.append(
                        f"Oesling constraint: elevation and acidic schist soils do not match the thermal requirements of {_crop_label(plant.name_fr)}"
                    )
            elif region_natural == "Gutland":
                if plant.name_fr in ["Blé d'hiver", "Orge d'hiver", "Colza d'hiver", "Vigne"]:
                    priority_multiplier *= 1.05
                    geo_positives.append(
                        f"Gutland region (Bon Pays): temperate climate ({mean_temp:.1f}°C) and deep marl-limestone soils (pH {ph:.1f}) ideal for {_crop_label(plant.name_fr)}"
                    )

        # 4. Modulateur technico-économique & Risque Marché / Inflation 2025-2026
        area_ha = float(parcel.area_ha or 1.0)
        eco = get_crop_economic_data(plant, country_code)
        yield_t_ha = eco["yield_t_ha"]
        total_prod_t = round(yield_t_ha * area_ha, 2)
        price_t = eco["price_eur_t"]
        input_cost_ha = eco["input_cost_eur_ha"]

        gross_rev_eur = round(total_prod_t * price_t, 2)
        input_cost_total_eur = round(input_cost_ha * area_ha, 2)
        net_margin_eur = round(gross_rev_eur - input_cost_total_eur, 2)
        gross_rev_mga = round(gross_rev_eur * EUR_TO_MGA, 0) if country_code == "MDG" else None

        # score_rentabilite = (revenu_brut - coût_intrants) / surface (€/ha)
        score_rentabilite = net_margin_eur / max(0.1, area_ha)

        eco_positives = []
        eco_negatives = []

        # Si score_rentabilité négatif : pénalité modérée
        if score_rentabilite <= 0:
            priority_multiplier *= 0.95
            eco_negatives.append(f"Negative profitability ({score_rentabilite:.0f} EUR/ha): input costs exceed estimated revenue")
        elif score_rentabilite >= 900.0:
            priority_multiplier *= 1.02
            eco_positives.append(f"High estimated net economic margin: {score_rentabilite:.0f} EUR/ha")

        # Market-risk modulation: measured penalty or bonus that preserves agronomic suitability.
        if eco["risk_level"] == "High":
            priority_multiplier *= 0.98
            eco_negatives.append(f"High market risk: {eco['justification']}")
        elif eco["risk_level"] == "Low":
            if plant.name_fr in ["Colza d'hiver", "Manioc", "Cacaoyer", "Pomme de terre"]:
                priority_multiplier *= 1.03
            eco_positives.append(f"Low market risk: {eco['justification']}")

        final_score = min(100.0, round(base_score * priority_multiplier, 1))

        all_positives = clim_pos + soil_pos + geo_positives + eco_positives
        all_negatives = clim_neg + soil_neg + geo_negatives + eco_negatives
        if not all_negatives:
            all_negatives.append("No major agronomic constraint identified")
        if not all_positives:
            all_positives.append("General ecological tolerance")

        reasons = RecommendationReason(
            positive=all_positives,
            negative=all_negatives,
            rotation=rot_reason
        )

        item = CropRecommendationItem(
            plant_id=plant.id,
            name=_crop_label(plant.name_fr) or plant.name_fr,
            plant_name_fr=plant.name_fr,
            scientific_name=plant.scientific_name,
            score=final_score,
            reasons=reasons,
            yield_t_ha=yield_t_ha,
            expected_yield_t=total_prod_t,
            price_eur_t=price_t,
            gross_revenue_eur=gross_rev_eur,
            gross_revenue_mga=gross_rev_mga,
            input_cost_eur=input_cost_total_eur,
            net_margin_eur=net_margin_eur,
            market_risk=eco["risk_level"],
            market_risk_justification=eco["justification"]
        )
        scored_crops.append(item)

    # Trier par score décroissant
    scored_crops.sort(key=lambda x: x.score, reverse=True)
    top3 = scored_crops[:3]

    # Persist recommendations with the canonical engine version (rules-v2).
    try:
        # Remove previous recommendations for this parcel
        db.query(Recommendation).filter(Recommendation.parcel_id == parcel.id).delete()
        for rec in top3:
            db.add(Recommendation(
                parcel_id=parcel.id,
                plant_id=rec.plant_id,
                score=rec.score,
                reasons=rec.reasons.model_dump(),
                engine_version="rules-v2"
            ))
        db.commit()
    except Exception:
        db.rollback()

    return top3
