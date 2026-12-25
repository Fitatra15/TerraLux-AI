"""Axis 3 — Resilient, cached, provider-independent JSON fetcher.

Features:
- Disk cache per source with TTL (successful responses only; failures are never cached).
- Retry with exponential backoff on timeouts / 5xx / network errors.
- Per-source minimum call interval (polite rate limiting).
- Reliability ledger updates (``app.science.health``) on every outcome.
- Injected ``httpx`` transport for deterministic tests; no network in the suite.

The caller maps outcomes to ``REAL`` (HTTP 200 parsed) or ``UNAVAILABLE`` (failure);
this layer never invents payloads.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

import httpx

logger = logging.getLogger("terralux.science.fetcher")

_REPO_ROOT = Path(__file__).resolve().parents[2]
CACHE_ROOT = _REPO_ROOT / "data" / "cache" / "science"

_LAST_CALL: Dict[str, float] = {}


class SourceUnavailableError(Exception):
    """Raised when a scientific source cannot be queried; carries a safe English reason."""

    def __init__(self, source_id: str, reason: str, *, status_code: Optional[int] = None):
        super().__init__(reason)
        self.source_id = source_id
        self.reason = reason
        self.status_code = status_code


def _cache_path(source_id: str, cache_key: str) -> Path:
    # Non-security cache filename digest; usedforsecurity=False satisfies Bandit B324.
    digest = hashlib.sha1(cache_key.encode("utf-8"), usedforsecurity=False).hexdigest()[:20]
    return CACHE_ROOT / source_id / f"{digest}.json"


def _load_cache(path: Path, ttl_hours: float) -> Optional[Any]:
    if ttl_hours <= 0 or not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        fetched_at = datetime.fromisoformat(payload["fetched_at"])
        age = datetime.now(timezone.utc) - fetched_at
        if age <= timedelta(hours=ttl_hours):
            return payload["data"]
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as exc:
        logger.warning("Science cache entry invalid (%s): %s", path, exc)
    return None


def _save_cache(path: Path, data: Any) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"fetched_at": datetime.now(timezone.utc).isoformat(), "data": data}),
            encoding="utf-8",
        )
        tmp.replace(path)
    except OSError as exc:
        logger.warning("Science cache write failed for %s: %s", path, exc)


def _polite_wait(source_id: str, per_minute: Optional[float]) -> None:
    if not per_minute or per_minute <= 0:
        return
    min_gap = 1.0 / per_minute
    now = time.monotonic()
    last = _LAST_CALL.get(source_id, 0.0)
    gap = now - last
    if gap < min_gap:
        time.sleep(min(min_gap - gap, 3.0))
    _LAST_CALL[source_id] = time.monotonic()


def fetch_json(
    source_id: str,
    url: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    method: str = "GET",
    body: Optional[Dict[str, Any]] = None,
    timeout: float = 12.0,
    retries: int = 2,
    ttl_hours: float = 24.0,
    rate_limit_per_min: Optional[float] = None,
    transport: Optional[httpx.BaseTransport] = None,
    reliability_default: float = 0.5,
) -> Tuple[Any, Dict[str, Any]]:
    """Fetch and cache JSON. Returns ``(data, meta)``.

    ``transport`` may be an ``httpx.MockTransport`` for tests. Raises
    ``SourceUnavailableError`` after retries; the reliability ledger records the outcome.
    """
    from app.science import health

    params = params or {}
    headers = headers or {}
    cache_key = f"{source_id}|{method}|{url}|{json.dumps(params, sort_keys=True)}|{json.dumps(body or {}, sort_keys=True)}"
    path = _cache_path(source_id, cache_key)

    cached = _load_cache(path, ttl_hours)
    if cached is not None:
        meta = {
            "source_id": source_id,
            "url": url,
            "cached": True,
            "status_code": 200,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "reliability": health.get_health(source_id, reliability_default).get("reliability"),
        }
        return cached, meta

    _polite_wait(source_id, rate_limit_per_min)

    last_exc: Optional[Exception] = None
    last_status: Optional[int] = None
    for attempt in range(retries + 1):
        try:
            client_kwargs: Dict[str, Any] = {"timeout": timeout}
            if transport is not None:
                client_kwargs["transport"] = transport
            with httpx.Client(**client_kwargs) as client:
                response = client.request(
                    method, url, params=params, headers=headers, json=body if method != "GET" else None
                )
            last_status = response.status_code
            if response.status_code == 200:
                data = response.json()
                _save_cache(path, data)
                health.record_call(source_id, status="REAL", default_reliability=reliability_default)
                meta = {
                    "source_id": source_id,
                    "url": url,
                    "cached": False,
                    "status_code": 200,
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "reliability": health.get_health(source_id, reliability_default).get("reliability"),
                }
                return data, meta
            if response.status_code in {401, 403}:
                reason = f"Access denied (HTTP {response.status_code}); credential/scope not configured."
                health.record_call(source_id, status="FAIL", reason=reason,
                                   default_reliability=reliability_default)
                raise SourceUnavailableError(source_id, reason, status_code=response.status_code)
            if response.status_code == 404:
                reason = f"Endpoint not found (HTTP 404): {url}"
                health.record_call(source_id, status="FAIL", reason=reason,
                                   default_reliability=reliability_default)
                raise SourceUnavailableError(source_id, reason, status_code=404)
            # Retry server errors and transient 429.
            if response.status_code not in {429, 500, 502, 503, 504} or attempt == retries:
                reason = f"Upstream returned HTTP {response.status_code}."
                health.record_call(source_id, status="FAIL", reason=reason,
                                   default_reliability=reliability_default)
                raise SourceUnavailableError(source_id, reason, status_code=response.status_code)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            if attempt == retries:
                break
            time.sleep(0.6 * (2 ** attempt))

    reason = f"Network/timeout failure after {retries + 1} attempts: {type(last_exc).__name__ if last_exc else 'upstream error'}."
    health.record_call(source_id, status="TIMEOUT", reason=reason,
                       default_reliability=reliability_default)
    raise SourceUnavailableError(source_id, reason, status_code=last_status)
