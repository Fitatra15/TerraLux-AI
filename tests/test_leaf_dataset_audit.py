"""
Tests for Mission 0.5 dataset auditing, leakage-free splitting,
pure-NumPy evaluation metrics, and ONNX manifest compatibility.
"""
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

from app.leaf_diagnosis import OnnxLeafModelBackend
from scripts.audit_leaf_dataset import (
    audit_dataset,
    compute_ahash,
    split_dataset_records,
    verify_no_split_leakage,
)
from scripts.train_leaf_model import build_manifest, compute_classification_metrics


def _save_textured_leaf(path: Path, shift: int = 0, size: int = 192) -> None:
    y, x = np.mgrid[0:size, 0:size]
    veins = ((np.sin((x + shift) * 0.25) > 0.6) | (np.sin((y + shift) * 0.25) > 0.6)).astype(np.float32)
    checker = ((((x + shift) // 4) + ((y + shift) // 4)) % 2).astype(np.float32)
    arr = np.zeros((size, size, 3), dtype=np.float32)
    arr[:, :, 0] = 35 + 25 * checker + 20 * veins
    arr[:, :, 1] = 120 + 50 * checker + 30 * veins
    arr[:, :, 2] = 30 + 20 * checker + 10 * veins
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).save(path, format="JPEG", quality=92)


def _save_blurry_image(path: Path, size: int = 192) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.full((size, size, 3), (40, 140, 40), dtype=np.uint8)
    Image.fromarray(arr).save(path, format="JPEG", quality=92)


def test_audit_detects_exact_duplicates_cross_class_conflicts_and_blur(tmp_path: Path):
    ds = tmp_path / "dataset"
    _save_textured_leaf(ds / "class_a" / "a1.jpg", shift=0)
    _save_textured_leaf(ds / "class_a" / "a2.jpg", shift=3)
    _save_textured_leaf(ds / "class_a" / "a3.jpg", shift=9)
    # Exact duplicate inside another class -> label conflict
    dup_bytes = (ds / "class_a" / "a1.jpg").read_bytes()
    (ds / "class_b").mkdir(parents=True, exist_ok=True)
    (ds / "class_b" / "dup_a1.jpg").write_bytes(dup_bytes)
    _save_textured_leaf(ds / "class_b" / "b1.jpg", shift=15)
    _save_blurry_image(ds / "class_b" / "blurry.jpg")

    report = audit_dataset(ds)
    assert report["status"] == "NEEDS_CLEANING"
    assert report["total_images"] == 6
    assert report["exact_duplicate_groups"] >= 1
    assert len(report["cross_class_conflicts"]) >= 1
    assert any("blurry" in k.lower() for k in report["quality_issue_counts"])


def test_leakage_free_split_keeps_duplicate_clusters_together(tmp_path: Path):
    records = []
    for cls in ("late_blight", "healthy"):
        for c in range(10):
            sha = f"{cls}_{c}"
            cluster = f"cluster_{cls}_{c}"
            # Put 2 identical/near-duplicate items in each cluster
            records.append({"path": f"{cls}/{c}_a.jpg", "class": cls, "sha256": f"{sha}_a", "dup_cluster": cluster, "quality_ok": True})
            records.append({"path": f"{cls}/{c}_b.jpg", "class": cls, "sha256": f"{sha}_b", "dup_cluster": cluster, "quality_ok": True})

    splits = split_dataset_records(records, train_ratio=0.7, val_ratio=0.15, seed=42)
    assert sum(len(v) for v in splits.values()) == len(records)
    leak = verify_no_split_leakage(splits)
    assert leak["leak_free"] is True
    assert leak["overlaps"] == []


def test_compute_classification_metrics_exact_values():
    y_true = [0, 0, 1, 1, 2, 2]
    y_pred = [0, 1, 1, 1, 2, 2]
    metrics = compute_classification_metrics(y_true, y_pred, ["blight", "blast", "healthy"])
    assert metrics["total_samples"] == 6
    assert metrics["accuracy"] == round(5 / 6, 4)
    assert metrics["per_class"]["blight"]["precision"] == 1.0
    assert metrics["per_class"]["blight"]["recall"] == 0.5
    assert metrics["per_class"]["healthy"]["f1"] == 1.0
    assert metrics["confusion_matrix"] == [[1, 1, 0], [0, 2, 0], [0, 0, 2]]


def test_manifest_builder_compatible_with_onnx_backend_contract(tmp_path: Path):
    manifest = build_manifest(
        model_name="terralux-leaf-test",
        model_version="0.5.0",
        architecture="MobileNetV3-Small",
        classes=[
            {"id": "potato_late_blight", "label": "Late blight"},
            {"id": "healthy_leaf", "label": "Healthy leaf"},
        ],
        dataset_provenance="Unit test fixture",
        license_name="CC BY 4.0",
        eval_metrics={"accuracy": 0.9, "macro_f1": 0.89},
        onnx_size_mb=9.4,
    )
    m_path = tmp_path / "manifest.json"
    m_path.write_text(json.dumps(manifest), encoding="utf-8")
    # Confirm OnnxLeafModelBackend fails cleanly due to missing .onnx (not manifest format)
    backend = OnnxLeafModelBackend(str(tmp_path / "missing.onnx"), str(m_path))
    assert backend.is_ready is False
    assert "Model file not found" in backend.info()["error"]
