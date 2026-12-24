"""Citation verification: every cited chunk_id must resolve in the loaded corpus.

No hallucinated source identifiers are emitted; unknown citations are dropped and reported.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from app.rag.corpus import get_chunks


def index_by_id() -> Dict[str, Dict[str, Any]]:
    return {c["chunk_id"]: c for c in get_chunks()}


def verify_citations(chunk_ids: List[str]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Return (valid_source_records, unknown_chunk_ids)."""
    by_id = index_by_id()
    valid: List[Dict[str, Any]] = []
    unknown: List[str] = []
    for cid in chunk_ids:
        chunk = by_id.get(cid)
        if chunk is None:
            unknown.append(cid)
            continue
        valid.append(
            {
                "chunk_id": cid,
                "category": chunk.get("category"),
                "source_file": chunk.get("source_file"),
                "source_sha256": chunk.get("source_sha256"),
                "snippet": (chunk.get("answer_en") or chunk.get("text") or "")[:280],
                "keywords": chunk.get("keywords", []),
                "question": chunk.get("question", ""),
            }
        )
    return valid, unknown


def format_sources(valid: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [
        {
            "chunk_id": s["chunk_id"],
            "category": s["category"],
            "source": s["source_file"],
            "sha256_prefix": (s.get("source_sha256") or "")[:12],
            "snippet": s["snippet"],
        }
        for s in valid
    ]
