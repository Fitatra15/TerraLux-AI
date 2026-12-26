"""Mission 1.4 — Market Intelligence service.

Live-quote adapter contract:
- Configured through ``MARKET_API_BASE_URL`` (+ optional ``MARKET_API_KEY``). The adapter
  normalizes a generic JSON product-price payload; a real provider can be plugged by
  extending ``_normalize_quote`` without changing endpoints.
- ``data_status=REAL`` only when the upstream answered and a numeric price was parsed,
  with acquisition timestamp and source URL.
- When no provider is configured or the request fails, the service returns
  ``UNAVAILABLE``; the internal FAO-derived band may be attached explicitly as
  ``ESTIMATED`` (``include_estimate=True``) and is never relabelled as a live quote.
- FX: live adapter (``FX_API_BASE_URL``, default open.er-api.com) with a clearly
  ESTIMATED static reference table fallback; unsupported pairs return UNAVAILABLE.
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

import requests

from app.provenance import DataStatus, build_provenance

logger = logging.getLogger("terralux.market")

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CACHE_DIR = _REPO_ROOT / "data" / "cache" / "market"

MARKET_API_BASE_URL = os.getenv("MARKET_API_BASE_URL", "").strip()
MARKET_API_KEY = os.getenv("MARKET_API_KEY", "").strip()
MARKET_API_PATH = os.getenv("MARKET_API_PATH", "/market/price").strip() or "/market/price"
MARKET_CACHE_TTL_HOURS = float(os.getenv("MARKET_CACHE_TTL_HOURS", "12"))

FX_API_BASE_URL = os.getenv("FX_API_BASE_URL", "https://open.er-api.com/v6/latest").strip()
FX_CACHE_TTL_HOURS = float(os.getenv("FX_CACHE_TTL_HOURS", "24"))

# Static indicative reference rates (ESTIMATED). Replace with a live central-bank feed
# before any financial use. Units: target currency per 1 base unit.
STATIC_FX: Dict[str, Dict[str, float]] = {
    "EUR": {"MGA": 5000.0, "USD": 1.08, "XOF": 655.96},
    "USD": {"MGA": 4600.0, "EUR": 0.93, "XOF": 607.0},
}


def _cache_path(tag: str, key: str, cache_dir: Path) -> Path:
    safe = "".join(c if c.isalnum() else "_" for c in key.lower())[:64]
    return cache_dir / f"{tag}_{safe}.json"


def _read_cache(path: Path, ttl_hours: float) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        fetched = datetime.fromisoformat(payload["fetched_at"])
        if (datetime.now(timezone.utc) - fetched).total_seconds() <= ttl_hours * 3600.0:
            return payload
    except (OSError, KeyError, ValueError, json.JSONDecodeError):
        return None
    return None


def _request_with_retry(
    url: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    getter: Optional[Callable[..., Any]] = None,
    max_retries: int = 2,
    timeout: float = 10.0,
) -> Tuple[Optional[Any], Optional[str]]:
    get = getter or requests.get
    delay = 1.0
    attempts = max(1, max_retries)
    last_error: Optional[str] = None
    for attempt in range(1, attempts + 1):
        try:
            resp = get(url, params=params, headers=headers, timeout=timeout)
            if getattr(resp, "status_code", 0) == 200:
                return resp.json(), None
            last_error = f"HTTP {getattr(resp, 'status_code', 'unknown')}"
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        if attempt < attempts:
            time.sleep(delay)
            delay *= 2.0
    return None, last_error


def _first_number(payload: Dict[str, Any], keys: Tuple[str, ...]) -> Optional[float]:
    for key in keys:
        value = payload.get(key)
        if isinstance(value, (int, float)):
            return float(value)
    return None


def _normalize_quote(raw: Dict[str, Any], product_key: str, source_url: str) -> Optional[Dict[str, Any]]:
    """Accept common generic shapes: flat object, {data: {...}}, {results: [...]}, {offers:[...]}."""
    candidates = [raw]
    if isinstance(raw.get("data"), dict):
        candidates.append(raw["data"])
    if isinstance(raw.get("results"), list) and raw["results"]:
        candidates.append(raw["results"][0])
    if isinstance(raw.get("offers"), list) and raw["offers"]:
        candidates.append(raw["offers"][0])

    for cand in candidates:
        if not isinstance(cand, dict):
            continue
        price = _first_number(cand, ("price", "price_eur_t", "last_price", "close", "value", "unit_price"))
        if price is None:
            continue
        currency = str(cand.get("currency") or cand.get("unit") or "EUR").upper()
        unit = str(cand.get("unit") or cand.get("price_unit") or "tonne")
        ts = cand.get("timestamp") or cand.get("date") or cand.get("time_last_update_utc")
        source = cand.get("source_url") or source_url
        return {
            "product_key": product_key,
            "price": round(price, 4),
            "currency": currency,
            "unit": unit,
            "acquired_at": datetime.now(timezone.utc).isoformat(),
            "quote_timestamp": str(ts) if ts else None,
            "source_url": source,
            "raw_keys": sorted(cand.keys()),
        }
    return None


def fetch_live_price(
    product_key: str,
    *,
    country: Optional[str] = None,
    cache_dir: Optional[Path] = None,
    getter: Optional[Callable[..., Any]] = None,
    force_refresh: bool = False,
) -> Dict[str, Any]:
    cache_dir = Path(cache_dir) if cache_dir else DEFAULT_CACHE_DIR
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    path = _cache_path("price", product_key, cache_dir)

    if not force_refresh:
        cached = _read_cache(path, MARKET_CACHE_TTL_HOURS)
        if cached is not None:
            cached["cache_hit"] = True
            return cached

    base = MARKET_API_BASE_URL
    payload: Dict[str, Any] = {
        "data_status": DataStatus.UNAVAILABLE.value,
        "product_key": product_key,
        "configured": bool(base),
        "quote": None,
        "error": None,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "limitations": [
            "Configure MARKET_API_BASE_URL (and MARKET_API_KEY) to enable live commodity/farm-gate quotes.",
            "No price value is synthesized when the provider is absent or fails.",
        ],
    }

    if not base:
        payload["error"] = "MARKET_API_BASE_URL not configured."
        return payload

    url = base.rstrip("/") + MARKET_API_PATH
    headers = {"Accept": "application/json"}
    if MARKET_API_KEY:
        headers["Authorization"] = f"Bearer {MARKET_API_KEY}"
    params: Dict[str, Any] = {"product": product_key, "q": product_key}
    if country:
        params["country"] = country

    raw, error = _request_with_retry(url, params=params, headers=headers, getter=getter)
    if raw is None:
        payload["error"] = error
        return payload

    quote = _normalize_quote(raw, product_key, url)
    if quote is None:
        payload["error"] = "Provider response did not contain a parseable numeric price."
        return payload

    payload.update({"data_status": DataStatus.REAL.value, "quote": quote, "error": None})
    try:
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        logger.warning("Market cache write failed: %s", exc)
    return payload


def get_crop_price_quote(
    plant,
    country: str,
    *,
    include_estimate: bool = True,
    getter: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Combine a live quote (REAL) with the optional internal reference band (ESTIMATED)."""
    from app.economics import get_crop_economic_data

    product_key = plant.name_en or plant.name_fr
    live = fetch_live_price(product_key, country=country, getter=getter)

    estimate = None
    if include_estimate:
        eco = get_crop_economic_data(plant, country)
        estimate = {
            "price_eur_t": eco["price_eur_t"],
            "price_low_eur_t": eco["price_low_eur_t"],
            "price_high_eur_t": eco["price_high_eur_t"],
            "reference_date": eco["price_reference_date"],
            "data_status": DataStatus.ESTIMATED.value,
        }

    status = DataStatus.UNAVAILABLE.value
    if live["data_status"] == DataStatus.REAL.value:
        status = DataStatus.REAL.value
    elif estimate is not None:
        status = DataStatus.ESTIMATED.value

    provenance = []
    if live["data_status"] == DataStatus.REAL.value:
        provenance.append(
            build_provenance(
                source=f"Live market provider {live['quote']['source_url']}",
                status=DataStatus.REAL,
                method="http_json_price_quote",
                uncertainty="Provider feed latency and contract grade differences; verify before trade.",
                limitations=["Quote is indicative farm-gate/spot data, not a binding offer."],
                model_or_method_version="market-adapter-v1.0",
            ).model_dump()
        )
    if estimate is not None:
        provenance.append(
            build_provenance(
                source="FAO ECOCROP internal economic reference band",
                status=DataStatus.ESTIMATED,
                method="reference_price_band",
                uncertainty="Indicative band; not a market transaction price.",
                limitations=["Requires confirmation against current local market prices."],
                model_or_method_version="market-adapter-v1.0",
            ).model_dump()
        )

    return {
        "crop_name": product_key,
        "scientific_name": plant.scientific_name,
        "country": country,
        "data_status": status,
        "live_quote": live.get("quote"),
        "estimate_band": estimate,
        "provider_configured": live["configured"],
        "error": live.get("error"),
        "provenance": provenance,
    }


def fetch_fx_rate(
    base: str,
    target: str,
    *,
    cache_dir: Optional[Path] = None,
    getter: Optional[Callable[..., Any]] = None,
    force_refresh: bool = False,
) -> Dict[str, Any]:
    base = (base or "EUR").upper()
    target = (target or "MGA").upper()
    cache_dir = Path(cache_dir) if cache_dir else DEFAULT_CACHE_DIR
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    path = _cache_path("fx", f"{base}_{target}", cache_dir)

    if not force_refresh:
        cached = _read_cache(path, FX_CACHE_TTL_HOURS)
        if cached is not None:
            cached["cache_hit"] = True
            return cached

    result: Dict[str, Any] = {
        "base": base,
        "target": target,
        "data_status": DataStatus.UNAVAILABLE.value,
        "rate": None,
        "provider": None,
        "error": None,
    }

    if FX_API_BASE_URL:
        url = f"{FX_API_BASE_URL.rstrip('/')}/{base}"
        raw, error = _request_with_retry(url, getter=getter)
        if raw is not None:
            rates = raw.get("rates", {})
            if target in rates and isinstance(rates[target], (int, float)):
                result.update(
                    {
                        "data_status": DataStatus.REAL.value,
                        "rate": float(rates[target]),
                        "provider": FX_API_BASE_URL,
                        "quote_timestamp": raw.get("time_last_update_utc"),
                    }
                )
        else:
            result["error"] = error

    if result["data_status"] != DataStatus.REAL.value:
        static = STATIC_FX.get(base, {}).get(target)
        if static is not None:
            result.update(
                {
                    "data_status": DataStatus.ESTIMATED.value,
                    "rate": static,
                    "provider": "static_internal_reference_table",
                    "error": result.get("error"),
                }
            )
        else:
            result["error"] = result.get("error") or f"No reference rate for {base}->{target}."
            return result

    result["fetched_at"] = datetime.now(timezone.utc).isoformat()
    result["provenance"] = build_provenance(
        source=result["provider"] or "FX reference",
        status=DataStatus.REAL if result["data_status"] == DataStatus.REAL.value else DataStatus.ESTIMATED,
        method="fx_spot_adapter" if result["data_status"] == DataStatus.REAL.value else "static_reference_table",
        uncertainty="Live feed lag; static table is indicative only and must not drive financial decisions.",
        limitations=["No forward rate, fees or bank margins included."],
        model_or_method_version="fx-adapter-v1.0",
    ).model_dump()
    try:
        path.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass
    return result
