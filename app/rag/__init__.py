"""Mission 1.5 — Retrieval-Augmented Generation package (hybrid retrieval, verified citations, guardrails)."""
from app.rag.corpus import load_corpus, get_chunks, rebuild_index, corpus_summary
from app.rag.service import answer_question, rag_status
from app.rag.citations import verify_citations, format_sources

__all__ = [
    "load_corpus",
    "get_chunks",
    "rebuild_index",
    "corpus_summary",
    "answer_question",
    "rag_status",
    "verify_citations",
    "format_sources",
]
