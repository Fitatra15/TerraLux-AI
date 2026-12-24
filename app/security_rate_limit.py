"""Lightweight in-memory login throttling (Mission 0.2 hardening).

Scope:
- Sliding-window failure counter for POST /auth/login keyed by email + client host.
- Single-process protection against obvious password spraying. It is NOT a
  distributed rate limiter: behind multiple workers/ replicas, each process keeps
  its own counters. Production deployments should place a shared limiter (e.g.
  Redis-backed or the hosting provider's WAF) in front; this module keeps the
  application safe out of the box without extra dependencies.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict
from typing import Dict, List, Tuple

MAX_FAILURES_PER_WINDOW = 10
WINDOW_SECONDS = 300.0
_LOCK = threading.Lock()
_FAILURES: Dict[str, List[float]] = defaultdict(list)


def _prune(events: List[float], now: float) -> List[float]:
    return [ts for ts in events if now - ts < WINDOW_SECONDS]


def rejection_info(key: str) -> Tuple[bool, int]:
    """Return (locked_out, retry_after_seconds) without mutating state."""
    now = time.time()
    with _LOCK:
        events = _prune(_FAILURES.get(key, []), now)
        if len(events) >= MAX_FAILURES_PER_WINDOW:
            retry_after = int(WINDOW_SECONDS - (now - events[0])) + 1
            return True, max(retry_after, 1)
    return False, 0


def record_failure(key: str) -> Tuple[bool, int]:
    """Record a failed login; return (now_locked, retry_after_seconds)."""
    now = time.time()
    with _LOCK:
        events = _prune(_FAILURES.get(key, []), now)
        events.append(now)
        _FAILURES[key] = events
        if len(events) >= MAX_FAILURES_PER_WINDOW:
            retry_after = int(WINDOW_SECONDS - (now - events[0])) + 1
            return True, max(retry_after, 1)
    return False, 0


def record_success(key: str) -> None:
    with _LOCK:
        _FAILURES.pop(key, None)
