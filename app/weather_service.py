"""
TerraLux AI — Phase 1 weather & disease engine (app/weather_service.py)

Methodology exposed to users:
- Real-time:        Open-Meteo current (temperature, humidity, rain, wind).
- 12-mo reference:  NASA POWER daily (rain, temperature, humidity) ending D-4.
- Forecast:         Open-Meteo daily, capped realistically at 16 days; beyond that,
                    stage-based scenarios and climate references only, no deterministic claim.
- Disease watch:    crop × recent temperature × observed humidity rules.

No API key required; every function degrades gracefully offline.
"""
from __future__ import annotations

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
# 1. Real-time + forecast capped at 16 days
# ---------------------------------------------------------------------------
def get_current_and_forecast(lat: float, lon: float, days: int = 16) -> Dict[str, Any]:
    """Open-Meteo: current conditions and daily forecast (1..16 days)."""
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
                                   "message": f"{row['rain_mm']:.1f} mm expected on {row['date']}: prepare drainage."})
                if row["temp_max_c"] and row["temp_max_c"] >= 33:
                    alerts.append({"type": "heat", "date": row["date"],
                                   "message": f"{row['temp_max_c']:.1f} °C max on {row['date']}: likely water stress."})
                if row["temp_min_c"] is not None and row["temp_min_c"] <= 1:
                    alerts.append({"type": "frost", "date": row["date"],
                                   "message": f"{row['temp_min_c']:.1f} °C min on {row['date']}: frost risk."})
                if row["wind_max_kmh"] and row["wind_max_kmh"] >= 60:
                    alerts.append({"type": "wind", "date": row["date"],
                                   "message": f"Gusts up to {row['wind_max_kmh']:.0f} km/h on {row['date']}: secure shelters."})
            return {
                "data_mode": "live",
                "source": "Open-Meteo Forecast (public API, no key required)",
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
                "horizon_note": "Forecast limited to 16 days maximum; beyond that, use crop/stage scenarios rather than deterministic weather.",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }
        except Exception as exc:
            logger.warning("Open-Meteo unavailable (%s)", exc)
            return {
                "data_mode": "degraded",
                "source": "Open-Meteo (unavailable — degraded mode)",
                "coordinates": {"latitude": round(lat, 4), "longitude": round(lon, 4)},
                "current": {},
                "forecast_days": [],
                "short_term_alerts": [],
                "horizon_note": "Service temporarily unreachable; please try again later.",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }

    return _cached(key, _TTL, producer)


# ---------------------------------------------------------------------------
# 2. Rolling 12-month climate reference (NASA POWER, D-4 margin)
# ---------------------------------------------------------------------------
def get_reference_12_months(lat: float, lon: float) -> Dict[str, Any]:
    """Rolling annual climate summary: rain, temperature, humidity, dry/wet days."""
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
                "source": "NASA POWER daily (reference satellite reanalysis, D-4 lag)",
                "period": {"start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d")},
                "days_observed": len(rain_vals),
                "total_rain_mm": round(sum(rain_vals), 1),
                "mean_temperature_c": round(sum(temp_vals) / len(temp_vals), 1) if temp_vals else None,
                "mean_relative_humidity_pct": round(sum(rh_vals) / len(rh_vals), 1) if rh_vals else None,
                "dry_days_lt_1mm": dry_days,
                "wet_days_ge_10mm": wet_days,
                "humid_days_rh_ge_85pct": humid_days,
                "interpretation": (
                    "Rolling 12-month summary used as a comparison baseline for crop selection and stage timing. "
                    "Do not confuse with a weather forecast."
                ),
            }
        except Exception as exc:
            logger.warning("NASA POWER reference unavailable (%s)", exc)
            return {
                "data_mode": "degraded",
                "source": "NASA POWER (unavailable — reference data missing)",
                "period": {"start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d")},
                "days_observed": 0,
                "total_rain_mm": None,
                "mean_temperature_c": None,
                "mean_relative_humidity_pct": None,
                "dry_days_lt_1mm": None,
                "wet_days_ge_10mm": None,
                "humid_days_rh_ge_85pct": None,
                "interpretation": "Annual climate reference temporarily unavailable.",
            }

    return _cached(key, 6 * 3600, producer)


# ---------------------------------------------------------------------------
# 3. Recent environment (14 days) for disease-risk rules
# ---------------------------------------------------------------------------
def get_recent_environment(lat: float, lon: float, days: int = 14) -> Dict[str, Any]:
    """Recent temperature/humidity/rain average to drive crop disease watch rules."""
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
                "source": "NASA POWER last 14 days (D-4 lag)",
            }
        except Exception as exc:
            logger.warning("Recent environment unavailable (%s)", exc)
            return {
                "data_mode": "degraded",
                "period": {"start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d")},
                "mean_temperature_c": None,
                "mean_relative_humidity_pct": None,
                "cumulative_rain_mm": None,
                "humid_days_rh_ge_90pct": 0,
                "source": "NASA POWER (unavailable)",
            }

    return _cached(key, _TTL, producer)


# ---------------------------------------------------------------------------
# 4. Crop × recent weather disease-risk rules
# ---------------------------------------------------------------------------
_DISEASE_RULES: List[Dict[str, Any]] = [
    {
        "keys": ["riz", "rice", "oryza"],
        "disease": "Rice blast (Magnaporthe oryzae)",
        "window": {"temp": (22, 30), "rh_min": 80},
        "reason": "Warm conditions (22–30 °C) and relative humidity ≥ 80% favor foliar rice blast infections.",
    },
    {
        "keys": ["pomme de terre", "tomate", "solanac", "potato", "tomato"],
        "disease": "Late blight (Phytophthora infestans)",
        "window": {"temp": (10, 22), "rh_min": 90, "wet_days": 2},
        "reason": "Multi-day humidity ≥ 90% and cool temperatures (10–22 °C) are classic late blight conditions.",
    },
    {
        "keys": ["manioc", "cassava"],
        "disease": "Cassava mosaic disease (CMD) / bacterial blight",
        "window": {"temp": (24, 34), "rh_min": 60},
        "reason": "Persistent heat favors vector activity (whiteflies); inspect for yellow or malformed leaves.",
    },
    {
        "keys": ["vanille", "vanilla"],
        "disease": "Vanilla anthracnose / Fusarium wilt",
        "window": {"temp": (24, 30), "rh_min": 85},
        "reason": "Tropical humidity ≥ 85% around vines and stems: monitor for brown lesions and pod drop.",
    },
    {
        "keys": ["cacao", "cocoa", "cacao tree"],
        "disease": "Black pod rot (Phytophthora palmivora)",
        "window": {"temp": (25, 30), "rh_min": 90},
        "reason": "Frequent rainfall and saturated humidity promote splash dispersal of Phytophthora on pods.",
    },
    {
        "keys": ["blé", "orge", "seigle", "wheat", "barley", "rye", "cereal"],
        "disease": "Cereal Septoria leaf blotch / rust",
        "window": {"temp": (8, 20), "rh_min": 80, "wet_days": 3},
        "reason": "Prolonged leaf wetness at 8–20 °C favors Septoria lesions and rust spores.",
    },
]


def _crop_key(text: str) -> str:
    return (text or "").lower()


def assess_disease_risks(crop_name: Optional[str], env: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Evaluates rule-based crop disease watch indicators using recent weather."""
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
            "source": "Rule-based weather crop watch (NASA POWER 14d); confirm via field inspection and leaf photo.",
            "observed": {
                "mean_temperature_c": temp,
                "mean_relative_humidity_pct": rh,
                "humid_days_rh_ge_90pct": humid90,
                "period": env.get("period"),
            },
        })

    if not results:
        results.append({
            "disease": "General plant health watch: regular foliage inspection",
            "risk_level": "low",
            "confidence": 0.5,
            "reason": "No crop-specific rule matched in the local catalog; upload a leaf photo for follow-up review.",
            "source": "Fallback rule engine",
            "observed": env,
        })
    return results


# ---------------------------------------------------------------------------
# 5. Stage brief (3–38 month crops; no deterministic forecast beyond 16 days)
# ---------------------------------------------------------------------------
_STAGE_TABLE: Dict[str, List[Dict[str, Any]]] = {
    "tropical_perennial": [
        {"stage": "semis", "label": "Sowing / cuttings", "temp_window_c": (24, 32), "rain_mm_month": (80, 220),
         "focus": "Light shade, steady moisture, mulching; avoid waterlogging."},
        {"stage": "vegetative", "label": "Vegetative growth", "temp_window_c": (23, 31), "rain_mm_month": (100, 250),
         "focus": "Organic inputs, vanilla/cocoa staking, and monitoring young-leaf pests."},
        {"stage": "flowering", "label": "Flowering", "temp_window_c": (24, 30), "rain_mm_month": (90, 200),
         "focus": "Cool nights and timely hand pollination for vanilla; excess rain causes blossom drop."},
        {"stage": "production", "label": "Production / ripening", "temp_window_c": (23, 30), "rain_mm_month": (120, 260),
         "focus": "Staggered harvesting, physical protection, and monitoring for blight or anthracnose."},
        {"stage": "harvest", "label": "Harvest / post-harvest", "temp_window_c": (22, 30), "rain_mm_month": (60, 180),
         "focus": "Dry and store away from moisture; renew mulch cover."},
    ],
    "temperate_perennial": [
        {"stage": "semis", "label": "Sowing / planting", "temp_window_c": (8, 18), "rain_mm_month": (40, 90),
         "focus": "Well-drained soil, calibrated sowing depth, and protection against late frost."},
        {"stage": "vegetative", "label": "Vegetative growth", "temp_window_c": (12, 24), "rain_mm_month": (45, 100),
         "focus": "Split nitrogen applications by stage; watch for fungal pressure during mild wet spells."},
        {"stage": "flowering", "label": "Flowering / stem elongation", "temp_window_c": (14, 26), "rain_mm_month": (40, 90),
         "focus": "Lodging resistance and pollination; avoid excess nitrogen."},
        {"stage": "production", "label": "Grain filling / sizing", "temp_window_c": (16, 28), "rain_mm_month": (35, 80),
         "focus": "Steady water supply with adequate drainage; monitor rust and Septoria."},
        {"stage": "harvest", "label": "Harvest", "temp_window_c": (15, 28), "rain_mm_month": (25, 70),
         "focus": "Grain moisture below 15–20%, ventilated storage, and crop rotation planning."},
    ],
}

# Bilingual input aliases kept intentionally for stage lookup compatibility
_STAGE_ALIASES = {
    "semis": "semis", "seedling": "semis", "bouturage": "semis",
    "vegetative": "vegetative", "croissance": "vegetative", "growth": "vegetative",
    "flowering": "flowering", "floraison": "flowering", "bloom": "flowering",
    "production": "production", "maturation": "production", "fruit": "production",
    "harvest": "harvest", "récolte": "harvest", "recolte": "harvest", "harvesting": "harvest",
}


def stage_brief(country: str, crop_name: Optional[str], stage: str, reference: Dict[str, Any]) -> Dict[str, Any]:
    """Crop-stage sheet: agro-climatic window and risks; no deterministic forecast beyond 16 days."""
    stage_key = _STAGE_ALIASES.get((stage or "").lower(), stage or "vegetative")
    family = "temperate_perennial" if country == "LUX" else "tropical_perennial"
    rows = _STAGE_TABLE[family]
    row = next((r for r in rows if r["stage"] == stage_key), rows[1])

    region_risks = (
        ["Cyclones and heavy rainfall from November to April (Mozambique Channel): drainage, windbreaks, and pre-storm harvest readiness.",
         "Dry season from July to October: mulching and supplemental irrigation where available.",
         "Temperatures above 32 °C: floral stress and premature drop of young fruit."]
        if country != "LUX" else
        ["Late April and early October frosts: choose resilient varieties and protective cover.",
         "Dry summer (June–August): maintain soil cover and supplemental irrigation if needed.",
         "Wet winter excess: foliar disease pressure and compaction risk on heavy soils."]
    )

    return {
        "data_mode": reference.get("data_mode", "degraded"),
        "crop_name": crop_name or "unspecified crop",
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
            "The next 16 days use Open-Meteo forecasts; subsequent stages (up to 38 months) "
            "are planned using the climatological reference and seasonal observations, not a deterministic forecast."
        ),
    }
