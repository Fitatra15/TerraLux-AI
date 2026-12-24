"""Axis 3 — Connector shared primitives (provider-independent)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx

from app.science.catalog import SourceDescriptor, get_source
from app.science import health as health_mod
from app.science.fetcher import SourceUnavailableError, fetch_json


@dataclass
class ConnectorHealth:
    source_id: str
    configured: bool
    operational: str  # REAL | CONFIGURED | UNAVAILABLE
    reliability: float
    reason: Optional[str] = None
    last_checked_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_id": self.source_id,
            "configured": self.configured,
            "operational_status": self.operational,
            "reliability": self.reliability,
            "reason": self.reason,
            "last_checked_at": self.last_checked_at,
        }


class BaseSourceConnector:
    """Base class with descriptor access, health evaluation and cached fetch."""

    source_id: str = "base"

    def __init__(self, transport: Optional[httpx.BaseTransport] = None):
        self.transport = transport
        self.descriptor: SourceDescriptor = get_source(self.source_id)  # type: ignore[assignment]

    # -- health ----------------------------------------------------------
    def evaluate_configuration(self) -> tuple[bool, Optional[str]]:
        if not self.descriptor.auth_env_var:
            return True, None
        configured = bool(os.getenv(self.descriptor.auth_env_var))
        return configured, (
            f"{self.descriptor.auth_env_var} is not configured." if not configured else None
        )

    def health(self) -> Dict[str, Any]:
        configured, reason = self.evaluate_configuration()
        ledger = health_mod.get_health(self.source_id, self.descriptor.reliability_default)
        if self.descriptor.access == "local":
            operational = "ESTIMATED"
        elif configured:
            operational = "CONFIGURED" if ledger["last_status"] in {"UNKNOWN"} else ledger["last_status"]
        else:
            operational = "UNAVAILABLE"
        return ConnectorHealth(
            source_id=self.source_id,
            configured=configured,
            operational=operational,
            reliability=float(ledger.get("reliability", self.descriptor.reliability_default)),
            reason=reason or ledger.get("last_reason"),
            last_checked_at=ledger.get("last_checked_at"),
        ).to_dict()

    # -- fetch helper ----------------------------------------------------
    def _get(self, url: str, *, params: Optional[Dict[str, Any]] = None,
             headers: Optional[Dict[str, str]] = None, method: str = "GET",
             body: Optional[Dict[str, Any]] = None) -> tuple[Any, Dict[str, Any]]:
        return fetch_json(
            self.source_id,
            url,
            params=params,
            headers=headers,
            method=method,
            body=body,
            timeout=12.0,
            retries=2,
            ttl_hours=self.descriptor.cache_ttl_hours,
            rate_limit_per_min=self.descriptor.rate_limit_per_min,
            transport=self.transport,
            reliability_default=self.descriptor.reliability_default,
        )

    # -- interface -------------------------------------------------------
    def search(self, query: str, *, limit: int = 10, **kwargs) -> List[Dict[str, Any]]:
        raise NotImplementedError
