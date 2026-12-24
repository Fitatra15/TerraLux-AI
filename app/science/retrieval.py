"""Axis 3 — Unified scientific retrieval (local normalized records + live literature fan-out).

Local results come only from persisted canonical records. Live calls run through
connectors with retries/cache; failures are reported as UNAVAILABLE sources and never
produce placeholder items. Ranking blends lexical overlap with source reliability.
"""
from __future__ import annotations

import logging
import os
from collections import Counter
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.provenance import DataStatus, build_provenance
from app.rag.retrieval import tokenize
from app.science import health as health_mod
from app.science.connectors import get_connector
from app.science.catalog import SOURCE_CATALOG, get_source
from app.science.fetcher import SourceUnavailableError
from app.science.models import ScienceRecord
from app.science.quality import enrich_record_quality

logger = logging.getLogger("terralux.science.retrieval")

_LIVE_LITERATURE = ["openalex", "crossref", "semantic_scholar", "europe_pmc", "doaj"]


def _text_of(payload: Dict[str, Any]) -> str:
    return " ".join([
        payload.get("title") or "",
        payload.get("abstract") or "",
        payload.get("venue") or "",
        " ".join(payload.get("topics") or []),
        payload.get("summary") or "",
    ])


def _local_score(query_tokens: List[str], payload: Dict[str, Any]) -> float:
    text_tokens = tokenize(_text_of(payload))
    if not text_tokens:
        return 0.0
    counts = Counter(text_tokens)
    score = 0.0
    for token in query_tokens:
        tf = counts.get(token, 0)
        if tf:
            score += (1.0 + tf) * (3.0 if token in tokenize(payload.get("title") or "") else 1.0)
    return round(score / (1.0 + len(text_tokens) / 20.0), 4)


def search_local(db: Session, query: str, *, top_k: int = 8,
                  record_type: Optional[str] = None) -> List[Dict[str, Any]]:
    q_tokens = tokenize(query)
    if not q_tokens:
        return []
    query = db.query(ScienceRecord)
    if record_type:
        query = query.filter(ScienceRecord.record_type == record_type)
    scored: List[Dict[str, Any]] = []
    for row in query.all():
        payload = row.payload_json or {}
        score = _local_score(q_tokens, payload)
        if score <= 0:
            continue
        reliability = float((payload.get("provenance") or {}).get("reliability") or 0.5)
        item = dict(payload)
        item["id"] = row.id
        item["score"] = round(score * (0.6 + 0.8 * reliability), 4)
        item["retrieval_layer"] = "local_index"
        scored.append(item)
    scored.sort(key=lambda r: r["score"], reverse=True)
    return scored[:top_k]


def live_search(query: str, *, sources: Optional[List[str]] = None, limit: int = 5,
                transport: Optional[Any] = None) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    results: List[Dict[str, Any]] = []
    sources_status: List[Dict[str, Any]] = []
    for source_id in (sources or _LIVE_LITERATURE):
        descriptor = get_source(source_id)
        if descriptor is None:
            continue
        try:
            connector = get_connector(source_id, transport=transport)
            records = connector.search(query, limit=limit)
            for rec in records:
                enriched = enrich_record_quality(rec)
                enriched["retrieval_layer"] = "live_index"
                results.append(enriched)
            health_entry = health_mod.get_health(source_id, descriptor.reliability_default)
            sources_status.append({
                "source_id": source_id,
                "status": "REAL" if records else "UNAVAILABLE",
                "returned": len(records),
                "reliability": health_entry.get("reliability"),
                "reason": None if records else "No records returned for this query.",
            })
        except SourceUnavailableError as exc:
            sources_status.append({
                "source_id": source_id, "status": "UNAVAILABLE", "returned": 0,
                "reliability": health_mod.get_health(source_id, descriptor.reliability_default).get("reliability"),
                "reason": exc.reason,
            })
        except Exception as exc:  # pragma: no cover - defensive fan-out
            logger.warning("Live literature connector %s degraded: %s", source_id, exc)
            sources_status.append({
                "source_id": source_id, "status": "UNAVAILABLE", "returned": 0,
                "reliability": descriptor.reliability_default,
                "reason": f"{type(exc).__name__}: {exc}",
            })
    return results, sources_status


def search_science(
    query: str,
    *,
    db: Session,
    top_k: int = 8,
    record_type: Optional[str] = None,
    sources: Optional[List[str]] = None,
    allow_live: bool = True,
    transport: Optional[Any] = None,
) -> Dict[str, Any]:
    local = search_local(db, query, top_k=top_k, record_type=record_type)
    live: List[Dict[str, Any]] = []
    sources_status: List[Dict[str, Any]] = []
    if allow_live and not record_type:
        live, sources_status = live_search(query, sources=sources, limit=5, transport=transport)

    by_fingerprint: Dict[str, Dict[str, Any]] = {}
    for item in local + live:
        key = item.get("doi") or item.get("fingerprint")
        if not key:
            continue
        prev = by_fingerprint.get(key)
        if prev is None or item.get("score", 0) > prev.get("score", 0):
            by_fingerprint[key] = item
    results = sorted(by_fingerprint.values(), key=lambda r: r.get("score", 0), reverse=True)[:top_k]

    any_live = any(r.get("retrieval_layer") == "live_index" for r in results)
    any_local = any(r.get("retrieval_layer") == "local_index" for r in results)
    status = DataStatus.REAL if any_live else (DataStatus.ESTIMATED if any_local or results else DataStatus.UNAVAILABLE)

    provenance = [build_provenance(
        source="TerraLux scientific knowledge layer (Axis 3)",
        status=status,
        method="hybrid_local_catalog_plus_live_metadata_search",
        uncertainty="Live items are publisher/index metadata and abstracts; local catalogue items are advisory references.",
        limitations=[
            "No full-text reproduction; links respect publisher access and licence.",
            "Relevance ranking is lexical; domain experts should review citations before decisions.",
        ],
        model_or_method_version="science-retrieval-v1.0",
    ).model_dump()]

    return {
        "query": query,
        "results": results,
        "sources_status": sources_status,
        "data_status": status.value,
        "provenance": provenance,
        "license_notice": (
            "Records retain their source licence. OpenAlex/Crossref/DOAJ metadata may be reused with "
            "attribution; Semantic Scholar and Europe PMC items are cached as metadata only."
        ),
        "counts": {"results": len(results), "local": len(local), "live": len(live)},
    }


def science_status(db: Session) -> Dict[str, Any]:
    total = db.query(ScienceRecord).count()
    by_type: Dict[str, int] = {}
    by_status: Dict[str, int] = {}
    by_source: Dict[str, int] = {}
    for row in db.query(ScienceRecord).all():
        by_type[row.record_type] = by_type.get(row.record_type, 0) + 1
        by_status[row.data_status] = by_status.get(row.data_status, 0) + 1
        by_source[row.source_id] = by_source.get(row.source_id, 0) + 1
    return {
        "schema_version": "1.0",
        "record_counts": {"total": total, "by_type": by_type, "by_status": by_status, "by_source": by_source},
        "domains": [{"id": d, **meta} for d, meta in _domain_map().items()],
        "connectors": [
            {
                "source_id": c.source_id, "kind": c.kind, "access": c.access,
                "license": c.license, "domains": c.domains,
                "reliability": health_mod.get_health(c.source_id, c.reliability_default).get("reliability"),
                "configured": bool(not c.auth_env_var or os.getenv(c.auth_env_var)),
            }
            for c in SOURCE_CATALOG
        ],
        "rag_integration": "science records feed /rag/ask when include_science=true and the local layer is populated.",
        "policy": {
            "full_text": "metadata_and_abstract_only",
            "unavailable_sources": "UNAVAILABLE is reported, never synthesised.",
        },
    }


def _domain_map():
    from app.science.catalog import SOURCE_DOMAINS
    return SOURCE_DOMAINS
