"""Mission 1.9 — R&D registry, dataset hashing/PII gate, rules-v3 backtest and model card tests."""
from __future__ import annotations

import re
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
REPO_ROOT = Path(__file__).resolve().parents[1]


def _register():
    email = f"rd_{uuid.uuid4().hex[:8]}@example.com"
    pw = "StrongPassword123!"
    r = client.post("/api/auth/register", json={"email": email, "password": pw})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_registry_roundtrip_with_metrics_and_confusion(tmp_path):
    from app.rd.registry import register_experiment, get_experiment, list_experiments

    path = tmp_path / "experiments.json"
    record = register_experiment({
        "name": "Template ablation",
        "family": "ablation",
        "status": "PLANNED",
        "metrics": {"accuracy": None},
        "confusion_matrix": {},
        "dataset_refs": [],
        "external_resources": ["GPU"],
    }, path=path)
    assert re.fullmatch(r"exp_[0-9a-f]{10}", record["experiment_id"])
    assert get_experiment(record["experiment_id"], path=path)["name"] == "Template ablation"
    assert len(list_experiments(path=path)) == 1


def test_registry_dedupe_stable_name_family(tmp_path):
    from app.rd.registry import register_experiment, list_experiments

    path = tmp_path / "experiments.json"
    payload = {
        "name": "Rules-v3 recommendation backtest",
        "family": "recommendation-rules-v3",
        "status": "COMPLETED",
        "metrics": {},
    }
    first = register_experiment(payload, path=path)
    second = register_experiment(dict(payload, status="COMPLETED"), path=path)
    entries = [e for e in list_experiments(path=path) if e["name"] == payload["name"]]
    assert len(entries) == 1
    assert entries[0]["experiment_id"] == second["experiment_id"]
    assert first["experiment_id"] != second["experiment_id"]


def test_dataset_manifest_hashes_files_and_screens_pii():
    from app.rd.datasets import build_dataset_manifest, scan_text_pii

    manifest = build_dataset_manifest(REPO_ROOT)
    rag = next(d for d in manifest["datasets"] if d["key"] == "rag_grounding_eval")
    assert rag["available"] is True
    assert len(rag["sha256"]) == 64
    assert rag["records"] > 0
    assert rag["pii_scan"]["redaction_required"] is False
    hit = scan_text_pii("Farmer contact: farmer@example.com phone +261 34 12 345 67")
    assert hit["redaction_required"] is True
    assert hit["hits"]["emails"]


def test_rules_v3_backtest_endpoint_reports_honest_metrics():
    headers = _register()
    r = client.post("/api/rd/experiments/rules-v3-backtest", headers=headers)
    assert r.status_code == 200, r.text
    payload = r.json()
    backtest = payload["backtest"]
    assert backtest["engine_version"].startswith("rules-v3")
    if backtest["status"] == "REAL":
        m = backtest["metrics"]
        assert {"coverage_count", "top1_pct", "top3_pct", "mrr"} <= set(m)
        assert isinstance(backtest["confusion_matrix"], dict)
        assert payload["experiment"]["status"] == "COMPLETED"
    else:
        assert backtest["metrics"] is None


def test_model_card_exists_with_required_sections_and_unavailable_status():
    headers = _register()
    r = client.get("/api/rd/model-card/leaf-vision", headers=headers)
    assert r.status_code == 200
    card = r.json()
    assert card["valid"] is True
    assert card["missing_sections"] == []
    assert card["status"] == "UNAVAILABLE"
    text = (REPO_ROOT / "docs/model_cards/leaf_vision_model_card.md").read_text(encoding="utf-8")
    for section in ("Intended Use", "Metrics", "Confusion Matrix", "Limitations", "Reproducibility"):
        assert f"## {section}" in text


def test_unauthenticated_rd_access_rejected():
    assert client.get("/api/rd/experiments").status_code == 401
    assert client.get("/api/rd/datasets/manifest").status_code == 401
