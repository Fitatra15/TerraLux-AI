"""Reproducible training template for the leaf-vision model (Mission 1.9 R&D).

This file is a guarded pipeline template, not a trained artifact. It documents the required
train/validation/test separation, dataset hashing, metric reporting and ONNX export gate.
Execute only after a labelled, consented and anonymised dataset manifest is available.

Usage (when data exists):
    python experiments/templates/leaf_vision_training_template.py \
        --manifest data/rd/leaf_dataset_manifest.json --seed 42 --out artifacts/leaf.onnx
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List

REQUIRED_METRICS = ["accuracy", "precision_macro", "recall_macro", "f1_macro"]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest(manifest_path: Path) -> Dict[str, Any]:
    if not manifest_path.exists():
        raise SystemExit(
            "Dataset manifest unavailable; refusing to train without held-out metadata. "
            "Status: UNAVAILABLE external labelled dataset."
        )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for split in ("train", "val", "test"):
        if not manifest.get(split):
            raise SystemExit(f"Missing '{split}' split in manifest; anti-leakage gate failed.")
    return manifest


def audit_hashes(manifest: Dict[str, Any]) -> List[Dict[str, Any]]:
    audit: List[Dict[str, Any]] = []
    for split, records in manifest.items():
        if split not in ("train", "val", "test"):
            continue
        for item in records:
            path = Path(item["path"])
            expected = item.get("sha256")
            actual = sha256_file(path) if path.exists() else None
            audit.append({
                "split": split,
                "path": str(path),
                "hash_ok": expected == actual,
                "pii_redacted": bool(item.get("pii_redacted", False)),
            })
    bad = [a for a in audit if not a["hash_ok"] or not a["pii_redacted"]]
    if bad:
        raise SystemExit(f"Dataset audit failed on {len(bad)} record(s); training blocked.")
    return audit


def train_model(manifest: Dict[str, Any], seed: int) -> Dict[str, Any]:
    """Return held-out metrics once a real backend (PyTorch/ONNX) is wired in.

    The deployment has no GPU and no labelled corpus, so this function never invents
    metrics; it returns an UNAVAILABLE result for the experiment registry.
    """
    del manifest, seed
    return {
        "status": "UNAVAILABLE",
        "metrics": {k: None for k in REQUIRED_METRICS},
        "confusion_matrix": {},
        "onnx_exported": False,
        "note": "No training run performed: labelled dataset and GPU backend absent.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Guarded leaf-vision training template")
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path("artifacts/leaf.onnx"))
    args = parser.parse_args()

    manifest = load_manifest(args.manifest)
    audit = audit_hashes(manifest)
    result = train_model(manifest, args.seed)
    report = {
        "seed": args.seed,
        "dataset_audit": audit,
        "result": result,
        "onnx_path": str(args.out),
    }
    os.makedirs("data/rd", exist_ok=True)
    Path("data/rd/last_training_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
