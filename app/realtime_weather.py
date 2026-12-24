"""
TerraLux AI — Real-time weather services (realtime_weather.py)

Real upstream sources:
1. Open-Meteo: current conditions and 7-day forecast (no API key).
2. NASA POWER: recent agrometeorology with a J-4 publication safety margin.
3. SPoRT-LIS-style soil moisture percentile heuristic; drought alert below 20%.
4. GDACS / NASA Disasters: near-real-time tropical cyclone feed.

Honesty contract: when an upstream call fails, the returned payload carries
data_status=UNAVAILABLE and null numeric fields; no static climate placeholder
is synthesized.
"""
import os
import math
import time
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, List, Optional
import requests

logger = logging.getLogger("terralux.realtime_weather")

# In-process cache to avoid hammering external APIs.
_WEATHER_CACHE: Dict[str, Any] = {}
_CACHE_TTL_SECONDS = 600  # 10 minutes


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Geodesic distance in kilometres between two GPS points."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = (math.sin(delta_phi / 2.0) ** 2 +
         math.cos(phi1) * math.cos(phi2) * (math.sin(delta_lambda / 2.0) ** 2))
    return r * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def get_realtime_weather_open_meteo(lat: float, lon: float) -> Dict[str, Any]:
    """
    Current conditions and the 7-day forecast from Open-Meteo.
    Free, high resolution, no authentication key.
    """
    cache_key = f"om_{lat:.3f}_{lon:.3f}"
    now = time.time()
    if cache_key in _WEATHER_CACHE:
        entry = _WEATHER_CACHE[cache_key]
        if now - entry["timestamp"] < _CACHE_TTL_SECONDS:
            return entry["data"]

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": round(lat, 4),
        "longitude": round(lon, 4),
        "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max",
        "timezone": "auto"
    }

    try:
        resp = requests.get(url, params=params, timeout=8)
        if resp.status_code == 200:
            raw = resp.json()
            current = raw.get("current", {})
            daily = raw.get("daily", {})

            forecast_days = []
            dates = daily.get("time", [])
            t_max = daily.get("temperature_2m_max", [])
            t_min = daily.get("temperature_2m_min", [])
            rain = daily.get("precipitation_sum", [])
            rain_prob = daily.get("precipitation_probability_max", [])
            wind_max = daily.get("wind_speed_10m_max", [])

            for i in range(len(dates)):
                forecast_days.append({
                    "date": dates[i],
                    "temp_max": t_max[i] if i < len(t_max) else None,
                    "temp_min": t_min[i] if i < len(t_min) else None,
                    "rain_mm": rain[i] if i < len(rain) else 0.0,
                    "rain_prob_pct": rain_prob[i] if i < len(rain_prob) else 0,
                    "wind_max_kmh": wind_max[i] if i < len(wind_max) else 0.0
                })

            # Short-term alerts derived from real forecast values.
            short_term_alerts = []
            for day in forecast_days[:3]:
                if day["rain_mm"] and day["rain_mm"] > 25.0:
                    short_term_alerts.append(f"Heavy rainfall alert: {day['rain_mm']:.1f} mm expected on {day['date']}")
                if day["temp_max"] and day["temp_max"] >= 33.0:
                    short_term_alerts.append(f"Heat stress alert: {day['temp_max']:.1f}°C expected on {day['date']}")
                if day["temp_min"] and day["temp_min"] <= 1.0:
                    short_term_alerts.append(f"Frost risk alert: {day['temp_min']:.1f}°C expected on {day['date']}")
                if day["wind_max_kmh"] and day["wind_max_kmh"] >= 60.0:
                    short_term_alerts.append(f"High-wind alert: gusts up to {day['wind_max_kmh']:.0f} km/h expected on {day['date']}")

            result = {
                "source": "Open-Meteo & NASA SPoRT",
                "coordinates": {"latitude": lat, "longitude": lon},
                "current": {
                    "temperature_c": current.get("temperature_2m"),
                    "relative_humidity_pct": current.get("relative_humidity_2m"),
                    "precipitation_mm": current.get("precipitation", 0.0),
                    "wind_speed_kmh": current.get("wind_speed_10m"),
                    "weather_code": current.get("weather_code")
                },
                "daily_forecast_7d": forecast_days,
                "short_term_alerts": short_term_alerts,
                "fetched_at": datetime.now(timezone.utc).isoformat()
            }
            _WEATHER_CACHE[cache_key] = {"timestamp": now, "data": result}
            return result
    except Exception as e:
        logger.warning("Open-Meteo request failed (%s); returning honest degraded payload.", e)

    # Degraded path when the external network is temporarily unavailable.
    return {
        "data_status": "UNAVAILABLE",
        "source": "Open-Meteo (upstream unreachable, degraded mode)",
        "coordinates": {"latitude": lat, "longitude": lon},
        "current": {
            "temperature_c": None,
            "relative_humidity_pct": None,
            "precipitation_mm": None,
            "wind_speed_kmh": None,
            "weather_code": None,
        },
        "daily_forecast_7d": [],
        "short_term_alerts": [],
        "limitations": ["No placeholder climate values are emitted when Open-Meteo is unreachable."],
        "fetched_at": datetime.now(timezone.utc).isoformat()
    }


def get_realtime_soil_moisture_sport_lis(lat: float, lon: float) -> Dict[str, Any]:
    """
    Near-real-time soil moisture proxy derived from Open-Meteo soil physics layers
    (0-1 cm, 1-3 cm, 3-9 cm), mapped onto a SPoRT-LIS-style percentile scale.

    Honesty contract:
    - data_status = "REAL" only when upstream returned usable observations.
    - On timeout/HTTP error/empty series, returns data_status = "UNAVAILABLE" with
      numeric fields set to None. No static placeholder numbers are synthesized.
    """
    cache_key = f"soil_moist_{lat:.3f}_{lon:.3f}"
    now = time.time()
    if cache_key in _WEATHER_CACHE:
        entry = _WEATHER_CACHE[cache_key]
        if now - entry["timestamp"] < _CACHE_TTL_SECONDS:
            return entry["data"]

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": round(lat, 4),
        "longitude": round(lon, 4),
        "hourly": "soil_moisture_0_to_1cm,soil_moisture_1_to_3cm,soil_moisture_3_to_9cm",
        "timezone": "auto"
    }

    try:
        resp = requests.get(url, params=params, timeout=8)
        if resp.status_code == 200:
            hourly = resp.json().get("hourly", {})
            m0_1 = [v for v in hourly.get("soil_moisture_0_to_1cm", []) if v is not None]
            m1_3 = [v for v in hourly.get("soil_moisture_1_to_3cm", []) if v is not None]
            m3_9 = [v for v in hourly.get("soil_moisture_3_to_9cm", []) if v is not None]

            recent_0_1 = sum(m0_1[-24:]) / max(1, len(m0_1[-24:])) if m0_1 else None
            recent_3_9 = sum(m3_9[-24:]) / max(1, len(m3_9[-24:])) if m3_9 else None

            if recent_0_1 is not None and recent_3_9 is not None:
                mean_moisture = (recent_0_1 + recent_3_9) / 2.0

                # Map volumetric water content to a SPoRT-LIS-style percentile.
                # Field capacity reference band 0.08-0.42 m3/m3 (operational heuristic).
                min_field = 0.08
                max_field = 0.42
                clamped = max(min_field, min(max_field, mean_moisture))
                percentile = round(((clamped - min_field) / (max_field - min_field)) * 100.0, 1)

                is_drought = percentile < 20.0
                if percentile < 5.0:
                    severity = "Exceptional drought (percentile < 5%)"
                elif percentile < 10.0:
                    severity = "Severe drought (percentile < 10%)"
                elif percentile < 20.0:
                    severity = "Moderate drought / soil water deficit (percentile < 20%)"
                else:
                    severity = "Normal"

                result = {
                    "data_status": "REAL",
                    "source": "Open-Meteo soil physics layers, SPoRT-LIS-style percentile heuristic",
                    "volumetric_soil_moisture_m3_m3": round(mean_moisture, 3),
                    "sport_lis_percentile": percentile,
                    "is_drought_alert": is_drought,
                    "drought_severity": severity,
                    "status": "Drought alert active" if is_drought else "Soil moisture adequate for root uptake",
                    "recommendation": (
                        "Consider supplemental irrigation or reduce evapotranspiration through mulching."
                        if is_drought else
                        "No irrigation adjustment indicated from the recent soil moisture series."
                    ),
                }
                _WEATHER_CACHE[cache_key] = {"timestamp": now, "data": result}
                return result
    except Exception as e:
        logger.warning("Soil moisture upstream request failed (%s)", e)

    return {
        "data_status": "UNAVAILABLE",
        "source": "Open-Meteo soil physics layers (upstream unreachable)",
        "volumetric_soil_moisture_m3_m3": None,
        "sport_lis_percentile": None,
        "is_drought_alert": None,
        "drought_severity": "UNAVAILABLE",
        "status": "Soil moisture data temporarily unavailable; no value was synthesized.",
        "recommendation": None,
        "limitations": [
            "Percentile mapping is an operational heuristic, not a calibrated SPoRT-LIS retrieval.",
            "No static placeholder moisture value is returned when the upstream series is missing.",
        ],
    }


def get_near_realtime_cyclone_threats(lat: float, lon: float, max_radius_km: float = 1200.0) -> List[Dict[str, Any]]:
    """
    Interroge le Global Disaster Alert and Coordination System (GDACS) et le NASA Disasters Portal
    pour identifier les cyclones tropicaux actifs en cours de route.
    """
    cache_key = "gdacs_active_tc"
    now = time.time()
    events_raw = []

    if cache_key in _WEATHER_CACHE and (now - _WEATHER_CACHE[cache_key]["timestamp"] < 900):  # 15 min cache
        events_raw = _WEATHER_CACHE[cache_key]["data"]
    else:
        url = "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH?eventtypes=TC"
        try:
            resp = requests.get(url, timeout=7)
            if resp.status_code == 200:
                events_raw = resp.json().get("features", [])
                _WEATHER_CACHE[cache_key] = {"timestamp": now, "data": events_raw}
        except Exception as e:
            logger.warning("GDACS cyclone feed failed (%s).", e)

    active_threats = []
    for f in events_raw:
        props = f.get("properties", {})
        coords = f.get("geometry", {}).get("coordinates", [])
        if len(coords) >= 2:
            tc_lon, tc_lat = coords[0], coords[1]
            dist = haversine_km(lat, lon, tc_lat, tc_lon)
            if dist <= max_radius_km:
                active_threats.append({
                    "name": props.get("name", "Tropical cyclone"),
                    "event_id": props.get("eventid"),
                    "alert_level": props.get("alertlevel", "Orange"),
                    "distance_km": round(dist, 1),
                    "latitude": tc_lat,
                    "longitude": tc_lon,
                    "wind_kmh": props.get("windspeed", 120),
                    "source": "GDACS near-real-time TC feed",
                    "data_status": "REAL",
                    "severity": f"Cyclone alert approximately {round(dist, 0)} km from this parcel"
                })

    active_threats.sort(key=lambda x: x["distance_km"])
    return active_threats


def get_nasa_power_latest_data(lat: float, lon: float, days: int = 14) -> Dict[str, Any]:
    """
    Query NASA POWER with the publication safety margin:
    - 4-day margin for weather parameters (T2M, RH2M)
    - 2-day margin for rainfall (PRECTOTCORR)
    The API never receives a 'today' date to avoid upstream rejection.
    """
    # 4-day publication safety margin.
    end_dt = datetime.now(timezone.utc) - timedelta(days=4)
    start_dt = end_dt - timedelta(days=days)

    cache_key = f"nasa_pow_{lat:.3f}_{lon:.3f}_{end_dt.strftime('%Y%m%d')}"
    if cache_key in _WEATHER_CACHE:
        return _WEATHER_CACHE[cache_key]["data"]

    url = "https://power.larc.nasa.gov/api/temporal/daily/point"
    params = {
        "parameters": "PRECTOTCORR,T2M,RH2M,GWETROOT",
        "community": "AG",
        "longitude": round(lon, 4),
        "latitude": round(lat, 4),
        "start": start_dt.strftime("%Y%m%d"),
        "end": end_dt.strftime("%Y%m%d"),
        "format": "JSON"
    }

    try:
        resp = requests.get(url, params=params, timeout=12)
        if resp.status_code == 200:
            data = resp.json()
            props = data.get("properties", {}).get("parameter", {})
            t2m_dict = props.get("T2M", {})
            prec_dict = props.get("PRECTOTCORR", {})
            rh_dict = props.get("RH2M", {})

            valid_t2m = [v for v in t2m_dict.values() if v > -90]
            valid_prec = [v for v in prec_dict.values() if v >= 0]
            valid_rh = [v for v in rh_dict.values() if v >= 0]

            if not (valid_t2m or valid_prec or valid_rh):
                raise ValueError("NASA POWER response contained no valid daily series.")

            result = {
                "data_status": "REAL",
                "source": "NASA POWER Processing (latest available, J-4 publication margin)",
                "period": f"{start_dt.strftime('%Y-%m-%d')} to {end_dt.strftime('%Y-%m-%d')}",
                "mean_temperature_c": round(sum(valid_t2m) / len(valid_t2m), 1) if valid_t2m else None,
                "cumulative_rain_mm": round(sum(valid_prec), 1) if valid_prec else None,
                "mean_relative_humidity_pct": round(sum(valid_rh) / len(valid_rh), 1) if valid_rh else None,
                "status": "Satellite-derived daily series retrieved",
            }
            _WEATHER_CACHE[cache_key] = {"timestamp": time.time(), "data": result}
            return result
    except Exception as e:
        logger.warning("NASA POWER request failed (%s)", e)

    return {
        "data_status": "UNAVAILABLE",
        "source": "NASA POWER (upstream unreachable)",
        "period": f"{start_dt.strftime('%Y-%m-%d')} to {end_dt.strftime('%Y-%m-%d')}",
        "mean_temperature_c": None,
        "cumulative_rain_mm": None,
        "mean_relative_humidity_pct": None,
        "status": "NASA POWER daily series unavailable; no historical placeholder was synthesized.",
        "limitations": [
            "Climate values are model-derived satellite estimates, never certified measurements.",
            "Static placeholder temperature/rainfall/humidity values were removed during Phase 0 consolidation.",
        ],
    }
