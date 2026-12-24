"""Axis 3 — Source reliability & health ledger (JSON file, no secret material).

Per-source counters drive a 0–1 reliability score used in retrieval ranking and
status dashboards. The file lives under ``data/cache/science`` and is safe to
delete; scores reset to ``reliability_default`` afterwards.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger("terralux.science.health")

_REPO_ROOT = Path(__file__).resolve().parents[2]
HEALTH_PATH = _REPO_ROOT / "data" / "cache" / "science" / "source_health.json"
_LOCK = threading.Lock()

_DEFAULTS: Dict[str, Any] = {
    "success": 0,
    "failure": 0,
    "timeout": 0,
    "last_status": "UNKNOWN",
    "last_reason": None,
    "last_checked_at": None,
    "reliability": 0.5,
}


def _load() -> Dict[str, Dict[str, Any]]:
    if not HEALTH_PATH.exists():
        return {}
    try:
        return json.loads(HEALTH_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Science health ledger unreadable, resetting: %s", exc)
        return {}


def _persist(payload: Dict[str, Dict[str, Any]]) -> None:
    HEALTH_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = HEALTH_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(HEALTH_PATH)


def record_call(source_id: str, *, status: str, reason: Optional[str] = None,
                default_reliability: float = 0.5) -> Dict[str, Any]:
    """status: REAL | OK | FAIL | TIMEOUT | CONFIGURED | UNAVAILABLE."""
    with _LOCK:
        payload = _load()
        entry = dict(_DEFAULTS)
        entry.update(payload.get(source_id, {}))
        now = datetime.now(timezone.utc).isoformat()
        if status in {"REAL", "OK", "CONFIGURED"}:
            entry["success"] += 1
        elif status == "TIMEOUT":
            entry["timeout"] += 1
        else:
            entry["failure"] += 1
        entry["last_status"] = status
        entry["last_reason"] = reason
        entry["last_checked_at"] = now
        total = entry["success"] + entry["failure"] + entry["timeout"]
        if total:
            # Recent-success weighted score; timeouts and failures erode reliability.
            score = (entry["success"] - 0.5 * entry["timeout"] - 0.8 * entry["failure"]) / total
            entry["reliability"] = round(max(0.0, min(1.0, 0.5 * default_reliability + 0.5 * score)), 3)
        else:
            entry["reliability"] = default_reliability
        payload[source_id] = entry
        _persist(payload)
        return dict(entry)


def get_health(source_id: str, default_reliability: float = 0.5) -> Dict[str, Any]:
    payload = _load()
    entry = dict(_DEFAULTS)
    entry.update(payload.get(source_id, {}))
    entry.setdefault("reliability", default_reliability)
    return entry


def all_health() -> Dict[str, Dict[str, Any]]:
    return _load()
