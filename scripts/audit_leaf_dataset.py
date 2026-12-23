"""
TerraLux AI — Leaf Disease Dataset Auditor & Leakage-Free Splitter (Mission 0.5)

Works standalone with Pillow + NumPy (no PyTorch required) to audit any
folder-per-class image dataset before model training:
  dataset_root/
    potato_late_blight/
      img_001.jpg
    healthy_leaf/
      img_002.jpg

Checks performed:
  - File readability & format validation
  - Exact duplicate detection (SHA-256)
  - Near-duplicate detection (8x8 average perceptual hash, Hamming distance <= 4)
  - Cross-class duplicate / label-conflict detection
  - Real image quality screening via `app.leaf_diagnosis.analyze_image_quality`
    (resolution, Laplacian sharpness, exposure, vegetation coverage)
  - Class balance & imbalance ratio
  - Deterministic leakage-free stratified group split (train / val / test)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

# Ensure repo root is importable when invoked as a standalone script
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from app.leaf_diagnosis import analyze_image_quality

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_ahash(image: Image.Image, hash_size: int = 8) -> str:
    """Computes a 64-bit average perceptual hash hex string for near-duplicate clustering."""
    gray = image.convert("L").resize((hash_size, hash_size), Image.Resampling.BILINEAR)
    pixels = np.asarray(gray, dtype=np.float32)
    mean_val = float(np.mean(pixels))
    bits = (pixels >= mean_val).flatten()
    val = 0
    for bit in bits:
        val = (val << 1) | int(bit)
    return f"{val:0{(hash_size * hash_size) // 4}x}"


def hamming_distance_hex(h1: str, h2: str) -> int:
    return bin(int(h1, 16) ^ int(h2, 16)).count("1")


def audit_dataset(dataset_root: Path, near_dup_hamming: int = 4) -> Dict[str, Any]:
    """Scans a class-folder dataset and returns a structured scientific audit report."""
    if not dataset_root.exists() or not dataset_root.is_dir():
        return {
            "status": "dataset_missing",
            "dataset_root": str(dataset_root),
            "total_images": 0,
            "classes": {},
            "records": [],
            "issues": [f"Dataset directory not found: {dataset_root}"],
        }

    records: List[Dict[str, Any]] = []
    unreadable: List[Dict[str, str]] = []
    class_counts: Counter = Counter()
    quality_issue_counts: Counter = Counter()
    sha_map: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for entry in sorted(dataset_root.iterdir()):
        if not entry.is_dir():
            continue
        cls_name = entry.name
        for img_path in sorted(entry.rglob("*")):
            if not img_path.is_file() or img_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            try:
                sha = compute_sha256(img_path)
                with Image.open(img_path) as img:
                    img.load()
                    qa = analyze_image_quality(img)
                    ahash = compute_ahash(qa["rgb_image"])
                iq = qa["image_quality"]
                issues = list(iq["issues"])
                if not iq["foliage_detected"]:
                    issues.append("no_foliage_detected")
                for iss in issues:
                    quality_issue_counts[iss] += 1
                rec = {
                    "path": str(img_path.relative_to(dataset_root)).replace("\\", "/"),
                    "class": cls_name,
                    "sha256": sha,
                    "ahash": ahash,
                    "width": iq["width"],
                    "height": iq["height"],
                    "sharpness": iq["sharpness_laplacian_var"],
                    "mean_brightness": iq["mean_brightness"],
                    "foliage_detected": iq["foliage_detected"],
                    "quality_ok": len(iq["issues"]) == 0,
                    "issues": issues,
                }
                records.append(rec)
                sha_map[sha].append(rec)
                class_counts[cls_name] += 1
            except Exception as exc:
                unreadable.append({"path": str(img_path), "error": str(exc)})

    # Exact duplicate & cross-class conflict detection
    exact_dup_groups: List[Dict[str, Any]] = []
    cross_class_conflicts: List[Dict[str, Any]] = []
    for sha, group in sha_map.items():
        if len(group) > 1:
            classes = sorted({g["class"] for g in group})
            info = {"sha256": sha, "count": len(group), "classes": classes, "paths": [g["path"] for g in group]}
            exact_dup_groups.append(info)
            if len(classes) > 1:
                cross_class_conflicts.append(info)

    # Near-duplicate detection via perceptual hash (union-find clustering)
    parent = list(range(len(records)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    near_dup_pairs = 0
    for i in range(len(records)):
        for j in range(i + 1, len(records)):
            if records[i]["sha256"] == records[j]["sha256"]:
                union(i, j)
                continue
            if hamming_distance_hex(records[i]["ahash"], records[j]["ahash"]) <= near_dup_hamming:
                near_dup_pairs += 1
                union(i, j)

    cluster_ids = {}
    for idx, rec in enumerate(records):
        root = find(idx)
        if root not in cluster_ids:
            cluster_ids[root] = f"cluster_{len(cluster_ids):06d}"
        rec["dup_cluster"] = cluster_ids[root]

    if class_counts:
        min_c = min(class_counts.values())
        max_c = max(class_counts.values())
        imbalance_ratio = round(max_c / min_c, 2) if min_c > 0 else float("inf")
    else:
        imbalance_ratio = 0.0

    issues_summary: List[str] = []
    if len(records) == 0:
        issues_summary.append("No supported image files found.")
    if unreadable:
        issues_summary.append(f"{len(unreadable)} unreadable image file(s).")
    if cross_class_conflicts:
        issues_summary.append(f"{len(cross_class_conflicts)} exact duplicate group(s) span multiple classes (label conflict).")
    if exact_dup_groups:
        issues_summary.append(f"{len(exact_dup_groups)} exact duplicate group(s) detected; deduplicate before training.")
    if near_dup_pairs > 0:
        issues_summary.append(f"{near_dup_pairs} near-duplicate image pair(s) clustered for leakage-free splitting.")
    if imbalance_ratio > 3.0:
        issues_summary.append(f"High class imbalance ratio ({imbalance_ratio}x); use class weighting or balanced sampling.")

    status = "EMPTY" if not records else ("NEEDS_CLEANING" if (cross_class_conflicts or unreadable) else "AUDITED")
    return {
        "status": status,
        "dataset_root": str(dataset_root),
        "total_images": len(records),
        "unreadable_count": len(unreadable),
        "unreadable": unreadable,
        "classes": dict(sorted(class_counts.items())),
        "num_classes": len(class_counts),
        "imbalance_ratio": imbalance_ratio,
        "exact_duplicate_groups": len(exact_dup_groups),
        "cross_class_conflicts": cross_class_conflicts,
        "near_duplicate_pairs": near_dup_pairs,
        "quality_issue_counts": dict(quality_issue_counts),
        "issues": issues_summary,
        "records": records,
    }


def split_dataset_records(
    records: List[Dict[str, Any]],
    *,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
    seed: int = 42,
    exclude_poor_quality: bool = True,
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Deterministic, leakage-free stratified split grouped by `dup_cluster` (or `sha256`).
    Guarantees no exact or near-duplicate cluster appears in more than one split.
    """
    if not (0.0 < train_ratio < 1.0 and 0.0 < val_ratio < 1.0 and train_ratio + val_ratio < 1.0):
        raise ValueError("Invalid split ratios: train_ratio + val_ratio must be strictly between 0 and 1.")

    filtered = [r for r in records if (r.get("quality_ok", True) if exclude_poor_quality else True)]
    # Group strictly by duplicate cluster so near-duplicates never leak across splits
    clusters_by_class: Dict[str, Dict[str, List[Dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for rec in filtered:
        key = rec.get("dup_cluster") or rec.get("sha256") or rec["path"]
        clusters_by_class[rec["class"]][key].append(rec)

    rng = random.Random(seed)
    splits: Dict[str, List[Dict[str, Any]]] = {"train": [], "val": [], "test": []}

    for cls_name in sorted(clusters_by_class.keys()):
        cluster_keys = sorted(clusters_by_class[cls_name].keys())
        rng.shuffle(cluster_keys)
        n = len(cluster_keys)
        if n == 1:
            train_end, val_end = 1, 1
        elif n == 2:
            train_end, val_end = 1, 2
        else:
            train_end = max(1, int(round(n * train_ratio)))
            val_end = max(train_end + 1, int(round(n * (train_ratio + val_ratio))))
            if val_end >= n:
                val_end = n - 1
                train_end = min(train_end, val_end - 1)

        for ck in cluster_keys[:train_end]:
            splits["train"].extend(clusters_by_class[cls_name][ck])
        for ck in cluster_keys[train_end:val_end]:
            splits["val"].extend(clusters_by_class[cls_name][ck])
        for ck in cluster_keys[val_end:]:
            splits["test"].extend(clusters_by_class[cls_name][ck])

    return splits


def verify_no_split_leakage(splits: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """Verifies zero overlap of paths, SHA-256 hashes, and duplicate clusters across splits."""
    sets_sha = {k: {r["sha256"] for r in v if r.get("sha256")} for k, v in splits.items()}
    sets_cluster = {k: {r["dup_cluster"] for r in v if r.get("dup_cluster")} for k, v in splits.items()}
    names = ["train", "val", "test"]
    overlaps: List[str] = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            if sets_sha.get(a, set()) & sets_sha.get(b, set()):
                overlaps.append(f"sha256_overlap:{a}-{b}")
            if sets_cluster.get(a, set()) & sets_cluster.get(b, set()):
                overlaps.append(f"cluster_overlap:{a}-{b}")
    return {"leak_free": len(overlaps) == 0, "overlaps": overlaps}


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit a leaf-disease image dataset and optionally generate leakage-free splits.")
    parser.add_argument("--dataset-dir", required=True, help="Path to class-folder image dataset.")
    parser.add_argument("--output-json", required=True, help="Output path for JSON audit report.")
    parser.add_argument("--write-splits", help="Optional output path for deterministic train/val/test split manifest.")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    report = audit_dataset(Path(args.dataset_dir))
    out_path = Path(args.output_json)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Omit bulky per-image list in summary file if writing split separately
    summary = {k: v for k, v in report.items() if k != "records"}
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))

    if args.write_splits and report["total_images"] > 0:
        splits = split_dataset_records(report["records"], seed=args.seed)
        leak_check = verify_no_split_leakage(splits)
        split_doc = {
            "seed": args.seed,
            "leak_check": leak_check,
            "counts": {k: len(v) for k, v in splits.items()},
            "splits": {k: [{"path": r["path"], "class": r["class"], "sha256": r["sha256"], "dup_cluster": r.get("dup_cluster")} for r in v] for k, v in splits.items()},
        }
        sp = Path(args.write_splits)
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(json.dumps(split_doc, indent=2), encoding="utf-8")
        if not leak_check["leak_free"]:
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
