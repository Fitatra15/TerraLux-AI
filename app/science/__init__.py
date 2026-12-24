"""Axis 3 — Global Scientific Data & Knowledge Infrastructure.

Modular, provider-independent scientific data catalogue, ingestion, normalization,
quality control, literature repository, knowledge graph and retrieval layer.

Honesty contract (mirrors Mission 0.6 provenance policy):
- Live upstream API successes are ``REAL``; curated local catalogues are ``ESTIMATED``;
  failed/unconfigured sources are ``UNAVAILABLE``; nothing fabricated is promoted.
- Literature records store metadata and publisher-provided abstracts only. Full text
  is never scraped; open-access links are recorded with their license and access status.
"""
from app.science.catalog import (
    SOURCE_CATALOG,
    SOURCE_DOMAINS,
    get_source,
    list_sources,
)
from app.science.retrieval import search_science, science_status

__all__ = [
    "SOURCE_CATALOG",
    "SOURCE_DOMAINS",
    "get_source",
    "list_sources",
    "search_science",
    "science_status",
]
