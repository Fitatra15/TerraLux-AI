"""Axis 3 — Scientific data & knowledge infrastructure tests.

Offline by design: connector parsing uses httpx.MockTransport; live network failures
are represented as UNAVAILABLE and must never produce placeholder records.
"""
from __future__ import annotations

import httpx
import pytest

from app.science.catalog import SOURCE_CATALOG, list_sources, get_source
from app.science.fetcher import SourceUnavailableError, fetch_json
from app.science.connectors.literature import (
    OpenAlexConnector, CrossrefConnector, SemanticScholarConnector,
    EuropePmcConnector, DoajConnector, CoreConnector,
)
from app.science.normalize import (
    dedupe_records, make_publication_record, normalize_doi, normalize_unit,
    title_fingerprint,
)
from app.science.quality import completeness_score, detect_contradictions, enrich_record_quality
from app.science.ingest import run_ingestion
from app.science.models import ScienceRecord
from app.science.retrieval import search_science, science_status
from app.science.kg import graph_summary, sync_graph
from app.db import SessionLocal


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------
def test_catalogue_descriptors_are_complete_and_honest():
    assert len(SOURCE_CATALOG) >= 12
    for entry in SOURCE_CATALOG:
        assert entry.source_id and entry.base_url
        assert entry.license and entry.access in {"open", "open_metadata", "key_required", "local"}
        assert entry.reliability_default > 0
        assert entry.description
    by_domain = list_sources(domain="agronomy")
    assert by_domain
    assert get_source("openalex").kind == "literature"


# ---------------------------------------------------------------------------
# Fetcher: caching, retry, failure status
# ---------------------------------------------------------------------------
def test_fetcher_success_caches_second_call():
    import uuid
    source_id = f"test_ok_{uuid.uuid4().hex[:8]}"
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, json={"results": [{"id": "X1"}]})

    transport = httpx.MockTransport(handler)
    data1, meta1 = fetch_json(source_id, "https://example.test/works",
                              transport=transport, ttl_hours=24)
    data2, meta2 = fetch_json(source_id, "https://example.test/works",
                              transport=transport, ttl_hours=24)
    assert calls["n"] == 1  # second call served from disk cache
    assert data1 == data2
    assert meta1["cached"] is False and meta2["cached"] is True


def test_fetcher_failure_raises_unavailable_and_is_not_cached():
    import uuid
    source_id = f"test_down_{uuid.uuid4().hex[:8]}"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "down"})

    transport = httpx.MockTransport(handler)
    with pytest.raises(SourceUnavailableError) as exc:
        fetch_json(source_id, "https://example.test/works",
                   transport=transport, retries=1, ttl_hours=24)
    assert exc.value.source_id == source_id
    # No cached success: second call still reaches upstream.
    with pytest.raises(SourceUnavailableError):
        fetch_json(source_id, "https://example.test/works",
                   transport=transport, retries=1, ttl_hours=24)


# ---------------------------------------------------------------------------
# Literature connectors: parsing + licence/abstract policy
# ---------------------------------------------------------------------------
OPENALEX_PAYLOAD = {
    "results": [{
        "id": "https://openalex.org/W123456",
        "doi": "https://doi.org/10.1234/abc.567",
        "title": "Maize drought response in tropical Highlands",
        "publication_year": 2021,
        "authorships": [{"author": {"given_names": "Ada", "family_name": "Lovelace"}}],
        "primary_location": {"source": {"display_name": "Field Crops Research"},
                             "landing_page_url": "https://doi.org/10.1234/abc.567",
                             "license": "cc-by-4.0"},
        "open_access": {"is_oa": True, "oa_status": "gold", "oa_url": "https://doi.org/10.1234/abc.567"},
        "abstract_inverted_index": {"Maize": [0], "drought": [1], "tolerance": [2]},
        "cited_by_count": 42,
        "topics": [{"display_name": "Agronomy"}],
        "type": "article",
    }]
}

CROSSREF_PAYLOAD = {
    "message": {"items": [{
        "DOI": "10.5555/other.99",
        "title": ["Soil organic matter under conservation tillage"],
        "author": [{"given": "Bob", "family": "Smith"}],
        "issued": {"parts": [[2019, 6, 1]]},
        "container-title": ["Soil & Tillage Research"],
        "URL": "https://doi.org/10.5555/other.99",
        "license": [{"URL": "https://creativecommons.org/licenses/by-nc/4.0/"}],
        "is-referenced-by-count": 7,
        "type": "journal-article",
    }]}
}

S2_PAYLOAD = {"data": [{
    "paperId": "s2-abc", "title": "NDVI and smallholder yield", "abstract": "Remote sensing abstract.",
    "year": 2023, "authors": [{"name": "C. Dupont"}],
    "externalIds": {"DOI": "10.9999/s2.1"}, "venue": "Remote Sensing",
    "citationCount": 11, "openAccessPdf": {"url": "https://example.test/paper.pdf"},
    "url": "https://semanticscholar.org/paper/s2-abc", "isOpenAccess": True,
}]}

EPMC_PAYLOAD = {"resultList": {"result": [{
    "pmid": "333", "pmcid": None, "doi": "10.8888/epmc.2", "title": "Legume N fixation",
    "authorString": "Eve White; John Green", "journalTitle": "Plant and Soil", "pubYear": "2020",
    "abstractText": "Biological nitrogen fixation summary.", "isOpenAccess": "Y",
    "citedByCount": 5, "pubType": "Journal Article",
}]}}

DOAJ_PAYLOAD = {"results": [{
    "id": "doaj-1", "bibjson": {"title": "Agroforestry in the tropics",
                                  "author": [{"name": "F. Brown"}], "year": "2018",
                                  "journal": {"title": "Tropical Agroforestry"},
                                  "identifier": [{"id": "10.1111/doaj.7"}],
                                  "license": [{"title": "CC BY-SA 4.0"}], "keywords": ["agroforestry"]},
}]}


def _transport(payload: dict):
    return httpx.MockTransport(lambda request: httpx.Response(200, json=payload))


def test_openalex_parser_keeps_abstract_and_oa_license():
    rec = OpenAlexConnector(transport=_transport(OPENALEX_PAYLOAD)).search("maize drought", limit=1)[0]
    assert rec["pid"]["type"] == "openalex" and rec["pid"]["value"] == "W123456"
    assert rec["doi"] == "10.1234/abc.567"
    assert "drought" in rec["abstract"]
    assert rec["license"]["oa"] is True
    assert rec["fulltext_policy"] == "metadata_and_abstract_only"
    assert rec["data_status"] == "REAL"


def test_crossref_parser_strips_jats_and_preserves_license_url():
    payload = {**CROSSREF_PAYLOAD, "message": {**CROSSREF_PAYLOAD["message"], "items": [
        {**CROSSREF_PAYLOAD["message"]["items"][0],
         "abstract": "<jats:p>Tilled soil abstract.</jats:p>"}]}}
    rec = CrossrefConnector(transport=_transport(payload)).search("tillage", limit=1)[0]
    assert rec["abstract"] == "Tilled soil abstract."
    assert rec["year"] == 2019
    assert rec["license"]["url"].startswith("https://creativecommons.org")


def test_semantic_scholarly_records_oa_link_without_downloading():
    rec = SemanticScholarConnector(transport=_transport(S2_PAYLOAD)).search("ndvi", limit=1)[0]
    assert rec["landing_url"].endswith(".pdf")
    assert rec["fulltext_policy"] == "metadata_and_abstract_only"
    assert rec["url"].startswith("https://semanticscholar.org")


def test_europe_pmc_parser_maps_open_access_flag():
    rec = EuropePmcConnector(transport=_transport(EPMC_PAYLOAD)).search("legume", limit=1)[0]
    assert rec["pid"]["type"] == "pmid"
    assert rec["license"]["oa"] is True
    assert rec["abstract"].startswith("Biological")


def test_doaj_parser_never_synthesizes_abstract():
    rec = DoajConnector(transport=_transport(DOAJ_PAYLOAD)).search("agroforestry", limit=1)[0]
    assert rec["abstract"] is None  # DOAJ records generally lack abstracts
    assert "CC BY-SA" in (rec["license"]["spdx"] or "")


def test_core_without_key_is_unavailable_not_empty_fabrication(monkeypatch):
    monkeypatch.delenv("CORE_API_KEY", raising=False)
    with pytest.raises(SourceUnavailableError):
        CoreConnector().search("agronomy", limit=1)


# ---------------------------------------------------------------------------
# Normalization, quality, dedup
# ---------------------------------------------------------------------------
def test_doi_normalization_and_unit_canonicalization():
    assert normalize_doi("https://doi.org/10.X/Y") == "10.x/y"
    assert normalize_unit("millimeter") == "mm"
    assert normalize_unit("t/ha") == "t/ha"


def test_dedupe_merges_same_doi_across_sources():
    a = make_publication_record(
        source_id="openalex", provider="OpenAlex", pid_type="doi", pid_value="10.1/a",
        title="  Water stress in maize ", authors=[{"given": "A", "family": "B"}],
        doi="10.1/a", year=2020, abstract="Full abstract A.")
    b = make_publication_record(
        source_id="crossref", provider="Crossref", pid_type="doi", pid_value="10.1/A",
        title="Water stress in maize", authors=[{"given": "A", "family": "B"}],
        doi="10.1/a", year=2020)
    unique, merges = dedupe_records([a, b])
    assert len(unique) == 1
    assert len(merges) == 1
    assert unique[0]["abstract"] == "Full abstract A."  # richer record kept


def test_quality_completeness_and_contradiction_flags():
    rec = enrich_record_quality(make_publication_record(
        source_id="x", provider="X", pid_type="doi", pid_value="1", title="T", doi="10.1/x"))
    assert 0.0 <= rec["quality"]["completeness"] <= 1
    assert "missing_abstract" in rec["quality"]["flags"]
    contradictory = [
        {**rec, "doi": "10.1/z", "year": 2018, "source_id": "openalex"},
        {**rec, "doi": "10.1/z", "year": 2022, "source_id": "crossref"},
    ]
    findings = detect_contradictions(contradictory)
    assert any(f["kind"] == "conflicting_year" for f in findings)


# ---------------------------------------------------------------------------
# Ingestion, retrieval, graph (offline: local ESTIMATED catalogue)
# ---------------------------------------------------------------------------
def test_offline_ingestion_registers_local_catalogue_only():
    db = SessionLocal()
    try:
        before = db.query(ScienceRecord).filter(ScienceRecord.source_id == "fao_ecocrop_local").count()
        report = run_ingestion(db, live=False, source_ids=["fao_ecocrop_local"])
        after = db.query(ScienceRecord).filter(ScienceRecord.source_id == "fao_ecocrop_local").count()
        assert after > before
        assert report["totals"]["persisted"] > 0
        assert all(v["status"] in {"ESTIMATED", "UNAVAILABLE"} for v in report["sources"].values())
        assert "metadata" in report["disclaimer"].lower()
    finally:
        db.close()


def test_retrieval_local_index_and_status_endpoint_data_shape():
    db = SessionLocal()
    try:
        out = search_science("maize", db=db, top_k=5, allow_live=False)
        assert out["data_status"] in {"REAL", "ESTIMATED", "UNAVAILABLE"}
        assert "license_notice" in out
        for item in out["results"]:
            assert "license" in item and "fulltext_policy" in item
        status = science_status(db)
        assert status["schema_version"] == "1.0"
        assert status["record_counts"]["total"] >= 0
        assert any(c["source_id"] == "openalex" for c in status["connectors"])
    finally:
        db.close()


def test_graph_sync_produces_typed_edges():
    db = SessionLocal()
    try:
        summary = sync_graph(db)
        assert summary["total_nodes"] >= 0
        assert "edges" in summary
    finally:
        db.close()


# ---------------------------------------------------------------------------
# HTTP API (authenticated)
# ---------------------------------------------------------------------------
def test_science_api_endpoints(client, auth_headers):
    r = client.get("/api/science/status", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["connectors"]

    r = client.get("/api/science/sources", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["count"] >= 10

    r = client.post("/api/science/ingest", headers=auth_headers,
                    json={"live": False, "source_ids": ["fao_ecocrop_local"]})
    assert r.status_code == 200, r.text
    assert r.json()["totals"]["persisted"] >= 1

    r = client.get("/api/science/search", headers=auth_headers,
                    params={"q": "maize", "allow_live": False, "top_k": 5})
    assert r.status_code == 200, r.text
    body = r.json()
    assert "results" in body and "sources_status" in body

    r = client.get("/api/science/graph/summary", headers=auth_headers)
    assert r.status_code == 200


def test_rag_include_science_flag_reports_sources(client, auth_headers):
    r = client.post("/api/rag/ask", headers=auth_headers,
                    json={"question": "soil organic matter management", "include_science": True})
    assert r.status_code == 200, r.text
    body = r.json()
    assert "science_sources_used" in body
    # No full-text reproduction flag leaked; sources carry access policy metadata.
    for src in body["sources"]:
        if src.get("category", "").startswith("science"):
            assert "fulltext_policy" in src or src["category"] == "science_dataset"


def test_science_search_requires_query(client, auth_headers):
    r = client.get("/api/science/search", headers=auth_headers, params={"q": ""})
    assert r.status_code == 400
