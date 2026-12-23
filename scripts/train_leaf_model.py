"""
TerraLux AI — Reproducible Leaf Disease Training, Evaluation & ONNX Export Pipeline (Mission 0.5)

Features:
- Pure-NumPy scientific evaluation metrics (`compute_classification_metrics`):
  accuracy, per-class precision/recall/F1, macro-F1, weighted-F1, and confusion matrix.
- Manifest builder (`build_manifest`) conforming strictly to `app.leaf_diagnosis.OnnxLeafModelBackend`.
- Guarded PyTorch/torchvision MobileNetV3-Small fine-tuning + ONNX export CLI
  (only runs when `torch`, `torchvision`, `onnx`, and `onnxruntime` are installed AND
  a verified leakage-free split manifest from `scripts/audit_leaf_dataset.py` is supplied).
- Never fabricates weights, metrics, or validation results.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

MAX_DEPLOY_ONNX_SIZE_MB = 25.0  # Safe CPU/RAM budget for 512 MB Render free tier


def compute_classification_metrics(
    y_true: List[int],
    y_pred: List[int],
    class_names: List[str],
) -> Dict[str, Any]:
    """
    Computes exact per-class precision, recall, F1, macro-F1, weighted-F1,
    accuracy, and confusion matrix (rows=true, cols=pred) using NumPy only.
    """
    if len(y_true) != len(y_pred) or len(y_true) == 0:
        raise ValueError("y_true and y_pred must be non-empty sequences of equal length.")
    n_cls = len(class_names)
    cm = np.zeros((n_cls, n_cls), dtype=np.int64)
    for t, p in zip(y_true, y_pred):
        cm[int(t), int(p)] += 1

    total = int(np.sum(cm))
    accuracy = float(np.trace(cm) / total) if total > 0 else 0.0

    per_class: Dict[str, Dict[str, Any]] = {}
    f1s: List[float] = []
    supports: List[int] = []
    for i, name in enumerate(class_names):
        tp = int(cm[i, i])
        fp = int(np.sum(cm[:, i]) - tp)
        fn = int(np.sum(cm[i, :]) - tp)
        support = int(np.sum(cm[i, :]))
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        per_class[name] = {
            "precision": round(float(precision), 4),
            "recall": round(float(recall), 4),
            "f1": round(float(f1), 4),
            "support": support,
        }
        f1s.append(f1)
        supports.append(support)

    macro_f1 = float(np.mean(f1s)) if f1s else 0.0
    weighted_f1 = float(np.sum(np.array(f1s) * np.array(supports)) / total) if total > 0 else 0.0

    return {
        "total_samples": total,
        "accuracy": round(accuracy, 4),
        "macro_f1": round(macro_f1, 4),
        "weighted_f1": round(weighted_f1, 4),
        "per_class": per_class,
        "confusion_matrix": cm.tolist(),
        "class_names": list(class_names),
    }


def build_manifest(
    *,
    model_name: str,
    model_version: str,
    architecture: str,
    classes: List[Dict[str, str]],
    dataset_provenance: str,
    license_name: str,
    eval_metrics: Dict[str, Any],
    input_size: List[int] | None = None,
    normalization: Dict[str, List[float]] | None = None,
    onnx_size_mb: Optional[float] = None,
) -> Dict[str, Any]:
    """Generates a manifest JSON strictly compatible with `OnnxLeafModelBackend`."""
    if len(classes) < 2:
        raise ValueError("Manifest requires at least 2 validated classes.")
    return {
        "model_name": model_name,
        "model_version": model_version,
        "architecture": architecture,
        "input_size": input_size or [224, 224],
        "input_layout": "NCHW",
        "normalization": normalization or {
            "mean": [0.485, 0.456, 0.406],
            "std": [0.229, 0.224, 0.225],
        },
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset_provenance": dataset_provenance,
        "license": license_name,
        "onnx_size_mb": round(float(onnx_size_mb), 2) if onnx_size_mb is not None else None,
        "eval_metrics": eval_metrics,
        "classes": classes,
    }


def _check_training_deps() -> List[str]:
    missing = []
    for pkg in ("torch", "torchvision", "onnx", "onnxruntime"):
        try:
            __import__(pkg)
        except ImportError:
            missing.append(pkg)
    return missing


def train_and_export(args: argparse.Namespace) -> int:
    split_path = Path(args.split_manifest)
    if not split_path.is_file():
        print(f"ERROR: split manifest not found: {split_path}", file=sys.stderr)
        return 2

    split_doc = json.loads(split_path.read_text(encoding="utf-8"))
    leak = split_doc.get("leak_check", {})
    if not leak.get("leak_free", False):
        print(f"ERROR: refusing to train on leaky split: {leak}", file=sys.stderr)
        return 2

    missing = _check_training_deps()
    if missing:
        print(
            json.dumps(
                {
                    "status": "missing_dependencies",
                    "missing": missing,
                    "message": (
                        "Install torch, torchvision, onnx, and onnxruntime in a dedicated training environment "
                        "(e.g., local GPU workstation or Colab) to execute MobileNetV3-Small fine-tuning."
                    ),
                    "split_counts": split_doc.get("counts"),
                },
                indent=2,
            )
        )
        return 3

    import torch
    import torch.nn as nn
    from PIL import Image
    from torch.utils.data import DataLoader, Dataset
    from torchvision import models, transforms

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    dataset_root = Path(args.dataset_dir)
    all_classes = sorted({r["class"] for r in split_doc["splits"]["train"]})
    class_to_idx = {c: i for i, c in enumerate(all_classes)}

    train_tf = transforms.Compose([
        transforms.RandomResizedCrop(224, scale=(0.7, 1.0)),
        transforms.RandomHorizontalFlip(),
        transforms.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.2),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])
    eval_tf = transforms.Compose([
        transforms.Resize(256),
        transforms.CenterCrop(224),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])

    class _ManifestDataset(Dataset):
        def __init__(self, items, tf):
            self.items = items
            self.tf = tf

        def __len__(self):
            return len(self.items)

        def __getitem__(self, idx):
            rec = self.items[idx]
            with Image.open(dataset_root / rec["path"]) as im:
                im = im.convert("RGB")
                return self.tf(im), class_to_idx[rec["class"]]

    train_ds = _ManifestDataset(split_doc["splits"]["train"], train_tf)
    val_ds = _ManifestDataset(split_doc["splits"]["val"], eval_tf)
    test_ds = _ManifestDataset(split_doc["splits"]["test"], eval_tf)

    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, num_workers=0)
    test_loader = DataLoader(test_ds, batch_size=args.batch_size, shuffle=False, num_workers=0)

    # Inverse-frequency class weights for imbalanced field datasets
    counts = np.bincount([class_to_idx[r["class"]] for r in split_doc["splits"]["train"]], minlength=len(all_classes))
    weights = np.sum(counts) / np.maximum(counts * len(all_classes), 1)
    criterion = nn.CrossEntropyLoss(weight=torch.tensor(weights, dtype=torch.float32, device=device))

    model = models.mobilenet_v3_small(weights=models.MobileNet_V3_Small_Weights.DEFAULT)
    model.classifier[3] = nn.Linear(model.classifier[3].in_features, len(all_classes))
    model.to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)

    best_f1 = -1.0
    best_state = None
    for epoch in range(1, args.epochs + 1):
        model.train()
        for xb, yb in train_loader:
            xb, yb = xb.to(device), yb.to(device)
            optimizer.zero_grad()
            loss = criterion(model(xb), yb)
            loss.backward()
            optimizer.step()

        model.eval()
        vt, vp = [], []
        with torch.no_grad():
            for xb, yb in val_loader:
                preds = torch.argmax(model(xb.to(device)), dim=1).cpu().tolist()
                vt.extend(yb.tolist())
                vp.extend(preds)
        vm = compute_classification_metrics(vt, vp, all_classes)
        print(f"Epoch {epoch}/{args.epochs} — val_acc={vm['accuracy']:.4f} val_macro_f1={vm['macro_f1']:.4f}")
        if vm["macro_f1"] > best_f1:
            best_f1 = vm["macro_f1"]
            best_state = {k: v.cpu() for k, v in model.state_dict().items()}

    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()

    # Final held-out test evaluation
    tt, tp = [], []
    with torch.no_grad():
        for xb, yb in test_loader:
            preds = torch.argmax(model(xb.to(device)), dim=1).cpu().tolist()
            tt.extend(yb.tolist())
            tp.extend(preds)
    test_metrics = compute_classification_metrics(tt, tp, all_classes)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = out_dir / f"{args.model_name}.onnx"
    manifest_path = out_dir / f"{args.model_name}.manifest.json"

    dummy = torch.randn(1, 3, 224, 224, device=device)
    torch.onnx.export(
        model,
        dummy,
        str(onnx_path),
        input_names=["input"],
        output_names=["logits"],
        dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}},
        opset_version=17,
    )
    size_mb = os.path.getsize(onnx_path) / (1024 * 1024)
    if size_mb > MAX_DEPLOY_ONNX_SIZE_MB:
        print(f"WARNING: exported ONNX size {size_mb:.2f} MB exceeds Render budget ({MAX_DEPLOY_ONNX_SIZE_MB} MB).")

    manifest = build_manifest(
        model_name=args.model_name,
        model_version=args.model_version,
        architecture="MobileNetV3-Small",
        classes=[{"id": c, "label": c.replace("_", " ").title()} for c in all_classes],
        dataset_provenance=args.dataset_provenance,
        license_name=args.license,
        eval_metrics=test_metrics,
        onnx_size_mb=size_mb,
    )
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"onnx_path": str(onnx_path), "manifest_path": str(manifest_path), "test_metrics": test_metrics}, indent=2))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Train and export a validated leaf-disease MobileNetV3-Small ONNX model.")
    parser.add_argument("--dataset-dir", required=True)
    parser.add_argument("--split-manifest", required=True)
    parser.add_argument("--output-dir", default="artifacts/leaf_model")
    parser.add_argument("--model-name", default="terralux-leaf-mobilenetv3")
    parser.add_argument("--model-version", default="0.5.0")
    parser.add_argument("--dataset-provenance", required=True)
    parser.add_argument("--license", required=True)
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    return train_and_export(args)


if __name__ == "__main__":
    raise SystemExit(main())
