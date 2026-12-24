"""Axis 3 — Data quality, uncertainty, contradiction and bias signals.

Pure functions over canonical records. Nothing here "corrects" upstream data;
it attaches transparent signals that the retrieval layer and UI display.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Tuple

_COMPLETENESS_FIELDS = [
    "title", "year", "venue", "doi", "abstract", "authors",
    "license.spdx", "url", "topics", "citation_count",
]


def completeness_score(record: Dict[str, Any]) -> float:
    present = 0
    for field in _COMPLETENESS_FIELDS:
        if field == "license.spdx":
            value = (record.get("license") or {}).get("spdx")
        elif field == "authors":
            value = record.get("authors")
        else:
            value = record.get(field)
        if value not in (None, [], ""):
            present += 1
    return round(present / len(_COMPLETENESS_FIELDS), 3)


def quality_flags(record: Dict[str, Any]) -> List[str]:
    flags: List[str] = []
    license_block = record.get("license") or {}
    if not record.get("abstract"):
        flags.append("missing_abstract")
    if not license_block.get("spdx") and license_block.get("access_status") != "open":
        flags.append("unknown_license")
    if license_block.get("access_status") == "closed":
        flags.append("paywalled_metadata_only")
    if record.get("data_status") == "ESTIMATED":
        flags.append("curated_or_model_based")
    year = record.get("year")
    if isinstance(year, int) and year < 1990:
        flags.append("older_than_1990_verify_current_practice")
    if not (record.get("topics") or []):
        flags.append("no_topic_tags")
    if record.get("citation_count") is None:
        flags.append("citation_count_unreported")
    return flags


def uncertainty_note(record: Dict[str, Any]) -> str:
    status = record.get("data_status", "UNAVAILABLE")
    if status == "REAL":
        base = "Publisher/index metadata as supplied; peer-review status was not re-evaluated by TerraLux."
    elif status == "ESTIMATED":
        base = "Curated reference value; verify against primary sources before decisions."
    else:
        base = "Source currently unavailable; no value was inferred."
    if not record.get("abstract"):
        base += " Abstract absent: title/venue metadata only."
    if (record.get("license") or {}).get("access_status") == "closed":
        base += " Full text paywalled; conclusions cannot be checked here."
    return base


def detect_contradictions(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Flag same-DOI / same-title records whose year or venue disagree across sources."""
    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for rec in records:
        key = rec.get("doi") or rec.get("fingerprint")
        if key:
            groups[key].append(rec)
    findings: List[Dict[str, Any]] = []
    for key, group in groups.items():
        years = {r.get("year") for r in group if r.get("year")}
        venues = {(r.get("venue") or "").lower() for r in group if r.get("venue")}
        if len(years) > 1:
            findings.append({
                "key": key, "kind": "conflicting_year",
                "values": sorted(y for y in years if y),
                "sources": [r.get("source_id") for r in group],
            })
        if len(venues) > 1:
            findings.append({
                "key": key, "kind": "conflicting_venue",
                "values": sorted(v for v in venues if v),
                "sources": [r.get("source_id") for r in group],
            })
    return findings


def bias_coverage_signals(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Coverage-gap signals: geographic, temporal and single-source concentration."""
    sources: Dict[str, int] = defaultdict(int)
    years: List[int] = []
    countries: Dict[str, int] = defaultdict(int)
    for rec in records:
        sources[rec.get("source_id", "unknown")] += 1
        if isinstance(rec.get("year"), int):
            years.append(rec["year"])
        for c in (rec.get("geospatial") or {}).get("countries", []) or []:
            countries[c] += 1
    single_source = [s for s, n in sources.items() if n == max(sources.values()) and len(sources) > 1]
    year_span = (min(years), max(years)) if years else None
    return {
        "record_count": len(records),
        "source_distribution": dict(sources),
        "dominant_sources": sorted(sources.items(), key=lambda kv: kv[1], reverse=True)[:3],
        "year_span": year_span,
        "country_coverage": dict(countries),
        "warnings": [
            "Results dominated by a single index; cross-check another literature source before citing.",
        ] if len(sources) == 1 and records else [],
        "coverage_gaps": [
            "No explicit geographic coverage recorded for most records; regional relevance must be checked manually.",
        ] if not countries else [],
    }


def enrich_record_quality(record: Dict[str, Any]) -> Dict[str, Any]:
    record = dict(record)
    record["quality"] = {
        "completeness": completeness_score(record),
        "flags": quality_flags(record),
        "uncertainty_note": uncertainty_note(record),
    }
    return record
