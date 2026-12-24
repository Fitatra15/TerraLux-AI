"""Axis 3 — Global data-source catalogue (provider-independent descriptors).

Every entry describes a candidate source without asserting that it is currently
reachable. Operational status (REAL / CONFIGURED / UNAVAILABLE) is computed at
runtime by ``app.science.health`` and connector ``health()`` methods.

Licensing policy:
- Only sources that permit metadata/abstract harvesting are enabled by default.
- Paywalled or ToS-restricted full text is never fetched; links and access status
  are recorded instead.
- No secret, token or personal data is stored in descriptors.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Scientific domains covered by Axis 3
# ---------------------------------------------------------------------------
SOURCE_DOMAINS: Dict[str, Dict[str, Any]] = {
    "agronomy": {
        "label": "Agriculture, agronomy, livestock and plant health",
        "topics": ["crops", "varieties", "soil fertility", "plant protection", "animal husbandry"],
    },
    "climate": {
        "label": "Climate, weather, hydrology, soil and geology",
        "topics": ["temperature", "precipitation", "evapotranspiration", "soil properties", "geomorphology"],
    },
    "earth_observation": {
        "label": "Earth observation, biodiversity and ecology",
        "topics": ["satellite indices", "species", "habitats", "land cover", "biodiversity"],
    },
    "economics": {
        "label": "Economics, trade, markets and food security",
        "topics": ["commodity prices", "trade", "food balance", "poverty", "nutrition"],
    },
    "research_methods": {
        "label": "Mathematics, statistics, AI, modelling and experimental research",
        "topics": ["methods", "models", "datasets", "reproducibility", "statistics"],
    },
}


@dataclass(frozen=True)
class SourceDescriptor:
    source_id: str
    name: str
    provider: str
    domains: List[str]
    kind: str  # literature | dataset | api_observational | local_catalog
    access: str  # open | open_metadata | key_required | local
    license: str
    base_url: str
    docs_url: Optional[str] = None
    auth_env_var: Optional[str] = None
    rate_limit_per_min: Optional[float] = None
    cache_ttl_hours: float = 24.0
    reliability_default: float = 0.5
    connected_existing_module: Optional[str] = None
    description: str = ""
    honesty_note: str = ""
    capabilities: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# Catalogue entries. ``connected_existing_module`` marks sources already wired into
# Missions 1–2 so Axis 3 reuses rather than duplicates them.
SOURCE_CATALOG: List[SourceDescriptor] = [
    # --- Existing Mission 1–2 operational sources (reused) -----------------
    SourceDescriptor(
        source_id="nasa_power",
        name="NASA POWER Agroclimatology",
        provider="NASA Langley Research Center / SSE",
        domains=["climate", "agronomy"],
        kind="api_observational",
        access="open",
        license="United States government public domain (NASA data use policy)",
        base_url="https://power.larc.nasa.gov/api/temporal/daily",
        docs_url="https://power.larc.nasa.gov/docs/services/api/",
        rate_limit_per_min=10.0,
        cache_ttl_hours=24.0 * 7,
        reliability_default=0.85,
        connected_existing_module="app.climate_service / app.weather_service",
        description="Global gridded daily temperature, precipitation and radiation reference series.",
        honesty_note="Reanalysis grid-cell average (0.5° × 0.625°); not an on-site rain gauge.",
        capabilities=["monthly aggregation", "GDD series", "ET0 reference"],
    ),
    SourceDescriptor(
        source_id="openmeteo_weather",
        name="Open-Meteo Forecast API",
        provider="Open-Meteo GmbH",
        domains=["climate"],
        kind="api_observational",
        access="open",
        license="CC BY 4.0 (attribution required for public use)",
        base_url="https://api.open-meteo.com/v1",
        docs_url="https://open-meteo.com/en/docs",
        rate_limit_per_min=60.0,
        cache_ttl_hours=3.0,
        reliability_default=0.8,
        connected_existing_module="app.weather_service",
        description="Point-coordinate forecast and historical weather variables.",
        honesty_note="Numerical weather model; forecast error grows beyond day 7; horizon capped at 16 days.",
        capabilities=["forecast", "current conditions"],
    ),
    SourceDescriptor(
        source_id="soilgrids",
        name="ISRIC SoilGrids v2.0",
        provider="ISRIC — World Soil Information",
        domains=["climate", "agronomy"],
        kind="api_observational",
        access="open",
        license="CC BY 4.0 ISRIC",
        base_url="https://rest.isric.org/soilgrids/v2.0",
        docs_url="https://rest.isric.org/soilgrids/v2.0/docs",
        rate_limit_per_min=10.0,
        cache_ttl_hours=24.0 * 90,
        reliability_default=0.8,
        connected_existing_module="app.soilgrids_client / app.soil_intelligence",
        description="Global digital soil-mapping layers (SOC, N, CEC, pH, texture) at standard depths.",
        honesty_note="Model-predicted 250 m raster; not a laboratory analysis of the parcel.",
        capabilities=["point query", "multi-depth layers"],
    ),
    SourceDescriptor(
        source_id="cdse_stac",
        name="Copernicus Data Space Ecosystem — Sentinel-2 STAC",
        provider="European Commission / ESA Copernicus",
        domains=["earth_observation"],
        kind="api_observational",
        access="open_metadata",
        license="Copernicus data licence (free, open access, attribution)",
        base_url="https://stac.dataspace.copernicus.eu/v1",
        docs_url="https://dataspace.copern.eu/explore/about",
        auth_env_var="CDSE_CLIENT_ID",
        rate_limit_per_min=12.0,
        cache_ttl_hours=24.0,
        reliability_default=0.75,
        connected_existing_module="app.eo.connectors.cdse_stac",
        description="Public STAC metadata discovery for Sentinel-2 L2A scenes; band acquisition needs OAuth2.",
        honesty_note="A discovered scene is metadata only; pixels are never labelled acquired without processing.",
        capabilities=["STAC search", "cloud cover metadata"],
    ),
    SourceDescriptor(
        source_id="fao_ecocrop_local",
        name="FAO ECOCROP reference catalogue (local mirror)",
        provider="FAO Plant Production and Protection Division (curated local CSV)",
        domains=["agronomy", "research_methods"],
        kind="local_catalog",
        access="local",
        license="FAO ECOCROP compilation; local mirror used as advisory reference only",
        base_url="data/plants_ecocrop.csv",
        docs_url="https://fao.org/ecocrop (ECOCROP database description)",
        cache_ttl_hours=0.0,
        reliability_default=0.55,
        connected_existing_module="app.engine / db_seed.py",
        description="Crop temperature, rainfall, pH, yield and price reference bands.",
        honesty_note="Reference bands, not measured yields; status ESTIMATED in recommendations.",
        capabilities=["crop thresholds", "economic bands"],
    ),
    # --- Scientific literature repositories (Axis 3) ----------------------
    SourceDescriptor(
        source_id="openalex",
        name="OpenAlex Works",
        provider="OpenAlex Academic Knowledge Graph (Heiress/OurResearch)",
        domains=["research_methods", "agronomy", "climate", "earth_observation", "economics"],
        kind="literature",
        access="open",
        license="OpenAlex data: CC0 1.0; underlying works retain their own publisher licences",
        base_url="https://api.openalex.org/works",
        docs_url="https://docs.openalex.org/api-entities/works",
        rate_limit_per_min=10.0,
        cache_ttl_hours=24.0 * 7,
        reliability_default=0.8,
        description="Open bibliographic graph with abstracts (inverted index), OA flags and topics.",
        honesty_note="Metadata and abstracts only; full text links obey publisher access conditions.",
        capabilities=["keyword search", "OA status", "topics", "citation counts"],
    ),
    SourceDescriptor(
        source_id="crossref",
        name="Crossref Works API",
        provider="Crossref / International DOI Foundation",
        domains=["research_methods", "agronomy", "climate", "economics"],
        kind="literature",
        access="open",
        license="Crossref REST API public response records; articles retain publisher licence",
        base_url="https://api.crossref.org/works",
        docs_url="https://api.crossref.org/swagger-ui/index.html",
        rate_limit_per_min=20.0,
        cache_ttl_hours=24.0 * 7,
        reliability_default=0.8,
        description="DOI metadata with titles, authors, journals and declared licence links.",
        honesty_note="Abstracts are present only when publishers deposit them; otherwise metadata-only.",
        capabilities=["DOI resolution", "licence links", "citation counts"],
    ),
    SourceDescriptor(
        source_id="semantic_scholar",
        name="Semantic Scholar Graph API",
        provider="Allen Institute for AI",
        domains=["research_methods", "agronomy", "earth_observation"],
        kind="literature",
        access="open_metadata",
        license="ToS: non-commercial research use; records cached as metadata, no bulk redistribution",
        base_url="https://api.semanticscholar.org/graph/v1/paper/search",
        docs_url="https://api.semanticscholar.org/api-docs/graph",
        rate_limit_per_min=10.0,
        cache_ttl_hours=24.0 * 7,
        reliability_default=0.7,
        description="Paper search with abstracts, citation counts and open-access PDF links when declared.",
        honesty_note="Rate limited without an API key; openAccessPdf links are recorded, not downloaded.",
        capabilities=["abstract search", "citation counts", "OA link"],
    ),
    SourceDescriptor(
        source_id="europe_pmc",
        name="Europe PMC REST Search",
        provider="EMBL-EBI / Europe PMC consortium",
        domains=["research_methods", "agronomy", "earth_observation"],
        kind="literature",
        access="open_metadata",
        license="Metadata open under Europe PMC terms; full text under publisher/journal licence",
        base_url="https://www.ebi.ac.uk/europepmc/webservices/rest/search",
        docs_url="https://europepmc.org/RestfulWebService",
        rate_limit_per_min=20.0,
        cache_ttl_hours=24.0 * 7,
        reliability_default=0.78,
        description="Life-science and biomedical abstracts with PubMed/PMC identifiers and OA flags.",
        honesty_note="Only abstractText is stored; publisher PDFs are never harvested.",
        capabilities=["PMID/PMCID", "OA flag", "abstract"],
    ),
    SourceDescriptor(
        source_id="core_ac_uk",
        name="CORE Aggregator",
        provider="CORE (Open Access aggregator, UK)",
        domains=["research_methods"],
        kind="literature",
        access="key_required",
        license="Requires API key; records used under CORE terms when configured",
        base_url="https://api.core.ac.uk/v3/search/works",
        docs_url="https://api.core.ac.uk/v3/",
        auth_env_var="CORE_API_KEY",
        rate_limit_per_min=30.0,
        cache_ttl_hours=24.0 * 7,
        reliability_default=0.6,
        description="Aggregated open-access repository records.",
        honesty_note="UNAVAILABLE without CORE_API_KEY; no synthetic results are emitted in that state.",
        capabilities=["repository records"],
    ),
    SourceDescriptor(
        source_id="doaj",
        name="DOAJ Article Search",
        provider="Directory of Open Access Journals (IS4OA)",
        domains=["research_methods", "agronomy"],
        kind="literature",
        access="open",
        license="Directory metadata; articles retain journal licence (CC family when declared)",
        base_url="https://doaj.org/api/search/articles",
        docs_url="https://doaj.org/api",
        rate_limit_per_min=20.0,
        cache_ttl_hours=24.0 * 7,
        reliability_default=0.65,
        description="Catalogue of open-access journal articles with declared licence.",
        honesty_note="Most records lack abstracts; licence (e.g. CC BY) is preserved verbatim.",
        capabilities=["OA journal filter", "licence field"],
    ),
    # --- Observational / dataset connectors (Axis 3) ----------------------
    SourceDescriptor(
        source_id="gbif",
        name="GBIF Species API",
        provider="Global Biodiversity Information Facility",
        domains=["earth_observation"],
        kind="dataset",
        access="open",
        license="CC BY 4.0 GBIF occurrence/publisher terms",
        base_url="https://api.gbif.org/v1",
        docs_url="https://www.gbif.org/developer/summary",
        rate_limit_per_min=30.0,
        cache_ttl_hours=24.0 * 30,
        reliability_default=0.7,
        description="Taxonomic backbone lookups for species names used in crop, pest and biodiversity modules.",
        honesty_note="Name-matching metadata only; occurrence statistics require explicit dataset queries.",
        capabilities=["species match", "taxonomy"],
    ),
    SourceDescriptor(
        source_id="world_bank_wdi",
        name="World Bank Open Data — WDI indicators",
        provider="World Bank Group",
        domains=["economics", "climate", "agronomy"],
        kind="dataset",
        access="open",
        license="World Bank Terms of Use (open data, attribution)",
        base_url="https://api.worldbank.org/v2",
        docs_url="https://data.worldbank.org/",
        rate_limit_per_min=30.0,
        cache_ttl_hours=24.0 * 30,
        reliability_default=0.75,
        description="Country-level agriculture, population, land-use and economy indicators.",
        honesty_note="National aggregates; not parcel-level measurements.",
        capabilities=["indicator time series", "country filter"],
    ),
]


def get_source(source_id: str) -> Optional[SourceDescriptor]:
    for entry in SOURCE_CATALOG:
        if entry.source_id == source_id:
            return entry
    return None


def list_sources(domain: Optional[str] = None) -> List[Dict[str, Any]]:
    entries = SOURCE_CATALOG
    if domain:
        entries = [e for e in entries if domain in e.domains]
    return [e.to_dict() for e in entries]
