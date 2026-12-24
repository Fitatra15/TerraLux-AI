"""Mission 1.2 — ISRIC SoilGrids v2.0 live client with persistent disk cache.

Honesty contract:
- ``data_status=REAL`` only when the ISRIC REST API answered HTTP 200 and at least
  one property layer was parsed.
- Any network/HTTP/parse failure returns ``data_status=UNAVAILABLE`` with null numeric
  fields and the upstream error class; no reference value is silently passed off as live.
- Raw API responses are cached on disk (TTL configurable) with coordinates rounded to
  3 decimals, so repeated parcel evaluations do not hammer the public service.
- Reference calibration values (used by the legacy ingestion script) remain available
  separately and are always labelled ESTIMATED by the caller, never by this client.

API reference: https://rest.isric.org/soilgrids/v2.0/docs (CC BY 4.0 ISRIC)
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

logger = logging.getLogger("terralux.soilgrids")

SOILGRIDS_BASE_URL = "https://rest.isric.org/soilgrids/v2.0/properties/query"
DEFAULT_PROPERTIES: Tuple[str, ...] = ("soc", "nitrogen", "cec", "phh2o", "clay", "sand", "silt")
DEFAULT_DEPTHS: Tuple[str, ...] = ("0-5cm", "5-15cm", "15-30cm")

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CACHE_DIR = _REPO_ROOT / "data" / "cache" / "soilgrids"
DEFAULT_TTL_DAYS = float(os.getenv("SOILGRIDS_CACHE_TTL_DAYS", "90"))

# SoilGrids property -> canonical SoilProfile field + unit (as documented by ISRIC).
_PROPERTY_MAP: Dict[str, Dict[str, str]] = {
    "soc": {"field": "soc", "unit": "g/kg"},
    "nitrogen": {"field": "nitrogen", "unit": "g/kg"},
    "cec": {"field": "cec", "unit": "cmol(c)/kg"},
    "phh2o": {"field": "ph", "unit": "pH H2O"},
    "clay": {"field": "clay", "unit": "weight %"},
    "sand": {"field": "sand", "unit": "weight %"},
    "silt": {"field": "silt", "unit": "weight %"},
}


def _validate_coordinates(lat: float, lon: float) -> None:
    if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
        raise ValueError("latitude and longitude must be numeric.")
    if not (-90.0 <= float(lat) <= 90.0):
        raise ValueError("latitude must be between -90 and 90 degrees.")
    if not (-180.0 <= float(lon) <= 180.0):
        raise ValueError("longitude must be between -180 and 180 degrees.")


def _cache_path(lat: float, lon: float, cache_dir: Path) -> Path:
    return cache_dir / f"soilgrids_{lat:.3f}_{lon:.3f}.json"


def _load_cache(path: Path, ttl_days: float) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        fetched_at = datetime.fromisoformat(payload["fetched_at"])
        age_days = (datetime.now(timezone.utc) - fetched_at).total_seconds() / 86400.0
        if age_days <= ttl_days and payload.get("data_status") == "REAL":
            return payload
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as exc:
        logger.warning("SoilGrids cache entry unreadable (%s): %s", path, exc)
    return None


def _parse_layers(raw: Dict[str, Any]) -> Dict[str, Dict[str, Dict[str, float]]]:
    """Normalize SoilGrids v2 payload to {depth: {property_field: mean}}."""
    layers = raw.get("properties", {}).get("layers", [])
    parsed: Dict[str, Dict[str, Dict[str, float]]] = {depth: {} for depth in DEFAULT_DEPTHS}
    for layer in layers:
        prop_name = str(layer.get("name", "")).lower()
        mapping = _PROPERTY_MAP.get(prop_name)
        if not mapping:
            continue
        for depth_block in layer.get("depths", []):
            depth_label = depth_block.get("range", {}).get("label") or depth_block.get("label")
            mean = depth_block.get("mean")
            if depth_label in parsed and isinstance(mean, (int, float)):
                parsed[depth_label][mapping["field"]] = float(mean)
                parsed[depth_label].setdefault("_units", {})[mapping["field"]] = mapping["unit"]
    return parsed


def fetch_soilgrids_point(
    lat: float,
    lon: float,
    *,
    properties: Tuple[str, ...] = DEFAULT_PROPERTIES,
    depths: Tuple[str, ...] = DEFAULT_DEPTHS,
    cache_dir: Optional[Path] = None,
    ttl_days: float = DEFAULT_TTL_DAYS,
    http_get: Optional[Callable[..., requests.Response]] = None,
    max_retries: int = 2,
    timeout: float = 12.0,
    force_refresh: bool = False,
) -> Dict[str, Any]:
    """Fetch ISRIC SoilGrids v2.0 point properties with retry/backoff and disk cache.

    Returns a normalized dictionary with ``data_status`` REAL or UNAVAILABLE.
    ``http_get`` may be injected for deterministic tests.
    """
    _validate_coordinates(lat, lon)
    cache_dir = Path(cache_dir) if cache_dir else DEFAULT_CACHE_DIR
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = _cache_path(float(lat), float(lon), cache_dir)

    if not force_refresh:
        cached = _load_cache(path, ttl_days)
        if cached is not None:
            cached["cache_hit"] = True
            return cached

    getter = http_get or requests.get
    params: Dict[str, Any] = {
        "lon": round(float(lon), 4),
        "lat": round(float(lat), 4),
        "property": list(properties),
        "depth": list(depths),
    }

    last_error: Optional[str] = None
    raw: Optional[Dict[str, Any]] = None
    delay = 1.0
    # Always perform at least one attempt; max_retries controls extra retries on failure.
    attempts = max(1, max_retries)
    for attempt in range(1, attempts + 1):
        try:
            resp = getter(SOILGRIDS_BASE_URL, params=params, timeout=timeout)
            if getattr(resp, "status_code", 0) == 200:
                raw = resp.json()
                break
            last_error = f"HTTP {getattr(resp, 'status_code', 'unknown')}"
        except Exception as exc:  # network, timeout, JSON decode
            last_error = f"{type(exc).__name__}: {exc}"
        if attempt < attempts:
            time.sleep(delay)
            delay *= 2.0

    fetched_at = datetime.now(timezone.utc).isoformat()
    base: Dict[str, Any] = {
        "data_status": "UNAVAILABLE",
        "source": "ISRIC SoilGrids v2.0 (CC BY 4.0)",
        "source_url": SOILGRIDS_BASE_URL,
        "coordinates": {"latitude": round(float(lat), 4), "longitude": round(float(lon), 4)},
        "fetched_at": fetched_at,
        "cache_hit": False,
        "depths": {},
        "available_properties": [],
        "error": last_error,
        "limitations": [
            "SoilGrids are digital soil-mapping estimates (250 m grid), not laboratory measurements of this parcel.",
            "Validate pH, SOC and nitrogen with soil samples before large fertilizer or amendment decisions.",
        ],
    }

    if raw is None:
        return base

    parsed = _parse_layers(raw)
    available = sorted({f for d in parsed.values() for f in d if not f.startswith("_")})
    non_empty = {d: vals for d, vals in parsed.items() if vals}
    if not available:
        base["error"] = "SoilGrids response contained no parseable property layers."
        return base

    base.update(
        {
            "data_status": "REAL",
            "error": None,
            "depths": non_empty,
            "available_properties": available,
            "layer_metadata": {
                prop: _PROPERTY_MAP[prop] for prop in available if prop in _PROPERTY_MAP
            },
        }
    )
    try:
        path.write_text(json.dumps(base, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as exc:
        logger.warning("Could not write SoilGrids cache (%s)", exc)
    return base


def topsoil_summary(soilgrids_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Extract the 0-5 cm topsoil layer into a flat SoilProfile-ready dict."""
    top = (soilgrids_payload.get("depths") or {}).get("0-5cm", {})
    units = top.get("_units", {})
    values = {k: v for k, v in top.items() if k != "_units"}
    return {
        "values": values,
        "units": units,
        "data_status": soilgrids_payload.get("data_status", "UNAVAILABLE"),
    }
