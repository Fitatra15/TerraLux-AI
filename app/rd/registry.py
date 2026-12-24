"""Persistent JSON experiment registry for Mission 1.9.

Each record captures reproducibility metadata: purpose, code version, dataset manifest
references with hashes, held-out-style metrics, confusion matrix, status and external
resources required before promotion. No training result is marked REAL without its metrics.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

REGISTRY_FILENAME = "experiments.json"
DEFAULT_REGISTRY_PATH = Path("data/rd") / REGISTRY_FILENAME

REQUIRED_FIELDS = {"name", "family", "status", "metrics"}
ALLOWED_STATUSES = {"PLANNED", "RUNNING", "COMPLETED", "FAILED", "BLOCKED_EXTERNAL"}


def _load(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"experiments": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"experiments": []}
    if not isinstance(data.get("experiments"), list):
        data["experiments"] = []
    return data


def _save(data: Dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def register_experiment(record: Dict[str, Any], path: Optional[Path] = None) -> Dict[str, Any]:
    path = path or DEFAULT_REGISTRY_PATH
    missing = REQUIRED_FIELDS - set(record.keys())
    if missing:
        raise ValueError(f"Experiment record missing required fields: {sorted(missing)}")
    status = record.get("status")
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"status must be one of {sorted(ALLOWED_STATUSES)}")

    experiment_id = record.get("experiment_id") or f"exp_{uuid.uuid4().hex[:10]}"
    enriched = dict(record)
    enriched.update({
        "experiment_id": experiment_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "code_version": record.get("code_version", "main"),
        "reproducible_script": record.get("reproducible_script"),
        "model_card": record.get("model_card"),
        "external_resources": record.get("external_resources", []),
        "dataset_refs": record.get("dataset_refs", []),
    })
    data = _load(path)
    stable_key = (record.get("name"), record.get("family"))
    data["experiments"] = [
        e for e in data["experiments"]
        if e.get("experiment_id") != experiment_id
        and (e.get("name"), e.get("family")) != stable_key
    ]
    data["experiments"].append(enriched)
    _save(data, path)
    return enriched


def list_experiments(path: Optional[Path] = None) -> List[Dict[str, Any]]:
    path = path or DEFAULT_REGISTRY_PATH
    return sorted(_load(path)["experiments"], key=lambda e: e.get("created_at", ""), reverse=True)


def get_experiment(experiment_id: str, path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    path = path or DEFAULT_REGISTRY_PATH
    for entry in _load(path)["experiments"]:
        if entry.get("experiment_id") == experiment_id:
            return entry
    return None
