"""Axis 3 — Scientific Intelligence API (FastAPI router).

All endpoints require authentication (same ownership/security model as Mission 1–2).
Read/search endpoints never mutate external services; ingestion performs incremental,
cached metadata harvests and reports every source's honest operational status.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models import User
from app.science.catalog import get_source, list_sources
from app.science.health import all_health
from app.science.ingest import run_ingestion
from app.science.kg import crop_subgraph, graph_summary, sync_graph
from app.science.models import ScienceRecord
from app.science.retrieval import science_status, search_science

router = APIRouter(tags=["Scientific Intelligence — Axis 3"])


@router.get("/science/status")
def science_system_status(db: Session = Depends(get_db),
                          current_user: User = Depends(get_current_user)):
    return science_status(db)


@router.get("/science/sources")
def science_sources(domain: Optional[str] = Query(None),
                    db: Session = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    descriptors = list_sources(domain=domain)
    health = all_health()
    for entry in descriptors:
        entry["health"] = health.get(entry["source_id"], {})
        entry["operational_status"] = entry["health"].get("last_status", "UNKNOWN")
    return {"domain": domain, "sources": descriptors, "count": len(descriptors)}


@router.get("/science/sources/{source_id}")
def science_source_detail(source_id: str,
                          db: Session = Depends(get_db),
                          current_user: User = Depends(get_current_user)):
    descriptor = get_source(source_id)
    if descriptor is None:
        raise HTTPException(status_code=404, detail="Unknown science source id.")
    from app.science.connectors import get_connector
    connector_health = get_connector(source_id).health()
    return {"descriptor": descriptor.to_dict(), "health": connector_health}


@router.post("/science/ingest")
def science_ingest(payload: Dict[str, Any] = Body(default={}),
                   db: Session = Depends(get_db),
                   current_user: User = Depends(get_current_user)):
    source_ids = payload.get("source_ids")
    if source_ids is not None and not isinstance(source_ids, list):
        raise HTTPException(status_code=400, detail="source_ids must be a list of source ids.")
    max_per_query = int(payload.get("max_per_query", 5))
    max_per_query = min(max(max_per_query, 1), 20)
    live = bool(payload.get("live", True))
    report = run_ingestion(
        db,
        source_ids=source_ids,
        queries=payload.get("queries"),
        max_per_query=max_per_query,
        live=live,
    )
    # Refresh derived graph after a successful sweep.
    try:
        report["graph"] = sync_graph(db)
    except Exception as exc:  # pragma: no cover - graph rebuild must not fail ingestion
        report["graph"] = {"error": f"{type(exc).__name__}: {exc}"}
    return report


@router.get("/science/search")
def science_search(
    q: str = Query("", max_length=200),
    record_type: Optional[str] = Query(None, pattern="^(publication|dataset)$"),
    sources: Optional[str] = Query(None, description="Comma-separated source ids."),
    allow_live: bool = Query(True),
    top_k: int = Query(8, ge=1, le=20),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    query = q.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Query parameter 'q' must not be empty.")
    source_list = [s.strip() for s in sources.split(",") if s.strip()] if sources else None
    return search_science(
        query, db=db, top_k=top_k, record_type=record_type,
        sources=source_list, allow_live=allow_live,
    )


@router.get("/science/records/{record_id}")
def science_record_detail(record_id: str,
                          db: Session = Depends(get_db),
                          current_user: User = Depends(get_current_user)):
    row = db.query(ScienceRecord).filter(ScienceRecord.id == record_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Scientific record not found.")
    return row.payload_json


@router.get("/science/graph/summary")
def science_graph_summary(db: Session = Depends(get_db),
                          current_user: User = Depends(get_current_user)):
    return graph_summary(db)


@router.post("/science/graph/sync")
def science_graph_sync(db: Session = Depends(get_db),
                       current_user: User = Depends(get_current_user)):
    return sync_graph(db)


@router.get("/science/graph/crops/{plant_id}")
def science_crop_graph(plant_id: str,
                       db: Session = Depends(get_db),
                       current_user: User = Depends(get_current_user)):
    result = crop_subgraph(db, plant_id)
    if not result.get("found"):
        raise HTTPException(status_code=404, detail="Crop not found.")
    return result
