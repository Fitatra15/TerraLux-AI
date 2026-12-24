"""Dataset manifest with SHA-256 hashes and PII screening (Mission 1.9).

Rules:
- Every listed dataset file records its SHA-256, byte size and record count.
- Text corpora are screened for obvious emails, phone numbers and IBAN-like tokens.
- Farmer-contributed pilot data must be anonymised; a hit marks ``redaction_required`` and
  blocks promotion, rather than being silently stripped after publication.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,17}\d)")
IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{8,24}\b")

DATASET_SPECS: List[Dict[str, Any]] = [
    {
        "key": "rag_grounding_eval",
        "path": Path("data/rag/eval_set.jsonl"),
        "license": "internal-evaluation-only",
        "description": "Curated English agronomy Q/A pairs used for RAG grounding and citation checks.",
        "split": "evaluation",
    },
    {
        "key": "rules_v3_ground_truth",
        "path": Path("data/knowledge_base.json"),
        "license": "FAO ECOCROP derived; internal reference",
        "description": "Static agronomic reference knowledge used by rules-v3 components.",
        "split": "reference",
    },
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan_text_pii(text: str) -> Dict[str, Any]:
    emails = sorted(set(EMAIL_RE.findall(text)))
    ibans = sorted(set(IBAN_RE.findall(text)))
    phones = sorted(
        p for p in PHONE_RE.findall(text) if any(ch.isdigit() for ch in p) and len(re.sub(r"\D", "", p)) >= 8
    )
    hits = {"emails": emails, "phone_like": phones, "iban_like": ibans}
    return {
        "redaction_required": bool(emails or phones or ibans),
        "hits": hits,
    }


def _record_count(path: Path) -> int:
    if path.suffix == ".jsonl":
        return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    return 1


def build_dataset_manifest(root: Optional[Path] = None) -> Dict[str, Any]:
    root = root or Path.cwd()
    datasets: List[Dict[str, Any]] = []
    for spec in DATASET_SPECS:
        path = root / spec["path"]
        if not path.exists():
            datasets.append({
                "key": spec["key"],
                "path": str(spec["path"]),
                "available": False,
                "data_status": "UNAVAILABLE",
                "note": "Dataset file not produced yet.",
            })
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        pii = scan_text_pii(text)
        datasets.append({
            "key": spec["key"],
            "path": str(spec["path"]),
            "available": True,
            "data_status": "REAL" if not pii["redaction_required"] else "ESTIMATED",
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
            "records": _record_count(path),
            "license": spec["license"],
            "split": spec["split"],
            "description": spec["description"],
            "pii_scan": pii,
        })
    return {
        "datasets": datasets,
        "summary": {
            "registered": len(DATASET_SPECS),
            "available": sum(1 for d in datasets if d.get("available")),
            "needing_redaction": sum(1 for d in datasets if d.get("pii_scan", {}).get("redaction_required")),
        },
    }
