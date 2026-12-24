"""Mission 1.5 — RAG answer service.

Output contract (English only):
{
  "answer": str,
  "facts": [{text, chunk_id, status}],
  "sources": [{chunk_id, category, source, ...}],
  "interpretation": str,
  "data_status": ESTIMATED | REAL | UNAVAILABLE,
  "provenance": [...],
  "guardrail": {"blocked": bool, "rule": str|null, "pii_redacted": [...]}
}

Rules:
- Corpus-grounded facts are ESTIMATED curated knowledge; REAL only for an enabled live web source.
- No fact without a verified chunk citation; empty retrieval -> UNAVAILABLE.
- Refused scope questions return a guardrail message with status UNAVAILABLE and zero sources.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from app.provenance import DataStatus, build_provenance
from app.rag.citations import format_sources, verify_citations
from app.rag.corpus import corpus_summary
from app.rag.guardrails import check_question
from app.rag.retrieval import retrieve

logger = logging.getLogger("terralux.rag.service")


def _try_web_facts(question: str, top_k: int = 3) -> List[Dict[str, Any]]:
    """Optional Tavily web grounding; disabled/degraded -> empty list, never an error path."""
    try:
        from app.config import settings
        if not settings.TAVILY_API_KEY:
            return []
        from app.dynamic_engine import search_tavily
        results = search_tavily(question) or []
        facts = []
        for item in results[:top_k]:
            facts.append(
                {
                    "text": item.get("content") or item.get("title") or "",
                    "chunk_id": f"web:{item.get('url', 'unknown')}",
                    "title": item.get("title"),
                    "url": item.get("url"),
                    "status": DataStatus.REAL.value,
                }
            )
        return [f for f in facts if f["text"]]
    except Exception as exc:
        logger.warning("RAG web grounding degraded: %s", exc)
        return []


def answer_question(question: str, *, top_k: int = 5, include_web: bool = False) -> Dict[str, Any]:
    guard = check_question(question)
    base_provenance = build_provenance(
        source="TerraLux curated agronomy knowledge base (data/knowledge_base.json)",
        status=DataStatus.ESTIMATED,
        method="hybrid_bm25_tfidf_verified_citations",
        uncertainty="Curated advisory corpus; local field validation required before decisions.",
        limitations=[
            "No external live database facts unless a web source is explicitly enabled and reachable.",
            "Citations refer to curated entries, not peer-reviewed publications by default.",
        ],
        model_or_method_version="rag-v1.0",
    )

    if guard.blocked:
        return {
            "answer": guard.message,
            "facts": [],
            "sources": [],
            "interpretation": "Question blocked by scope guardrail.",
            "data_status": DataStatus.UNAVAILABLE.value,
            "provenance": [base_provenance.model_dump()],
            "guardrail": {"blocked": True, "rule": guard.rule, "pii_redacted": guard.pii_redacted},
        }

    chunks = retrieve(question, top_k=top_k)
    web_facts = _try_web_facts(question, top_k=3) if include_web else []

    if not chunks and not web_facts:
        return {
            "answer": (
                "No verified agronomic source was found for this question in the local knowledge "
                "base. Rephrase around soil, crop choice, water balance, climate risk, EO indices "
                "or restoration, or configure additional knowledge documents."
            ),
            "facts": [],
            "sources": [],
            "interpretation": "Retrieval empty; no answer asserted.",
            "data_status": DataStatus.UNAVAILABLE.value,
            "provenance": [base_provenance.model_dump()],
            "guardrail": {"blocked": False, "rule": None, "pii_redacted": guard.pii_redacted},
        }

    facts: List[Dict[str, Any]] = []
    cited_ids: List[str] = []
    for chunk in chunks:
        text = chunk.get("answer_en") or chunk.get("text") or ""
        facts.append(
            {
                "text": text.strip()[:600],
                "chunk_id": chunk["chunk_id"],
                "category": chunk.get("category"),
                "score": chunk.get("score"),
                "status": DataStatus.ESTIMATED.value,
            }
        )
        cited_ids.append(chunk["chunk_id"])
    facts.extend(web_facts)

    valid_sources, unknown = verify_citations(cited_ids)
    sources = format_sources(valid_sources)
    for web in web_facts:
        sources.append(
            {
                "chunk_id": web["chunk_id"],
                "category": "web_live",
                "source": web.get("url"),
                "title": web.get("title"),
                "status": DataStatus.REAL.value,
            }
        )

    answer_parts = [f["text"] for f in facts if f["text"]]
    answer = "\n".join(f"• {part}" for part in answer_parts[:top_k])
    interpretation = (
        "Synthesis of curated advisory sources; treat as decision support, not a certified "
        "agronomic prescription. Cross-check with current field observations and official services."
    )

    status = DataStatus.REAL.value if web_facts else DataStatus.ESTIMATED.value
    provenance = [base_provenance.model_dump()]
    if web_facts:
        provenance.append(
            build_provenance(
                source="Live web search grounding (Tavily, when configured)",
                status=DataStatus.REAL,
                method="web_search_snippet_retrieval",
                uncertainty="Snippet freshness and publisher bias; open the source before relying on it.",
                limitations=["No paywalled or subscription sources included."],
                model_or_method_version="rag-v1.0",
            ).model_dump()
        )

    return {
        "answer": answer,
        "facts": facts,
        "sources": sources,
        "interpretation": interpretation,
        "data_status": status,
        "provenance": provenance,
        "guardrail": {"blocked": False, "rule": None, "pii_redacted": guard.pii_redacted},
        "unknown_citations_dropped": unknown,
    }


def rag_status() -> Dict[str, Any]:
    summary = corpus_summary()
    from app.config import settings
    return {
        **summary,
        "web_search_enabled": bool(settings.TAVILY_API_KEY),
        "retrieval": "hybrid_bm25_tfidf_local",
        "language": "en",
    }
