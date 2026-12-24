"""Axis 3 — Scientific literature connectors (legal metadata/abstract harvesting).

Policy enforced here:
- Store metadata and publisher-provided abstracts only.
- Never download or reproduce full text; record OA links and access status.
- Missing API key (CORE) => UNAVAILABLE; never fabricate results.
- Every record carries licence, access status, reliability and a honesty note.

Supported indexes: OpenAlex, Crossref, Semantic Scholar, Europe PMC, CORE (key), DOAJ.
"""
from __future__ import annotations

import logging
import os
import re
from typing import Any, Dict, List, Optional

from app.science.catalog import get_source
from app.science.connectors.base import BaseSourceConnector
from app.science.normalize import make_publication_record

logger = logging.getLogger("terralux.science.literature")

_JATS_TAG = re.compile(r"</?jats:[^>]+>")
_HTML_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def _clean_abstract(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    text = _JATS_TAG.sub(" ", str(raw))
    text = _HTML_TAG.sub(" ", text)
    text = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
    text = _WS.sub(" ", text).strip()
    return text or None


def _abstract_from_inverted_index(index: Optional[Dict[str, List[int]]]) -> Optional[str]:
    if not index:
        return None
    positions: Dict[int, str] = {}
    for token, positions_list in index.items():
        for pos in positions_list:
            positions[pos] = token
    if not positions:
        return None
    ordered = [positions[i] for i in sorted(positions)]
    return " ".join(ordered)


def _year_from_parts(parts: Any) -> Optional[int]:
    try:
        if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
            return int(parts[0][0])
        if isinstance(parts, list) and parts:
            return int(parts[0])
    except (TypeError, ValueError):
        return None
    return None


class OpenAlexConnector(BaseSourceConnector):
    source_id = "openalex"

    def search(self, query: str, *, limit: int = 10, **kwargs) -> List[Dict[str, Any]]:
        descriptor = get_source(self.source_id)
        mailto = os.getenv("SCIENCE_MAILTO", "terralux-science@example.org")
        params = {
            "search": query,
            "per-page": min(max(limit, 1), 25),
            "mailto": mailto,
            "select": "id,doi,title,display_name,publication_year,authorships,primary_location,open_access,abstract_inverted_index,cited_by_count,topics,type",
        }
        data, meta = self._get(descriptor.base_url, params=params)
        records: List[Dict[str, Any]] = []
        for item in (data or {}).get("results", [])[: limit]:
            oa = item.get("open_access") or {}
            loc = (item.get("primary_location") or {})
            source = (loc.get("source") or {})
            authors = [
                {"given": (a.get("author") or {}).get("given_names") or "",
                 "family": (a.get("author") or {}).get("family_name") or (a.get("author") or {}).get("display_name") or ""}
                for a in (item.get("authorships") or [])
            ]
            topics = [t.get("display_name") for t in (item.get("topics") or []) if t.get("display_name")]
            records.append(make_publication_record(
                source_id=self.source_id,
                provider="OpenAlex",
                pid_type="openalex",
                pid_value=str(item.get("id", "")).rstrip("/").split("/")[-1],
                title=item.get("title") or item.get("display_name"),
                authors=authors,
                year=item.get("publication_year"),
                venue=source.get("display_name"),
                doi=item.get("doi"),
                url=item.get("id"),
                landing_url=loc.get("landing_page_url") or oa.get("oa_url"),
                abstract=_abstract_from_inverted_index(item.get("abstract_inverted_index")),
                license_raw={"spdx": (loc.get("license") if isinstance(loc, dict) else None)},
                oa_flag=oa.get("is_oa"),
                topics=topics,
                citation_count=item.get("cited_by_count"),
                publication_type=item.get("type"),
                fetched_at=meta["fetched_at"],
                reliability=meta.get("reliability", 0.5),
            ))
        return records


class CrossrefConnector(BaseSourceConnector):
    source_id = "crossref"

    def search(self, query: str, *, limit: int = 10, **kwargs) -> List[Dict[str, Any]]:
        descriptor = get_source(self.source_id)
        mailto = os.getenv("SCIENCE_MAILTO", "terralux-science@example.org")
        params = {
            "query.bibliographic": query,
            "rows": min(max(limit, 1), 25),
            "mailto": mailto,
            "select": "DOI,title,author,issued,container-title,URL,abstract,license,is-referenced-by-count,type,published-print,published-online",
        }
        data, meta = self._get(descriptor.base_url, params=params)
        records: List[Dict[str, Any]] = []
        for item in (data or {}).get("message", {}).get("items", [])[: limit]:
            licenses = item.get("license") or []
            lic_url = licenses[0].get("URL") if licenses else None
            records.append(make_publication_record(
                source_id=self.source_id,
                provider="Crossref",
                pid_type="doi",
                pid_value=item.get("DOI") or item.get("URL") or "",
                title=(item.get("title") or [None])[0],
                authors=item.get("author"),
                year=_year_from_parts(item.get("issued", {}).get("parts")),
                venue=(item.get("container-title") or [None])[0],
                doi=item.get("DOI"),
                url=item.get("URL"),
                abstract=_clean_abstract(item.get("abstract")),
                license_raw={"url": lic_url},
                topics=[],
                citation_count=item.get("is-referenced-by-count"),
                publication_type=item.get("type"),
                fetched_at=meta["fetched_at"],
                reliability=meta.get("reliability", 0.5),
            ))
        return records


class SemanticScholarConnector(BaseSourceConnector):
    source_id = "semantic_scholar"

    def search(self, query: str, *, limit: int = 10, **kwargs) -> List[Dict[str, Any]]:
        descriptor = get_source(self.source_id)
        params = {
            "query": query,
            "limit": min(max(limit, 1), 20),
            "fields": "title,abstract,year,authors,externalIds,venue,publicationTypes,citationCount,openAccessPdf,url,isOpenAccess",
        }
        data, meta = self._get(descriptor.base_url, params=params)
        records: List[Dict[str, Any]] = []
        for item in (data or {}).get("data", [])[: limit]:
            ext = item.get("externalIds") or {}
            oa_pdf = (item.get("openAccessPdf") or {}).get("url")
            records.append(make_publication_record(
                source_id=self.source_id,
                provider="Semantic Scholar",
                pid_type="s2paper",
                pid_value=item.get("paperId") or ext.get("DOI") or "",
                title=item.get("title"),
                authors=[{"given": "", "family": a.get("name", "")} for a in (item.get("authors") or [])],
                year=item.get("year"),
                venue=item.get("venue"),
                doi=ext.get("DOI"),
                url=item.get("url"),
                landing_url=oa_pdf or item.get("url"),
                abstract=item.get("abstract"),
                license_raw=None,
                oa_flag=item.get("isOpenAccess"),
                topics=item.get("publicationTypes") or [],
                citation_count=item.get("citationCount"),
                publication_type=(item.get("publicationTypes") or [None])[0],
                fetched_at=meta["fetched_at"],
                reliability=meta.get("reliability", 0.5),
            ))
        return records


class EuropePmcConnector(BaseSourceConnector):
    source_id = "europe_pmc"

    def search(self, query: str, *, limit: int = 10, **kwargs) -> List[Dict[str, Any]]:
        descriptor = get_source(self.source_id)
        params = {
            "query": f'"{query}"',
            "format": "json",
            "pageSize": min(max(limit, 1), 25),
            "resultType": "core",
        }
        data, meta = self._get(descriptor.base_url, params=params)
        records: List[Dict[str, Any]] = []
        for item in (data or {}).get("resultList", {}).get("result", [])[: limit]:
            pid_type = "pmcid" if item.get("pmcid") else "pmid"
            pid_value = item.get("pmcid") or item.get("pmid") or ""
            urls = (item.get("fullTextUrlList") or {}).get("fullTextUrl", []) or []
            landing = next((u.get("url") for u in urls if u.get("documentStyle") == "html"), None)
            authors_raw = [a for a in str(item.get("authorString") or "").split(";") if a.strip()]
            records.append(make_publication_record(
                source_id=self.source_id,
                provider="Europe PMC",
                pid_type=pid_type,
                pid_value=pid_value,
                title=item.get("title"),
                authors=[{"given": "", "family": name.strip()} for name in authors_raw],
                year=int(item["pubYear"]) if str(item.get("pubYear", "")).isdigit() else None,
                venue=item.get("journalTitle"),
                doi=item.get("doi"),
                url=f"https://europepmc.org/article/{pid_type}/{pid_value}",
                landing_url=landing,
                abstract=item.get("abstractText"),
                license_raw=None,
                oa_flag=(item.get("isOpenAccess") == "Y"),
                topics=[item.get("pubType")] if item.get("pubType") else [],
                citation_count=item.get("citedByCount"),
                publication_type=item.get("pubType"),
                fetched_at=meta["fetched_at"],
                reliability=meta.get("reliability", 0.5),
            ))
        return records


class CoreConnector(BaseSourceConnector):
    source_id = "core_ac_uk"

    def evaluate_configuration(self) -> tuple[bool, Optional[str]]:
        token = os.getenv("CORE_API_KEY")
        return bool(token), None if token else "CORE_API_KEY is not configured; CORE search stays UNAVAILABLE."

    def search(self, query: str, *, limit: int = 10, **kwargs) -> List[Dict[str, Any]]:
        token = os.getenv("CORE_API_KEY")
        if not token:
            from app.science.fetcher import SourceUnavailableError
            raise SourceUnavailableError(self.source_id, "CORE_API_KEY not configured.")
        descriptor = get_source(self.source_id)
        body = {"q": f'title:"{query}" OR abstract:"{query}"', "limit": min(max(limit, 1), 20)}
        data, meta = self._get(
            descriptor.base_url,
            method="POST",
            body=body,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        records: List[Dict[str, Any]] = []
        for item in (data or {}).get("results", [])[: limit]:
            records.append(make_publication_record(
                source_id=self.source_id,
                provider="CORE",
                pid_type="core",
                pid_value=str(item.get("id") or ""),
                title=item.get("title"),
                authors=[{"given": "", "family": a.get("name", "")} for a in (item.get("authors") or [])],
                year=item.get("yearPublished"),
                venue=(item.get("journal") or {}).get("title"),
                doi=(item.get("doi") or "").replace("https://doi.org/", ""),
                url=item.get("downloadUrl") or item.get("url"),
                landing_url=item.get("url"),
                abstract=item.get("abstract"),
                license_raw={"spdx": item.get("license")},
                oa_flag=True,
                topics=[k for k in (item.get("keywords") or []) if k],
                citation_count=item.get("citationCount"),
                publication_type="repository_record",
                fetched_at=meta["fetched_at"],
                reliability=meta.get("reliability", 0.5),
            ))
        return records


class DoajConnector(BaseSourceConnector):
    source_id = "doaj"

    def search(self, query: str, *, limit: int = 10, **kwargs) -> List[Dict[str, Any]]:
        descriptor = get_source(self.source_id)
        params = {"page": 1, "pageSize": min(max(limit, 1), 25)}
        # DOAJ free-text search targets title/keywords via q.
        data, meta = self._get(f"{descriptor.base_url}/{query.replace('/', ' ')}", params=params)
        records: List[Dict[str, Any]] = []
        for item in (data or {}).get("results", [])[: limit]:
            bib = item.get("bibjson") or {}
            journal = (bib.get("journal") or {})
            year = None
            try:
                year = int(bib.get("year")) if bib.get("year") else None
            except (TypeError, ValueError):
                year = None
            license_raw = None
            lic_list = bib.get("license") or []
            if lic_list:
                license_raw = {"spdx": lic_list[0].get("open_access") and "CC" or lic_list[0].get("title")}
            records.append(make_publication_record(
                source_id=self.source_id,
                provider="DOAJ",
                pid_type="doaj",
                pid_value=str(item.get("id") or ""),
                title=bib.get("title") or item.get("title"),
                authors=[{"given": "", "family": a.get("name", "")} for a in (bib.get("author") or [])],
                year=year,
                venue=journal.get("title"),
                doi=(bib.get("identifier") or [{}])[0].get("id") if bib.get("identifier") else None,
                url=f"https://doaj.org/article/{item.get('id')}",
                abstract=None,  # DOAJ records normally lack abstracts; never synthesise one.
                license_raw=license_raw,
                oa_flag=True,
                topics=bib.get("keywords") or [],
                citation_count=None,
                publication_type="oa_journal_article",
                fetched_at=meta["fetched_at"],
                reliability=meta.get("reliability", 0.5),
            ))
        return records


LITERATURE_CONNECTORS = {
    "openalex": OpenAlexConnector,
    "crossref": CrossrefConnector,
    "semantic_scholar": SemanticScholarConnector,
    "europe_pmc": EuropePmcConnector,
    "core_ac_uk": CoreConnector,
    "doaj": DoajConnector,
}


def get_literature_connector(source_id: str, transport=None) -> BaseSourceConnector:
    cls = LITERATURE_CONNECTORS[source_id]
    return cls(transport=transport)
