"""Mission 1.3 — Climate Intelligence service.

Scientific modules (no external LLM required):
- Growing Degree Days (GDD, single-temperature-base method) from observed Tmax/Tmin.
- FAO-56 Hargreaves reference evapotranspiration (ET0) and a simple soil water-balance bucket.
- Recent-vs-climatology anomalies (z-score when a dispersion statistic exists).
- Rule alerts: frost, heat stress, agricultural drought, tropical cyclone proximity.

Honesty contract:
- ``REAL`` only when NASA POWER observed daily series (D-4 publication lag) was fetched and parsed.
- Upstream failure -> ``UNAVAILABLE`` with null aggregates and a limitations list; no synthetic climate series.
- Only observed history drives GDD/balance/alerts. Existing Open-Meteo forecast endpoints remain limited to
  16 days and are not used to build agronomic climate indices here.
- Persistent JSON cache with retry/backoff; coordinates validated server-side.
"""
from __future__ import annotations

import json
import logging
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

from app.provenance import DataStatus, build_provenance

logger = logging.getLogger("terralux.climate")

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CACHE_DIR = _REPO_ROOT / "data" / "cache" / "climate"
NASA_POWER_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
DEFAULT_CACHE_TTL_DAYS = float(__import__("os").getenv("CLIMATE_CACHE_TTL_DAYS", "1"))
MAX_HISTORY_DAYS = 366
FORECAST_HORIZON_DAYS = 16  # hard ceiling for any forecast-based display

# Crop default base temperatures (°C); replaced by plant.temp_min when a crop is selected.
DEFAULT_BASE_TEMP_C = 10.0
FIELD_CAPACITY_MM = 120.0
RAW_ROOT_ZONE_MM = 90.0


# ---------------------------------------------------------------------------
# Networking with retry, backoff and persistent cache
# ---------------------------------------------------------------------------

def _validate_lat_lon(lat: float, lon: float) -> None:
    if not (-90.0 <= float(lat) <= 90.0):
        raise ValueError("latitude out of range [-90, 90].")
    if not (-180.0 <= float(lon) <= 180.0):
        raise ValueError("longitude out of range [-180, 180].")


def _cache_file(cache_dir: Path, lat: float, lon: float, tag: str) -> Path:
    return cache_dir / f"{tag}_{lat:.3f}_{lon:.3f}.json"


def _read_cache(path: Path, ttl_days: float) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        fetched = datetime.fromisoformat(payload["fetched_at"])
        if (datetime.now(timezone.utc) - fetched).total_seconds() <= ttl_days * 86400.0:
            return payload
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as exc:
        logger.warning("Climate cache unreadable (%s): %s", path, exc)
    return None


def _get_with_retry(
    url: str,
    params: Dict[str, Any],
    *,
    getter: Optional[Callable[..., Any]] = None,
    max_retries: int = 2,
    timeout: float = 15.0,
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    get = getter or requests.get
    delay = 1.0
    attempts = max(1, max_retries)
    last_error: Optional[str] = None
    for attempt in range(1, attempts + 1):
        try:
            resp = get(url, params=params, timeout=timeout)
            if getattr(resp, "status_code", 0) == 200:
                return resp.json(), None
            last_error = f"HTTP {getattr(resp, 'status_code', 'unknown')}"
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        if attempt < attempts:
            time.sleep(delay)
            delay *= 2.0
    return None, last_error


def fetch_nasa_power_daily(
    lat: float,
    lon: float,
    *,
    days: int = 365,
    cache_dir: Optional[Path] = None,
    ttl_days: float = DEFAULT_CACHE_TTL_DAYS,
    getter: Optional[Callable[..., Any]] = None,
    force_refresh: bool = False,
    max_retries: int = 2,
) -> Dict[str, Any]:
    """Fetch observed NASA POWER daily Tmax/Tmin/rain/RH with D-4 safety lag and disk cache."""
    _validate_lat_lon(lat, lon)
    days = max(30, min(days, MAX_HISTORY_DAYS))
    if cache_dir:
        cache_dir = Path(cache_dir)
    else:
        cache_dir = DEFAULT_CACHE_DIR
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        # Read-only container image (e.g. Render build layer) must not turn a
        # missing cache into a 500; proceed memory-only with an honest status.
        logger.warning("Climate cache directory unavailable (%s); using memory-only series.", exc)
        cache_dir = None
    path = _cache_file(cache_dir, lat, lon, "power_daily") if cache_dir is not None else None

    if path is not None and not force_refresh:
        cached = _read_cache(path, ttl_days)
        if cached is not None:
            cached["cache_hit"] = True
            return cached

    end = datetime.now(timezone.utc) - timedelta(days=4)
    start = end - timedelta(days=days)
    params = {
        "parameters": "T2M_MAX,T2M_MIN,PRECTOTCORR,RH2M",
        "community": "AG",
        "latitude": round(float(lat), 4),
        "longitude": round(float(lon), 4),
        "start": start.strftime("%Y%m%d"),
        "end": end.strftime("%Y%m%d"),
        "format": "JSON",
    }
    raw, error = _get_with_retry(NASA_POWER_URL, params, getter=getter, max_retries=max_retries)

    base: Dict[str, Any] = {
        "data_status": "UNAVAILABLE",
        "source": "NASA POWER daily agroclimatology (D-4 lag)",
        "source_url": NASA_POWER_URL,
        "coordinates": {"latitude": round(float(lat), 4), "longitude": round(float(lon), 4)},
        "period": {"start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d")},
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "cache_hit": False,
        "daily": [],
        "error": error,
        "limitations": [
            "0.5° × 0.625° reanalysis grid; local microclimate (slope, shade, irrigation) may differ.",
            "Observed history only; no forecast extrapolation beyond the 16-day Open-Meteo window.",
        ],
    }
    if raw is None:
        return base

    try:
        props = raw["properties"]["parameter"]
        tmax = props.get("T2M_MAX", {})
        tmin = props.get("T2M_MIN", {})
        rain = props.get("PRECTOTCORR", {})
        rh = props.get("RH2M", {})
        series: List[Dict[str, Any]] = []
        for date_key in sorted(set(tmax) | set(tmin) | set(rain)):
            if not date_key.isdigit():
                continue
            t_x = tmax.get(date_key)
            t_n = tmin.get(date_key)
            p_r = rain.get(date_key)
            if t_x is None or t_n is None or p_r is None:
                continue
            series.append(
                {
                    "date": f"{date_key[:4]}-{date_key[4:6]}-{date_key[6:]}",
                    "tmax_c": float(t_x),
                    "tmin_c": float(t_n),
                    "rain_mm": float(p_r),
                    "rh_pct": float(rh[date_key]) if date_key in rh else None,
                }
            )
    except (KeyError, TypeError, ValueError) as exc:
        base["error"] = f"parse failure: {type(exc).__name__}"
        return base

    if not series:
        base["error"] = "No valid daily records parsed from NASA POWER response."
        return base

    base.update(
        {
            "data_status": "REAL",
            "error": None,
            "daily": series,
            "days_observed": len(series),
        }
    )
    try:
        if path is not None:
            path.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        logger.warning("Could not write climate cache: %s", exc)
    return base


# ---------------------------------------------------------------------------
# Scientific calculations
# ---------------------------------------------------------------------------

def daily_gdd(tmax: float, tmin: float, base: float, upper: Optional[float] = None) -> float:
    """Single-sine-free simple GDD: max(0, (Tmax+Tmin)/2 - base), capped at upper."""
    mean = (float(tmax) + float(tmin)) / 2.0
    gdd = max(0.0, mean - float(base))
    if upper is not None:
        gdd = min(gdd, max(0.0, float(upper) - float(base)))
    return round(gdd, 2)


def _extraterrestrial_radiation(lat_deg: float, month: int) -> float:
    """FAO-56 Ra (mm equivalent evaporation per day) by latitude and Julian day approx."""
    lat = math.radians(lat_deg)
    # Mid-month day numbers
    mid_day = [17, 46, 75, 105, 135, 162, 198, 228, 259, 289, 320, 350][month - 1]
    solar_decl = 0.409 * math.sin(2.0 * math.pi * (mid_day - 81) / 365.0)
    sunset_arg = -math.tan(lat) * math.tan(solar_decl)
    sunset_arg = max(-1.0, min(1.0, sunset_arg))
    omega_s = math.acos(sunset_arg)
    dr = 1.0 + 0.033 * math.cos(2.0 * math.pi * mid_day / 365.0)
    ra = (24.0 * 60.0 / math.pi) * 0.0820 * dr * (
        omega_s * math.sin(lat) * math.sin(solar_decl)
        + math.cos(lat) * math.cos(solar_decl) * math.sin(omega_s)
    )
    return max(0.0, ra)  # MJ/m²/day


def hargreaves_et0(tmax: float, tmin: float, lat_deg: float, month: int) -> float:
    """FAO-56 Hargreaves-Samani ET0 (mm/day)."""
    ra_mj = _extraterrestrial_radiation(lat_deg, month)
    ra_mm = ra_mj * 0.408
    if tmax <= tmin:
        return 0.0
    return round(max(0.0, 0.0023 * ra_mm * ((tmax + tmin) / 2.0 + 17.8) * math.sqrt(tmax - tmin)), 3)


def water_balance_series(
    daily: List[Dict[str, Any]],
    lat: float,
    *,
    field_capacity_mm: float = FIELD_CAPACITY_MM,
    initial_storage_mm: Optional[float] = None,
) -> Dict[str, Any]:
    """Simple two-parameter bucket: rainfall inflow, Hargreaves ET0 outflow, spill/deficit."""
    storage = field_capacity_mm * 0.6 if initial_storage_mm is None else initial_storage_mm
    rows: List[Dict[str, Any]] = []
    deficit_total = 0.0
    surplus_total = 0.0
    for day in daily:
        month = int(day["date"][5:7])
        et0 = hargreaves_et0(day["tmax_c"], day["tmin_c"], lat, month)
        rain = max(0.0, day["rain_mm"])
        storage += rain
        surplus = max(0.0, storage - field_capacity_mm)
        storage -= surplus
        et_actual = min(storage, et0)
        storage -= et_actual
        deficit = max(0.0, et0 - et_actual)
        deficit_total += deficit
        surplus_total += surplus
        rows.append(
            {
                "date": day["date"],
                "rain_mm": round(rain, 2),
                "et0_mm": et0,
                "et_actual_mm": round(et_actual, 2),
                "storage_mm": round(storage, 2),
                "deficit_mm": round(deficit, 2),
                "surplus_mm": round(surplus, 2),
            }
        )
    return {
        "field_capacity_mm": field_capacity_mm,
        "final_storage_mm": round(storage, 2),
        "cumulative_deficit_mm": round(deficit_total, 2),
        "cumulative_surplus_mm": round(surplus_total, 2),
        "days": rows,
    }


def gdd_series(daily: List[Dict[str, Any]], base: float, upper: Optional[float] = None) -> Dict[str, Any]:
    rows = []
    total = 0.0
    for day in daily:
        g = daily_gdd(day["tmax_c"], day["tmin_c"], base, upper)
        total += g
        rows.append({"date": day["date"], "tmax_c": day["tmax_c"], "tmin_c": day["tmin_c"], "gdd": g})
    return {"base_temp_c": base, "cumulative_gdd": round(total, 1), "days": rows}


def monthly_climatology(daily: List[Dict[str, Any]]) -> Dict[str, Dict[str, float]]:
    buckets: Dict[int, List[float]] = {}
    for day in daily:
        buckets.setdefault(int(day["date"][5:7]), []).append(day["tmax_c"])
    out: Dict[str, Dict[str, float]] = {}
    for month, vals in sorted(buckets.items()):
        mean = sum(vals) / len(vals)
        var = sum((v - mean) ** 2 for v in vals) / len(vals)
        out[str(month)] = {"mean_tmax_c": round(mean, 2), "std_tmax_c": round(math.sqrt(var), 2), "n": len(vals)}
    return out


def recent_anomalies(daily: List[Dict[str, Any]], recent_days: int = 30) -> Dict[str, Any]:
    """Compare the most recent N observed days against the in-record monthly climatology."""
    if len(daily) < 30:
        return {"status": DataStatus.UNAVAILABLE.value, "reason": "Insufficient observed history for anomaly statistics."}
    clima = monthly_climatology(daily)
    recent = daily[-recent_days:]
    recent_mean = sum(d["tmax_c"] for d in recent) / len(recent)
    recent_month = int(recent[-1]["date"][5:7])
    ref = clima.get(str(recent_month))
    if not ref:
        return {"status": DataStatus.UNAVAILABLE.value, "reason": "Reference monthly climatology unavailable."}
    z_score = None
    if ref["std_tmax_c"] > 0.5:
        z_score = round((recent_mean - ref["mean_tmax_c"]) / ref["std_tmax_c"], 2)
    deviation = round(recent_mean - ref["mean_tmax_c"], 2)
    label = "NORMAL"
    if z_score is not None:
        if z_score >= 1.5:
            label = "WARM_ANOMALY"
        elif z_score <= -1.5:
            label = "COLD_ANOMALY"
    return {
        "status": DataStatus.REAL.value,
        "recent_days": recent_days,
        "recent_mean_tmax_c": round(recent_mean, 2),
        "reference_mean_tmax_c": ref["mean_tmax_c"],
        "reference_std_tmax_c": ref["std_tmax_c"],
        "z_score": z_score,
        "deviation_c": deviation,
        "label": label,
    }


def climate_alerts(
    daily: List[Dict[str, Any]],
    *,
    base_temp_c: float = DEFAULT_BASE_TEMP_C,
    tropical: bool = True,
    cyclone_threats: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Rule-based observed-history alerts. Each alert carries a level and evidence."""
    alerts: List[Dict[str, Any]] = []
    if not daily:
        return {"status": DataStatus.UNAVAILABLE.value, "alerts": [], "reason": "No observed daily series available."}

    # Frost: observed night below crop base temperature (chilling event)
    frost_days = [d for d in daily if d["tmin_c"] <= base_temp_c]
    if frost_days:
        worst = min(frost_days, key=lambda d: d["tmin_c"])
        alerts.append(
            {
                "type": "frost_chill",
                "severity": "warning" if worst["tmin_c"] > 0 else "critical",
                "title": "Chilling/frost event observed",
                "evidence": f"{len(frost_days)} day(s) below {base_temp_c}°C; minimum {worst['tmin_c']:.1f}°C on {worst['date']}.",
                "status": DataStatus.REAL.value,
            }
        )

    # Heat stress: consecutive hot days
    heat_threshold = 33.0 if tropical else 30.0
    hot_streak = 0
    longest = 0
    for d in daily:
        hot_streak = hot_streak + 1 if d["tmax_c"] >= heat_threshold else 0
        longest = max(longest, hot_streak)
    if longest >= 3:
        alerts.append(
            {
                "type": "heat_stress",
                "severity": "warning",
                "title": "Heat-stress streak observed",
                "evidence": f"Longest {longest} consecutive day(s) >= {heat_threshold:.0f}°C in the observed series.",
                "status": DataStatus.REAL.value,
            }
        )

    # Agricultural drought: rolling 14-day rain below 1 mm/day average
    rolling: List[Dict[str, Any]] = []
    window = 14
    for i in range(len(daily)):
        lo = max(0, i - window + 1)
        vals = [d["rain_mm"] for d in daily[lo : i + 1]]
        avg = sum(vals) / len(vals)
        rolling.append({"date": daily[i]["date"], "avg_rain_mm": round(avg, 2)})
    dry_windows = [r for r in rolling if r["avg_rain_mm"] < 1.0]
    if len(dry_windows) >= window:
        driest = min(dry_windows, key=lambda r: r["avg_rain_mm"])
        alerts.append(
            {
                "type": "agricultural_drought",
                "severity": "critical",
                "title": "Extended rainfall deficit",
                "evidence": f"{len(dry_windows)} recent day(s) in a <1 mm/day rolling window (minimum average {driest['avg_rain_mm']:.2f} mm/day on {driest['date']}).",
                "status": DataStatus.REAL.value,
            }
        )

    for threat in cyclone_threats or []:
        alerts.append(
            {
                "type": "tropical_cyclone",
                "severity": "critical",
                "title": threat.get("name", "Tropical cyclone in region"),
                "evidence": threat.get("summary") or f"Wind speed {threat.get('wind_speed_kmh', 'n/a')} km/h; distance {threat.get('distance_km', 'n/a')} km.",
                "status": threat.get("data_status", DataStatus.UNAVAILABLE.value),
            }
        )

    return {"status": DataStatus.REAL.value, "alerts": alerts}


# ---------------------------------------------------------------------------
# Provenance helpers
# ---------------------------------------------------------------------------

def climate_provenance(status: DataStatus, method: str, uncertainty: str, limitations: List[str]) -> Dict[str, Any]:
    return build_provenance(
        source="NASA POWER daily agroclimatology (observed, D-4 lag)",
        status=status,
        method=method,
        resolution="0.5° × 0.625° daily grid",
        geographic_coverage="Parcel centroid coordinates",
        uncertainty=uncertainty,
        limitations=limitations,
        model_or_method_version="climate-service-v1.0",
    ).model_dump()
