"""Corpus loader for the Mission 1.5 RAG service.

Primary source: ``data/knowledge_base.json`` (500 curated English/French Q/A entries).
Retrieval text uses the English answer (``answer_en``) so user-facing answers stay English;
multilingual ``variants`` and ``keywords`` are retained as matching aliases only.
Optional markdown guide files under ``data/guides/*.md`` are chunked by heading when present.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("terralux.rag.corpus")

_REPO_ROOT = Path(__file__).resolve().parents[2]
KB_PATH = _REPO_ROOT / "data" / "knowledge_base.json"
GUIDES_DIR = _REPO_ROOT / "data" / "guides"

_CACHE: Dict[str, Any] = {"chunks": [], "loaded_at": None}


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def _chunk_from_kb_entry(entry: Dict[str, Any], source_sha: str) -> Dict[str, Any]:
    answer_en = entry.get("answer_en") or entry.get("answer") or ""
    aliases = " ".join(entry.get("variants", []) or [])
    keywords = " ".join(entry.get("keywords", []) or [])
    return {
        "chunk_id": str(entry.get("id")),
        "category": entry.get("category", "general"),
        "question": entry.get("question", ""),
        "text": " ".join([answer_en, entry.get("question", ""), aliases, keywords]),
        "answer_en": answer_en,
        "keywords": entry.get("keywords", []) or [],
        "source_file": "data/knowledge_base.json",
        "source_sha256": source_sha,
        "language": "en",
        "indexed_at": datetime.now(timezone.utc).isoformat(),
    }


def _chunk_markdown_guides() -> List[Dict[str, Any]]:
    chunks: List[Dict[str, Any]] = []
    if not GUIDES_DIR.exists():
        return chunks
    for md in sorted(GUIDES_DIR.glob("*.md")):
        sha = _file_sha256(md)
        heading = md.stem
        current_title = heading
        buffer: List[str] = []
        for line in md.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("#"):
                if buffer:
                    chunks.append(_make_md_chunk(md, current_title, "\n".join(buffer), sha))
                current_title = line.lstrip("# ").strip()
                buffer = []
            else:
                buffer.append(line)
        if buffer:
            chunks.append(_make_md_chunk(md, current_title, "\n".join(buffer), sha))
    return chunks


def _make_md_chunk(path: Path, title: str, body: str, sha: str) -> Dict[str, Any]:
    return {
        "chunk_id": f"guide_{path.stem}_{abs(hash(title + body)) % 10_000_000}",
        "category": "guide",
        "question": title,
        "text": f"{title}\n{body}",
        "answer_en": body.strip()[:1200],
        "keywords": [w.lower() for w in title.split() if len(w) > 3],
        "source_file": str(path.relative_to(_REPO_ROOT)),
        "source_sha256": sha,
        "language": "en",
        "indexed_at": datetime.now(timezone.utc).isoformat(),
    }


def load_corpus(*, force: bool = False) -> List[Dict[str, Any]]:
    if _CACHE["chunks"] and not force:
        return _CACHE["chunks"]
    chunks: List[Dict[str, Any]] = []
    if KB_PATH.exists():
        sha = _file_sha256(KB_PATH)
        entries = json.loads(KB_PATH.read_text(encoding="utf-8"))
        chunks.extend(_chunk_from_kb_entry(e, sha) for e in entries)
    chunks.extend(_chunk_markdown_guides())
    _CACHE["chunks"] = chunks
    _CACHE["loaded_at"] = datetime.now(timezone.utc).isoformat()
    logger.info("RAG corpus loaded: %d chunks", len(chunks))
    return chunks


def rebuild_index() -> List[Dict[str, Any]]:
    return load_corpus(force=True)


def get_chunks() -> List[Dict[str, Any]]:
    return load_corpus()


def corpus_summary() -> Dict[str, Any]:
    chunks = get_chunks()
    categories: Dict[str, int] = {}
    for c in chunks:
        categories[c["category"]] = categories.get(c["category"], 0) + 1
    files = sorted({c["source_file"] for c in chunks})
    return {
        "chunk_count": len(chunks),
        "categories": categories,
        "source_files": files,
        "loaded_at": _CACHE.get("loaded_at"),
        "status": "ESTIMATED" if chunks else "UNAVAILABLE",
    }
