"""Axis 3 — Canonical normalization, deduplication and unit handling.

All scientific records (publications and datasets) share one canonical schema so
connectors, the knowledge graph and the RAG layer can reason over them uniformly.
No connector may emit a record outside this schema.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Dict, List, Optional, Tuple

# Canonical physical/economic units used across TerraLux scientific modules.
CANONICAL_UNITS: Dict[str, str] = {
    "mm": "mm", "millimetre": "mm", "millimeter": "mm", "millimetres": "mm", "millimeters": "mm",
    "cm": "cm", "centimetre": "cm", "centimeter": "cm",
    "m": "m", "metre": "m", "meter": "m",
    "°c": "°C", "celsius": "°C", "deg c": "°C",
    "t/ha": "t/ha", "tonnes per hectare": "t/ha", "tons per hectare": "t/ha",
    "kg/ha": "kg/ha", "kilogram per hectare": "kg/ha",
    "g/kg": "g/kg", "gram per kilogram": "g/kg",
    "%": "%", "percent": "%", "percentage": "%",
    "eur/t": "EUR/t", "eur per tonne": "EUR/t",
    "mm/month": "mm/month",
}

_FULLTEXT_POLICY = "metadata_and_abstract_only"


def normalize_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text or None


def normalize_doi(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    text = str(raw).strip().lower()
    text = text.replace("https://doi.org/", "").replace("http://dx.doi.org/", "")
    text = text.strip()
    return text or None


def normalize_title(title: Any) -> Optional[str]:
    text = normalize_text(title)
    if not text:
        return None
    # Drop trailing publisher punctuation and collapse repeated whitespace.
    return text.rstrip(". ")


def title_fingerprint(title: Optional[str]) -> str:
    """Stable near-duplicate key for titles (case/punctuation insensitive)."""
    text = re.sub(r"[^a-z0-9 ]", " ", (title or "").lower())
    tokens = [t for t in text.split() if len(t) > 2]
    joined = " ".join(sorted(tokens))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:16]


def normalize_unit(label: Any) -> Optional[str]:
    if not label:
        return None
    key = str(label).strip().lower()
    return CANONICAL_UNITS.get(key) or CANONICAL_UNITS.get(re.sub(r"\s+", " ", key))


def _authors(raw: Any) -> Tuple[List[Dict[str, str]], int]:
    people: List[Dict[str, str]] = []
    if not raw:
        return people, 0
    if isinstance(raw, list):
        for item in raw[:8]:
            if isinstance(item, dict):
                given = normalize_text(item.get("given") or item.get("firstName"))
                family = normalize_text(item.get("family") or item.get("lastName"))
                name = normalize_text(item.get("name"))
                if family or given:
                    people.append({"given": given or "", "family": family or ""})
                elif name:
                    people.append({"given": "", "family": name})
            elif isinstance(item, str) and item.strip():
                people.append({"given": "", "family": item.strip()})
    return people, len(raw) if isinstance(raw, list) else len(people)


def _license_block(raw: Any, *, oa_flag: Optional[bool], default_access: str) -> Dict[str, Any]:
    spdx: Optional[str] = None
    url: Optional[str] = None
    if isinstance(raw, dict):
        spdx = normalize_text(raw.get("spdx") or raw.get("license"))
        url = normalize_text(raw.get("url"))
    elif isinstance(raw, str):
        spdx = normalize_text(raw)
    access = default_access
    if oa_flag is True:
        access = "open"
    elif oa_flag is False:
        access = "closed"
    return {"spdx": spdx, "url": url, "access_status": access, "oa": oa_flag}


def make_publication_record(
    *,
    source_id: str,
    provider: str,
    pid_type: str,
    pid_value: str,
    title: Optional[str],
    authors: Any = None,
    year: Optional[int] = None,
    venue: Optional[str] = None,
    doi: Optional[str] = None,
    url: Optional[str] = None,
    landing_url: Optional[str] = None,
    abstract: Optional[str] = None,
    license_raw: Any = None,
    oa_flag: Optional[bool] = None,
    topics: Optional[List[str]] = None,
    citation_count: Optional[int] = None,
    publication_type: Optional[str] = None,
    geospatial: Optional[Dict[str, Any]] = None,
    temporal: Optional[Dict[str, Any]] = None,
    data_status: str = "REAL",
    fetched_at: Optional[str] = None,
    reliability: float = 0.5,
) -> Dict[str, Any]:
    people, author_count = _authors(authors)
    clean_title = normalize_title(title)
    doi_norm = normalize_doi(doi)
    fingerprint = hashlib.sha256(
        (doi_norm or title_fingerprint(clean_title) + "|" + pid_type + ":" + str(pid_value)).encode()
    ).hexdigest()[:20]
    return {
        "record_type": "publication",
        "source_id": source_id,
        "provider": provider,
        "pid": {"type": pid_type, "value": str(pid_value)},
        "title": clean_title,
        "authors": people,
        "author_count": author_count,
        "year": year if isinstance(year, int) else None,
        "venue": normalize_text(venue),
        "doi": doi_norm,
        "url": normalize_text(url),
        "landing_url": normalize_text(landing_url or url),
        "abstract": normalize_text(abstract),
        "license": _license_block(license_raw, oa_flag=oa_flag, default_access="unknown"),
        "fulltext_policy": _FULLTEXT_POLICY,
        "topics": [normalize_text(t) for t in (topics or []) if normalize_text(t)],
        "citation_count": citation_count if isinstance(citation_count, int) else None,
        "publication_type": normalize_text(publication_type),
        "geospatial": geospatial or {"bbox": None, "countries": [], "coverage_note": None},
        "temporal": temporal or {"start_year": year, "end_year": year, "period_note": None},
        "units": [],
        "data_status": data_status,
        "fetched_at": fetched_at,
        "language": "en",
        "fingerprint": fingerprint,
        "provenance": {
            "source": provider,
            "method": f"{source_id}_metadata_abstract_harvest",
            "reliability": reliability,
            "fulltext_policy": _FULLTEXT_POLICY,
            "license_note": "Abstracts/metadata only; publisher full text governed by the record licence.",
        },
    }


def make_dataset_record(
    *,
    source_id: str,
    provider: str,
    dataset_id: str,
    title: str,
    summary: Optional[str] = None,
    topics: Optional[List[str]] = None,
    geospatial: Optional[Dict[str, Any]] = None,
    temporal: Optional[Dict[str, Any]] = None,
    units: Optional[List[str]] = None,
    url: Optional[str] = None,
    license_raw: Any = None,
    data_status: str = "ESTIMATED",
    fetched_at: Optional[str] = None,
    reliability: float = 0.5,
    method: str = "catalogue_registration",
) -> Dict[str, Any]:
    fingerprint = hashlib.sha256(f"dataset|{source_id}|{dataset_id}".encode()).hexdigest()[:20]
    return {
        "record_type": "dataset",
        "source_id": source_id,
        "provider": provider,
        "pid": {"type": "local-id", "value": dataset_id},
        "title": normalize_title(title),
        "authors": [],
        "author_count": 0,
        "year": None,
        "venue": None,
        "doi": None,
        "url": normalize_text(url),
        "landing_url": normalize_text(url),
        "abstract": normalize_text(summary),
        "license": _license_block(license_raw, oa_flag=None, default_access="open" if data_status == "REAL" else "unknown"),
        "fulltext_policy": "descriptor_only",
        "topics": [normalize_text(t) for t in (topics or []) if normalize_text(t)],
        "citation_count": None,
        "publication_type": "dataset",
        "geospatial": geospatial or {"bbox": None, "countries": [], "coverage_note": None},
        "temporal": temporal or {"start_year": None, "end_year": None, "period_note": None},
        "units": [u for u in (units or []) if u],
        "data_status": data_status,
        "fetched_at": fetched_at,
        "language": "en",
        "fingerprint": fingerprint,
        "provenance": {
            "source": provider,
            "method": method,
            "reliability": reliability,
            "license_note": "Dataset descriptor; values are consumed through the documented connector.",
        },
    }


def dedupe_records(records: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Merge near-duplicates by DOI or title fingerprint; keep the richest record.

    Returns ``(unique_records, merges)``. Merged records keep ``also_seen_in`` source list.
    """
    best: Dict[str, Dict[str, Any]] = {}
    merges: List[Dict[str, Any]] = []
    for rec in records:
        key = rec.get("doi") or rec.get("fingerprint")
        if not key:
            continue
        existing = best.get(key)
        if existing is None:
            rec = dict(rec)
            rec.setdefault("also_seen_in", [])
            best[key] = rec
            continue
        # Richness: prefer abstract, DOI, more authors, newer year, live source.
        def score(r: Dict[str, Any]) -> int:
            return (
                int(bool(r.get("abstract")))
                + int(bool(r.get("doi")))
                + int(r.get("author_count") or 0)
                + int(r.get("year") or 0)
                + (1 if r.get("data_status") == "REAL" else 0)
            )
        if score(rec) > score(existing):
            merges.append({"kept": rec.get("fingerprint"), "merged_into": rec.get("fingerprint"),
                           "sources": [existing.get("source_id"), rec.get("source_id")]})
            rec = dict(rec)
            rec["also_seen_in"] = list({*(existing.get("also_seen_in") or []), existing.get("source_id")})
            best[key] = rec
        else:
            existing.setdefault("also_seen_in", [])
            if rec.get("source_id") not in existing["also_seen_in"]:
                existing["also_seen_in"].append(rec.get("source_id"))
            merges.append({"kept": existing.get("fingerprint"), "merged_into": existing.get("fingerprint"),
                           "sources": [existing.get("source_id"), rec.get("source_id")]})
    return list(best.values()), merges
