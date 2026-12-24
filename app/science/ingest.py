"""Axis 3 — Incremental ingestion pipeline.

Discipline:
- Seed queries are ordinary scientific search terms; harvested payloads come only
  from successful upstream responses (REAL) or the local curated mirror (ESTIMATED).
- Failed/unconfigured connectors produce an UNAVAILABLE entry in the run report;
  no placeholder record is persisted.
- Persistence is additive: upsert by (fingerprint, source_id); duplicates are merged
  at retrieval time; destructive deletes are never performed here.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.science import health as health_mod
from app.science.catalog import SOURCE_CATALOG, get_source
from app.science.connectors import get_connector
from app.science.fetcher import SourceUnavailableError
from app.science.models import ScienceRecord
from app.science.normalize import dedupe_records
from app.science.quality import enrich_record_quality

logger = logging.getLogger("terralux.science.ingest")

# Curated agronomic/scientific seed queries (keywords only; no results asserted).
SEED_QUERIES: Dict[str, List[str]] = {
    "openalex": [
        "maize drought tolerance tropical",
        "soil organic matter management smallholder farms",
        "crop evapotranspiration FAO water requirement",
        "cover crop rotation soil fertility",
        "cassava mosaic disease management",
        "agroforestry yield tropical Highlands",
    ],
    "crossref": [
        "plant disease forecasting weather temperature humidity",
        "minimum tillage soil erosion tropics",
        "rice irrigation water saving practice",
    ],
    "semantic_scholar": [
        "remote sensing NDVI crop yield estimation",
        "farming system adaptation climate change smallholder",
    ],
    "europe_pmc": [
        "food security maize yield Sub-Saharan Africa",
        "legume nitrogen fixation soil nitrogen",
    ],
    "core_ac_uk": ["agronomy smallholder adaptation"],
    "doaj": ["agroforestry tropical agriculture"],
    "gbif": ["Oryza sativa", "Zea mays", "Theobroma cacao", "Manihot esculenta"],
    "world_bank_wdi": [],  # indicator descriptors queried via fixed codes
}

LITERATURE_SOURCES = ["openalex", "crossref", "semantic_scholar", "europe_pmc", "core_ac_uk", "doaj"]
DATASET_SOURCES = ["gbif", "world_bank_wdi", "fao_ecocrop_local"]


def _upsert(db: Session, record: Dict[str, Any]) -> str:
    existing = (
        db.query(ScienceRecord)
        .filter(ScienceRecord.fingerprint == record["fingerprint"],
                ScienceRecord.source_id == record["source_id"])
        .first()
    )
    if existing is not None:
        existing.payload_json = record
        existing.title = record.get("title")
        existing.data_status = record.get("data_status", "UNAVAILABLE")
        existing.fetched_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()
        return existing.id
    row = ScienceRecord(
        record_type=record.get("record_type", "publication"),
        source_id=record["source_id"],
        provider=record.get("provider"),
        pid_type=(record.get("pid") or {}).get("type"),
        pid_value=(record.get("pid") or {}).get("value"),
        doi=record.get("doi"),
        title=record.get("title") or "Untitled record",
        year=record.get("year"),
        venue=record.get("venue"),
        abstract=record.get("abstract"),
        url=record.get("url"),
        license_json=record.get("license"),
        topics_json=record.get("topics"),
        citation_count=record.get("citation_count"),
        publication_type=record.get("publication_type"),
        geospatial_json=record.get("geospatial"),
        temporal_json=record.get("temporal"),
        units_json=record.get("units"),
        fingerprint=record["fingerprint"],
        completeness=(record.get("quality") or {}).get("completeness"),
        quality_flags_json=(record.get("quality") or {}).get("flags"),
        data_status=record.get("data_status", "UNAVAILABLE"),
        fetched_at=datetime.now(timezone.utc).replace(tzinfo=None),
        payload_json=record,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row.id


def run_ingestion(
    db: Session,
    *,
    source_ids: Optional[List[str]] = None,
    queries: Optional[Dict[str, List[str]]] = None,
    max_per_query: int = 5,
    live: bool = True,
    transport: Optional[Any] = None,
    persist: bool = True,
) -> Dict[str, Any]:
    """Run one incremental ingestion sweep and return an English run report.

    ``live=False`` skips network connectors and only registers the local ESTIMATED
    catalogue; ``persist=False`` computes the report without writing rows (tests).
    """
    selected = source_ids or (LITERATURE_SOURCES + DATASET_SOURCES)
    query_map = queries or SEED_QUERIES
    report: Dict[str, Any] = {
        "run_at": datetime.now(timezone.utc).isoformat(),
        "live_network_calls": live,
        "sources": {},
        "totals": {"queried": 0, "harvested": 0, "persisted": 0, "duplicates_merged": 0, "failed_sources": 0},
        "disclaimer": (
            "Metadata and abstracts only. Full text remains governed by publisher licences. "
            "UNAVAILABLE entries denote unreachable/unconfigured sources; no values were fabricated."
        ),
    }
    harvested: List[Dict[str, Any]] = []

    for source_id in selected:
        descriptor = get_source(source_id)
        if descriptor is None:
            report["sources"][source_id] = {"status": "UNAVAILABLE", "reason": "Unknown catalogue entry."}
            report["totals"]["failed_sources"] += 1
            continue
        entry: Dict[str, Any] = {
            "status": "UNAVAILABLE",
            "kind": descriptor.kind,
            "reliability": health_mod.get_health(source_id, descriptor.reliability_default).get("reliability"),
            "queried": 0, "harvested": 0, "reason": None,
        }
        try:
            connector = get_connector(source_id, transport=transport)
            if source_id == "fao_ecocrop_local":
                records = connector.search("", db=db, limit=200)
                entry["queried"] += 1
                entry["status"] = "ESTIMATED"
            elif not live:
                entry["status"] = "UNAVAILABLE"
                entry["reason"] = "Network disabled in offline mode."
                records = []
            elif source_id in LITERATURE_SOURCES:
                records = []
                for q in query_map.get(source_id, []):
                    entry["queried"] += 1
                    report["totals"]["queried"] += 1
                    try:
                        records.extend(connector.search(q, limit=max_per_query))
                    except SourceUnavailableError as exc:
                        entry["reason"] = exc.reason
                        break
                    except Exception as exc:  # defensive: never fail the whole sweep
                        entry["reason"] = f"{type(exc).__name__}: {exc}"
                        logger.warning("Connector %s failed: %s", source_id, exc)
                        break
                entry["status"] = "REAL" if records else "UNAVAILABLE"
            else:  # dataset connectors with fixed seeds
                records = []
                if source_id == "gbif":
                    for name in query_map.get("gbif", []):
                        entry["queried"] += 1
                        try:
                            records.extend(connector.search(name, limit=2))
                        except SourceUnavailableError as exc:
                            entry["reason"] = exc.reason
                            break
                elif source_id == "world_bank_wdi":
                    entry["queried"] += 1
                    records = connector.search("macro indicators", limit=4)
                entry["status"] = "REAL" if records else "UNAVAILABLE"
            entry["harvested"] = len(records)
            harvested.extend(records)
            if entry["status"] == "UNAVAILABLE" and not entry["reason"]:
                entry["reason"] = "No records returned."
        except Exception as exc:  # pragma: no cover - defensive
            entry["status"] = "UNAVAILABLE"
            entry["reason"] = f"{type(exc).__name__}: {exc}"
            logger.exception("Ingestion setup failed for %s", source_id)

        if entry["status"] == "UNAVAILABLE":
            report["totals"]["failed_sources"] += 1
        report["sources"][source_id] = entry

    enriched = [enrich_record_quality(r) for r in harvested]
    unique, merges = dedupe_records(enriched)
    report["totals"]["harvested"] = len(enriched)
    report["totals"]["duplicates_merged"] = len(merges)

    persisted_ids: List[str] = []
    if persist:
        for rec in unique:
            persisted_ids.append(_upsert(db, rec))
    report["totals"]["persisted"] = len(persisted_ids)

    status_totals: Dict[str, int] = {}
    for rec in unique:
        status_totals[rec.get("data_status", "UNAVAILABLE")] = (
            status_totals.get(rec.get("data_status", "UNAVAILABLE"), 0) + 1
        )
    report["record_status_totals"] = status_totals
    report["dedupe"] = {"unique": len(unique), "merged": len(merges)}
    return report
