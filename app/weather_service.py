"""
TerraLux AI — Phase 1 weather & disease engine (app/weather_service.py)

Méthode affichée aux utilisateurs :
- Temps réel       : Open-Meteo current (température, humidité, pluie, vent).
- Référence 12 mois: NASA POWER daily (pluie, température, humidité) finissant J-4.
- Prévision        : Open-Meteo daily, plafond réaliste de 16 jours ; au-delà,
                    scénarios par stade et normales, sans chiffrage certain.
- Maladies         : règles culture × température × humidité observée récente.

Aucune clé API requise ; chaque fonction dégrade proprement hors réseau.
"""
from __future__ import annotations

import math
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, List, Optional

import requests

logger = logging.getLogger("terralux.weather_service")

_CACHE: Dict[str, Any] = {}
_TTL = 600


def _cached(key: str, ttl: int, producer):
    entry = _CACHE.get(key)
    now = datetime.now(timezone.utc).timestamp()
    if entry and now - entry["ts"] < ttl:
        return entry["data"]
    data = producer()
    _CACHE[key] = {"ts": now, "data": data}
    return data


# ---------------------------------------------------------------------------
# 1. Temps réel + prévision plafonnée à 16 jours
# ---------------------------------------------------------------------------
def get_current_and_forecast(lat: float, lon: float, days: int = 16) -> Dict[str, Any]:
    """Open-Meteo : conditions actuelles et prévision quotidienne (1..16 jours)."""
    days = max(1, min(16, int(days)))
    key = f"om_fc_{lat:.3f}_{lon:.3f}_{days}"

    def producer():
        url = "https://api.open-meteo.com/v1/forecast"
        params = {
            "latitude": round(lat, 4),
            "longitude": round(lon, 4),
            "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m,et0_fao_evapotranspiration",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max,et0_fao_evapotranspiration",
            "forecast_days": days,
            "timezone": "auto",
        }
        try:
            resp = requests.get(url, params=params, timeout=8)
            resp.raise_for_status()
            raw = resp.json()
            cur = raw.get("current", {})
            daily = raw.get("daily", {})
            rows = []
            for i, date in enumerate(daily.get("time", [])):
                rows.append({
                    "date": date,
                    "temp_max_c": daily.get("temperature_2m_max", [None] * (i + 1))[i],
                    "temp_min_c": daily.get("temperature_2m_min", [None] * (i + 1))[i],
                    "rain_mm": (daily.get("precipitation_sum") or [None] * (i + 1))[i],
                    "rain_prob_pct": (daily.get("precipitation_probability_max") or [None] * (i + 1))[i],
                    "wind_max_kmh": (daily.get("wind_speed_10m_max") or [None] * (i + 1))[i],
                    "et0_mm": (daily.get("et0_fao_evapotranspiration") or [None] * (i + 1))[i],
                })
            alerts = []
            for row in rows[:5]:
                if row["rain_mm"] and row["rain_mm"] >= 25:
                    alerts.append({"type": "heavy_rain", "date": row["date"],
                                   "message": f"{row['rain_mm']:.1f} mm prévus le {row['date']} : prévoir drainage."})
                if row["temp_max_c"] and row["temp_max_c"] >= 33:
                    alerts.append({"type": "heat", "date": row["date"],
                                   "message": f"{row['temp_max_c']:.1f} °C max le {row['date']} : stress hydrique probable."})
                if row["temp_min_c"] is not None and row["temp_min_c"] <= 1:
                    alerts.append({"type": "frost", "date": row["date"],
                                   "message": f"{row['temp_min_c']:.1f} °C min le {row['date']} : risque de gel."})
                if row["wind_max_kmh"] and row["wind_max_kmh"] >= 60:
                    alerts.append({"type": "wind", "date": row["date"],
                                   "message": f"Rafales à {row['wind_max_kmh']:.0f} km/h le {row['date']} : arrimer les abris."})
            return {
                "data_mode": "live",
                "source": "Open-Meteo Forecast (gratuit, sans clé)",
                "coordinates": {"latitude": round(lat, 4), "longitude": round(lon, 4)},
                "current": {
                    "temperature_c": cur.get("temperature_2m"),
                    "relative_humidity_pct": cur.get("relative_humidity_2m"),
                    "precipitation_mm": cur.get("precipitation"),
                    "wind_speed_kmh": cur.get("wind_speed_10m"),
                    "et0_mm": cur.get("et0_fao_evapotranspiration"),
                    "weather_code": cur.get("weather_code"),
                    "observed_at": cur.get("time"),
                },
                "forecast_days": rows,
                "short_term_alerts": alerts,
                "horizon_note": "Prévision fiable jusqu'à 16 jours ; au-delà, utiliser les scénarios par culture/stade, non une prévision déterministe.",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }
        except Exception as exc:
            logger.warning("Open-Meteo indisponible (%s)", exc)
            return {
                "data_mode": "degraded",
                "source": "Open-Meteo (indisponible — mode dégradé)",
                "coordinates": {"latitude": round(lat, 4), "longitude": round(lon, 4)},
                "current": {},
                "forecast_days": [],
                "short_term_alerts": [],
                "horizon_note": "Service temporairement inaccessible ; réessayer plus tard.",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }

    return _cached(key, _TTL, producer)


# ---------------------------------------------------------------------------
# 2. Référence des 12 derniers mois (NASA POWER, marge J-4)
# ---------------------------------------------------------------------------
def get_reference_12_months(lat: float, lon: float) -> Dict[str, Any]:
    """Bilan climatique annuel glissant : pluie, température, humidité, jours secs/humides."""
    end = datetime.now(timezone.utc) - timedelta(days=4)
    start = end - timedelta(days=365)
    key = f"pow_ref_{lat:.3f}_{lon:.3f}_{end.strftime('%Y%m%d')}"

    def producer():
        url = "https://power.larc.nasa.gov/api/temporal/daily/point"
        params = {
            "parameters": "PRECTOTCORR,T2M,RH2M",
            "community": "AG",
            "latitude": round(lat, 4),
            "longitude": round(lon, 4),
            "start": start.strftime("%Y%m%d"),
            "end": end.strftime("%Y%m%d"),
            "format": "JSON",
        }
        try:
            resp = requests.get(url, params=params, timeout=15)
            resp.raise_for_status()
            props = resp.json().get("properties", {}).get("parameter", {})
            rain = {k: v for k, v in props.get("PRECTOTCORR", {}).items() if v >= 0}
            temp = {k: v for k, v in props.get("T2M", {}).items() if v > -90}
            rh = {k: v for k, v in props.get("RH2M", {}).items() if v >= 0}
            rain_vals = list(rain.values())
            temp_vals = list(temp.values())
            rh_vals = list(rh.values())
            dry_days = sum(1 for v in rain_vals if v < 1.0)
            wet_days = sum(1 for v in rain_vals if v >= 10.0)
            humid_days = sum(1 for v in rh_vals if v >= 85.0)
            return {
                "data_mode": "live",
                "source": "NASA POWER daily (satellite de référence, publication J-4)",
                "period": {"start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d")},
                "days_observed": len(rain_vals),
                "total_rain_mm": round(sum(rain_vals), 1),
                "mean_temperature_c": round(sum(temp_vals) / len(temp_vals), 1) if temp_vals else None,
                "mean_relative_humidity_pct": round(sum(rh_vals) / len(rh_vals), 1) if rh_vals else None,
                "dry_days_lt_1mm": dry_days,
                "wet_days_ge_10mm": wet_days,
                "humid_days_rh_ge_85pct": humid_days,
                "interpretation": (
                    "Bilan des 12 derniers mois — base de comparaison pour le choix des cultures et le calage des stades. "
                    "Ne pas confondre avec une prévision."
                ),
            }
        except Exception as exc:
            logger.warning("NASA POWER référence indisponible (%s)", exc)
            return {
                "data_mode": "degraded",
                "source": "NASA POWER (indisponible — valeurs de référence indicatives)",
                "period": {"start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d")},
                "days_observed": 0,
                "total_rain_mm": None,
                "mean_temperature_c": None,
                "mean_relative_humidity_pct": None,
                "dry_days_lt_1mm": None,
                "wet_days_ge_10mm": None,
                "humid_days_rh_ge_85pct": None,
                "interpretation": "Référence annuelle temporairement indisponible.",
            }

    return _cached(key, 6 * 3600, producer)


# ---------------------------------------------------------------------------
# 3. Environnement récent (14 jours) pour les règles de maladies
# ---------------------------------------------------------------------------
def get_recent_environment(lat: float, lon: float, days: int = 14) -> Dict[str, Any]:
    """Moyenne récente température/humidité/pluie pour déclencher les règles sanitaires."""
    end = datetime.now(timezone.utc) - timedelta(days=4)
    start = end - timedelta(days=days)
    key = f"pow_env_{lat:.3f}_{lon:.3f}_{days}"

    def producer():
        url = "https://power.larc.nasa.gov/api/temporal/daily/point"
        params = {
            "parameters": "PRECTOTCORR,T2M,RH2M",
            "community": "AG",
            "latitude": round(lat, 4),
            "longitude": round(lon, 4),
            "start": start.strftime("%Y%m%d"),
            "end": end.strftime("%Y%m%d"),
            "format": "JSON",
        }
        try:
            resp = requests.get(url, params=params, timeout=12)
            resp.raise_for_status()
            props = resp.json().get("properties", {}).get("parameter", {})
            rain = [v for v in props.get("PRECTOTCORR", {}).values() if v >= 0]
            temp = [v for v in props.get("T2M", {}).values() if v > -90]
            rh = [v for v in props.get("RH2M", {}).values() if v >= 0]
            rh_series = list(props.get("RH2M", {}).values())
            return {
                "data_mode": "live",
                "period": {"start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d")},
                "mean_temperature_c": round(sum(temp) / len(temp), 1) if temp else None,
                "mean_relative_humidity_pct": round(sum(rh) / len(rh), 1) if rh else None,
                "cumulative_rain_mm": round(sum(rain), 1),
                "humid_days_rh_ge_90pct": sum(1 for v in rh_series if isinstance(v, (int, float)) and v >= 90),
                "source": "NASA POWER 14 derniers jours (J-4)",
            }
        except Exception as exc:
            logger.warning("Environnement récent indisponible (%s)", exc)
            return {
                "data_mode": "degraded",
                "period": {"start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d")},
                "mean_temperature_c": None,
                "mean_relative_humidity_pct": None,
                "cumulative_rain_mm": None,
                "humid_days_rh_ge_90pct": 0,
                "source": "NASA POWER (indisponible)",
            }

    return _cached(key, _TTL, producer)


# ---------------------------------------------------------------------------
# 4. Règles de maladies culture × climat récent
# ---------------------------------------------------------------------------
_DISEASE_RULES: List[Dict[str, Any]] = [
    {
        "keys": ["riz", "rice", "oryza"],
        "disease": "Pyriculariose du riz (Magnaporthe oryzae)",
        "window": {"temp": (22, 30), "rh_min": 80},
        "reason": "Chaleur (22–30 °C) et humidité relative ≥ 80 % favorisent les infections foliaires de riz.",
    },
    {
        "keys": ["pomme de terre", "tomate", "solanac", "potato", "tomato"],
        "disease": "Mildiou des solanacées (Phytophthora infestans)",
        "window": {"temp": (10, 22), "rh_min": 90, "wet_days": 2},
        "reason": "Humidité ≥ 90 % plusieurs jours et fraîcheur 10–22 °C sont les conditions classiques du mildiou.",
    },
    {
        "keys": ["manioc", "cassava"],
        "disease": "Mosaïque africaine du manioc (CMD) / bactériose foliaire",
        "window": {"temp": (24, 34), "rh_min": 60},
        "reason": "Chaleur marquée et feuillage vectorisé (aleurodes) ; observer feuilles jaunes et malformées.",
    },
    {
        "keys": ["vanille", "vanilla"],
        "disease": "Anthracnose / fusariose de la vanille",
        "window": {"temp": (24, 30), "rh_min": 85},
        "reason": "Humidité tropicale ≥ 85 % sur épis et tiges : surveiller taches brunes et chute de gousses.",
    },
    {
        "keys": ["cacao", "cocoa", "cacao tree"],
        "disease": "Pourriture brune des cabosses (Phytophthora palmivora)",
        "window": {"temp": (25, 30), "rh_min": 90},
        "reason": "Pluie fréquente et humidité saturante sur cabosses : éclaboussures et propagation du Phytophthora.",
    },
    {
        "keys": ["blé", "orge", "seigle", "wheat", "barley", "rye", "cereal"],
        "disease": "Septoriose / rouille des céréales",
        "window": {"temp": (8, 20), "rh_min": 80, "wet_days": 3},
        "reason": "Feuilles mouillées plusieurs jours sous 8–20 °C : tâches septoriques et spores de rouille.",
    },
]


def _crop_key(text: str) -> str:
    return (text or "").lower()


def assess_disease_risks(crop_name: Optional[str], env: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Évalue les risques sanitaires d'une culture au regard du climat récent."""
    name = _crop_key(crop_name or "")
    temp = env.get("mean_temperature_c")
    rh = env.get("mean_relative_humidity_pct")
    humid90 = env.get("humid_days_rh_ge_90pct") or 0
    results: List[Dict[str, Any]] = []

    for rule in _DISEASE_RULES:
        if not any(k in name for k in rule["keys"]):
            continue
        lo, hi = rule["window"]["temp"]
        rh_ok = rh is not None and rh >= rule["window"].get("rh_min", 0)
        temp_ok = temp is not None and lo <= temp <= hi
        wet_ok = humid90 >= rule["window"].get("wet_days", 0)
        if temp_ok and rh_ok and wet_ok:
            level, conf = "high", 0.82
        elif temp_ok and rh_ok:
            level, conf = "medium", 0.70
        elif rh_ok or wet_ok:
            level, conf = "low", 0.58
        else:
            level, conf = "low", 0.50
        results.append({
            "disease": rule["disease"],
            "risk_level": level,
            "confidence": conf,
            "reason": rule["reason"],
            "source": "Règle culturale × NASA POWER (14 j) ; à confirmer par observation et photo de feuille.",
            "observed": {
                "mean_temperature_c": temp,
                "mean_relative_humidity_pct": rh,
                "humid_days_rh_ge_90pct": humid90,
                "period": env.get("period"),
            },
        })

    if not results:
        results.append({
            "disease": "Risque sanitaire général : observation régulière du feuillage",
            "risk_level": "low",
            "confidence": 0.5,
            "reason": "Aucune règle spécifique à cette culture dans le référentiel local ; utiliser la photo de feuille pour affiner.",
            "source": "Moteur de règles de repli",
            "observed": env,
        })
    return results


# ---------------------------------------------------------------------------
# 5. Brief par stade (cultures de 3 à 38 mois ; pas de prévision certaine au-delà de 16 j)
# ---------------------------------------------------------------------------
_STAGE_TABLE: Dict[str, List[Dict[str, Any]]] = {
    "tropical_perennial": [
        {"stage": "semis", "label": "Semis / bouturage", "temp_window_c": (24, 32), "rain_mm_month": (80, 220),
         "focus": "Ombre légère, humidité constante, paillage ; éviter les pieds d'eau."},
        {"stage": "vegetative", "label": "Croissance végétative", "temp_window_c": (23, 31), "rain_mm_month": (100, 250),
         "focus": "Apports organiques, tuteurage vanille/cacao, surveillance des ravageurs de jeune feuille."},
        {"stage": "flowering", "label": "Floraison", "temp_window_c": (24, 30), "rain_mm_month": (90, 200),
         "focus": "Fraîcheur nocturne et bonne pollinisation manuelle pour la vanille ; excès de pluie = chute de fleurs."},
        {"stage": "production", "label": "Production / maturation", "temp_window_c": (23, 30), "rain_mm_month": (120, 260),
         "focus": "Récolte échelonnée, protection contre les chocs mécaniques, suivi mildiou/anthracnose sur Organes."},
        {"stage": "harvest", "label": "Récolte post-récolte", "temp_window_c": (22, 30), "rain_mm_month": (60, 180),
         "focus": "Séchage/conditionnement à l'abri de l'humidité, renouvellement du paillis."},
    ],
    "temperate_perennial": [
        {"stage": "semis", "label": "Semis / plantation", "temp_window_c": (8, 18), "rain_mm_month": (40, 90),
         "focus": "Sol ressuyé, profondeur de semis calibrée, protection contre les gelées tardives."},
        {"stage": "vegetative", "label": "Croissance", "temp_window_c": (12, 24), "rain_mm_month": (45, 100),
         "focus": "Fractionner les azotes selon le stade, surveiller les maladies foliaires par temps doux et humide."},
        {"stage": "flowering", "label": "Floraison / montaison", "temp_window_c": (14, 26), "rain_mm_month": (40, 90),
         "focus": "Résistance aux verse, pollinisation, éviter les excès d'azote."},
        {"stage": "production", "label": "Grainage / grossissement", "temp_window_c": (16, 28), "rain_mm_month": (35, 80),
         "focus": "Besoin en eau régulier mais drainage en excès ; suivi rouilles et septoriose."},
        {"stage": "harvest", "label": "Récolte", "temp_window_c": (15, 28), "rain_mm_month": (25, 70),
         "focus": "Taux d'humidité grain < 15–20 %, stockage ventilé, rotation culturale."},
    ],
}

_STAGE_ALIASES = {
    "semis": "semis", "seedling": "semis", "bouturage": "semis",
    "vegetative": "vegetative", "croissance": "vegetative", "growth": "vegetative",
    "flowering": "flowering", "floraison": "flowering", "bloom": "flowering",
    "production": "production", "maturation": "production", "fruit": "production",
    "harvest": "harvest", "récolte": "harvest", "recolte": "harvest", "harvesting": "harvest",
}


def stage_brief(country: str, crop_name: Optional[str], stage: str, reference: Dict[str, Any]) -> Dict[str, Any]:
    """Fiche de stade : fenêtre agro-climatique et risques ; aucun forecast au-delà de 16 jours."""
    stage_key = _STAGE_ALIASES.get((stage or "").lower(), stage or "vegetative")
    family = "temperate_perennial" if country == "LUX" else "tropical_perennial"
    rows = _STAGE_TABLE[family]
    row = next((r for r in rows if r["stage"] == stage_key), rows[1])

    region_risks = (
        ["Cyclones et fortes pluies de novembre à avril (Canal du Mozambique) : drainage, haies brise-vent, récolte avant passage.",
         "Saison sèche juillet–octobre : paillage, complément d'irrigation si disponible.",
         "Chaleur supérieure à 32 °C : stress floral et chute de jeunes fruits."]
        if country != "LUX" else
        ["Gelées tardives d'avril et précoces d'octobre : variétés et abris adaptés.",
         "Été sec (juin–août) : couverture du sol et irrigation d'appoint.",
         "Excès d'hiver humide : maladies foliaires et compaction des sols lourds."]
    )

    return {
        "data_mode": reference.get("data_mode", "degraded"),
        "crop_name": crop_name or "culture non renseignée",
        "country": country or "MDG",
        "stage": row["label"],
        "stage_key": row["stage"],
        "agronomic_window": {
            "temperature_c": {"min": row["temp_window_c"][0], "max": row["temp_window_c"][1]},
            "rainfall_mm_per_month": {"min": row["rain_mm_month"][0], "max": row["rain_mm_month"][1]},
        },
        "stage_focus": row["focus"],
        "known_risks": region_risks,
        "reference_12m": {
            "period": reference.get("period"),
            "total_rain_mm": reference.get("total_rain_mm"),
            "mean_temperature_c": reference.get("mean_temperature_c"),
            "mean_relative_humidity_pct": reference.get("mean_relative_humidity_pct"),
        },
        "forecast_limit_note": (
            "Les 16 prochains jours utilisent la prévision Open-Meteo ; les stades suivants (jusqu'à 38 mois) "
            "sont planifiés à partir de la référence climatologique et des observations de saison, pas d'une prévision certaine."
        ),
    }
