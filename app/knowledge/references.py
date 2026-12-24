"""Axis 4 — Curated scientific reference register (honest, non-fabricated sources).

These are documentation/method references used by the Knowledge Engine. Peer-reviewed
paper records live in the Axis 3 literature layer; this register deliberately contains
no invented titles, DOIs or authors.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

REFERENCES: List[Dict[str, Any]] = [
    {
        "id": "ref_fao_ecocrop",
        "title": "FAO ECOCROP crop characteristics database (description)",
        "publisher": "Food and Agriculture Organization of the UN — Plant Production and Protection Division",
        "year": None,
        "url": "https://www.fao.org/agriculture/ecodomains/ecocrop/en/",
        "license": "FAO terms; advisory reference compilation",
        "access": "open_metadata",
        "domains": ["agronomy"],
        "use": "Crop temperature, rainfall and pH threshold bands used as ESTIMATED reference values.",
    },
    {
        "id": "ref_fao56",
        "title": "Crop Evapotranspiration — FAO Irrigation and Drainage Paper No. 56 (Allen et al.)",
        "publisher": "Food and Agriculture Organization of the UN",
        "year": 1998,
        "url": "https://www.fao.org/3/X0490E/X0490E00.htm",
        "license": "FAO publication (open web edition)",
        "access": "open",
        "domains": ["climate", "agronomy"],
        "use": "Reference methodology for reference evapotranspiration (ET0) and crop coefficients (Kc).",
    },
    {
        "id": "ref_soilgrids",
        "title": "ISRIC SoilGrids v2.0 global soil property grids (documentation)",
        "publisher": "ISRIC — World Soil Information",
        "year": None,
        "url": "https://rest.isric.org/soilgrids/v2.0/docs",
        "license": "CC BY 4.0",
        "access": "open",
        "domains": ["climate", "agronomy"],
        "use": "Digital soil-mapping layers; model estimates, not laboratory samples.",
    },
    {
        "id": "ref_nasa_power",
        "title": "NASA POWER Agroclimatology — Daily API User Guide",
        "publisher": "NASA Langley Research Center / Prediction Of Worldwide Energy Resources",
        "year": None,
        "url": "https://power.larc.nasa.gov/docs/services/api/",
        "license": "U.S. government public data (NASA data use policy)",
        "access": "open",
        "domains": ["climate"],
        "use": "Gridded reanalysis temperature/precipitation reference series.",
    },
    {
        "id": "ref_cdse_s2",
        "title": "Copernicus Sentinel-2 L2A data access — CDSE STAC / Process API documentation",
        "publisher": "European Commission / ESA Copernicus Programme",
        "year": None,
        "url": "https://dataspace.copernicus.eu/",
        "license": "Copernicus open data licence (attribution required)",
        "access": "open_metadata",
        "domains": ["earth_observation"],
        "use": "Spectral index basis (NDVI/NDMI/EVI); metadata discovery until band acquisition is configured.",
    },
    {
        "id": "ref_local_kb",
        "title": "TerraLux curated local agronomy knowledge base (data/knowledge_base.json)",
        "publisher": "TerraLux internal curated advisory corpus",
        "year": None,
        "url": None,
        "license": "Internal curated corpus; ESTIMATED advisory content",
        "access": "local",
        "domains": ["agronomy"],
        "use": "RAG grounding chunks; reviewed locally, not externally peer-reviewed.",
    },
]


def list_references(domain: Optional[str] = None) -> List[Dict[str, Any]]:
    if not domain:
        return list(REFERENCES)
    return [r for r in REFERENCES if domain in r["domains"]]


def get_reference(ref_id: str) -> Optional[Dict[str, Any]]:
    return next((r for r in REFERENCES if r["id"] == ref_id), None)
