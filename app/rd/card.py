"""Mission 1.9 — Leaf-vision model card governance.

The card exists now as a reproducible release template. Because no validated ONNX weights
are deployed, every quantitative field honestly reports UNAVAILABLE rather than placeholder
benchmark numbers.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

MODEL_CARD_PATH = Path("docs/model_cards/leaf_vision_model_card.md")

REQUIRED_SECTIONS = [
    "Intended Use", "Training Data", "Metrics", "Confusion Matrix",
    "Limitations", "Reproducibility", "External Resources",
]

CARD_TEMPLATE = """# Model Card — Leaf Disease Vision (Mission 0.5)

**Model status:** `UNAVAILABLE` — no validated ONNX weights or manifest are deployed.
**Backend:** ONNX Runtime pipeline placeholder (`app/leaf_diagnosis.py`).
**Last reviewed:** generated under Mission 1.9 R&D governance.

## Intended Use
- Assist agronomists with leaf photographs uploaded by authenticated parcel owners.
- Production use requires a validated class list, held-out metrics, and ONNX artifacts.
- Not intended for autonomous pesticide prescriptions or phytosanitary certification.

## Training Data
- Status: `UNAVAILABLE` — no labelled training set registered yet.
- Required: anonymised field images with consent, train/validation/test separation, and
  dataset manifest with SHA-256 hashes (see `GET /api/rd/datasets/manifest`).
- Zero raw PII (farmer identity, GPS device identifiers, filename metadata) in exported sets.

## Metrics
- Overall accuracy: `UNAVAILABLE`
- Per-class precision / recall / F1: `UNAVAILABLE`
- Calibration (ECE / Brier): `UNAVAILABLE`
- Threshold decision rule: `UNAVAILABLE`

## Confusion Matrix
- Held-out confusion matrix: `UNAVAILABLE` (populated only after a labelled test split).

## Limitations
- Class imbalance, background soil/lighting artefacts and unseen cultivars are not assessed.
- Predictions must remain advisory; low-confidence outputs fall back to `UNAVAILABLE`.
- No claim replaces official plant-health diagnosis by qualified authorities.

## Reproducibility
- Training template: `experiments/templates/leaf_vision_training_template.py`
- Data split: deterministic seed, no leakage between fields and seasons.
- Release gates: dataset hash, held-out metrics, confusion matrix, this model card.

## External Resources
- GPU training environment: `UNAVAILABLE` (Colab/workstation/EU cloud required).
- Validated ONNX model path: configure `LEAF_MODEL_PATH` and `LEAF_MODEL_MANIFEST_PATH`.
- Until artifacts exist, the vision agent refuses predictions and reports `UNAVAILABLE`.
"""


def ensure_leaf_model_card() -> Path:
    MODEL_CARD_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not MODEL_CARD_PATH.exists():
        MODEL_CARD_PATH.write_text(CARD_TEMPLATE, encoding="utf-8")
    return MODEL_CARD_PATH


def validate_model_card() -> Dict[str, Any]:
    path = ensure_leaf_model_card()
    text = path.read_text(encoding="utf-8")
    missing = [s for s in REQUIRED_SECTIONS if f"## {s}" not in text]
    return {
        "path": str(path),
        "available": True,
        "missing_sections": missing,
        "status": "UNAVAILABLE",
        "valid": not missing,
    }
