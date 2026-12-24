"""Axis 3 connector registry and factory."""
from __future__ import annotations

from typing import Any, Dict, Optional

from app.science.connectors.base import BaseSourceConnector
from app.science.connectors.literature import LITERATURE_CONNECTORS, get_literature_connector
from app.science.connectors.datasets import DATASET_CONNECTORS


def get_connector(source_id: str, *, transport: Optional[Any] = None) -> BaseSourceConnector:
    if source_id in LITERATURE_CONNECTORS:
        return get_literature_connector(source_id, transport=transport)
    if source_id in DATASET_CONNECTORS:
        return DATASET_CONNECTORS[source_id](transport=transport)
    raise KeyError(f"Unknown science connector '{source_id}'.")


def all_connector_health(transport: Optional[Any] = None) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for source_id in list(LITERATURE_CONNECTORS) + list(DATASET_CONNECTORS):
        try:
            out[source_id] = get_connector(source_id, transport=transport).health()
        except Exception as exc:  # pragma: no cover - defensive status endpoint
            out[source_id] = {"source_id": source_id, "configured": False,
                              "operational_status": "UNAVAILABLE", "reason": str(exc)}
    return out
