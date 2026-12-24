"""Axis 3 — Observational / dataset connectors (biodiversity, macro indicators, local catalogue).

Local FAO ECOCROP mirror records are ESTIMATED advisory descriptors; live GBIF/WB
responses are REAL metadata. Failed upstream calls raise SourceUnavailableError and
the ingestion layer records UNAVAILABLE without inventing values.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.science.catalog import get_source
from app.science.connectors.base import BaseSourceConnector
from app.science.normalize import make_dataset_record

# Documented unit labels only; unknown indicators keep an empty unit list.
_INDICATOR_UNITS = {
    "AG.LND.AGRI.ZS": {"units": ["%"], "label": "Agricultural land (% of land area)"},
    "NV.AGR.TOTL.ZS": {"units": ["%"], "label": "Agriculture, value added (% of GDP)"},
    "SP.POP.TOTL": {"units": ["persons"], "label": "Total population"},
    "SL.AGR.EMPL.ZS": {"units": ["%"], "label": "Employment in agriculture (% of total employment)"},
}


class GbifConnector(BaseSourceConnector):
    source_id = "gbif"

    def search(self, query: str, *, limit: int = 10, **kwargs) -> List[Dict[str, Any]]:
        descriptor = get_source(self.source_id)
        data, meta = self._get(descriptor.base_url + "/species/match", params={"name": query})
        if not data or not data.get("usageKey"):
            return []
        item = data
        return [make_dataset_record(
            source_id=self.source_id,
            provider="GBIF Checklist Bank (taxonomy)",
            dataset_id=f"gbif:{item['usageKey']}",
            title=item.get("scientificName") or query,
            summary=f"Taxon: {item.get('rank')} — kingdom {item.get('kingdom')}, family {item.get('family') or 'n/a'}.",
            topics=["biodiversity", "taxonomy", item.get("rank") or "species"],
            url=f"https://www.gbif.org/species/{item['usageKey']}",
            license_raw="CC BY 4.0 GBIF",
            data_status="REAL",
            fetched_at=meta["fetched_at"],
            reliability=meta.get("reliability", 0.5),
            method="gbif_species_match",
        )]


class WorldBankConnector(BaseSourceConnector):
    source_id = "world_bank_wdi"

    def search(self, query: str, *, limit: int = 10, **kwargs) -> List[Dict[str, Any]]:
        descriptor = get_source(self.source_id)
        country = kwargs.get("country") or "all"
        indicators = kwargs.get("indicators") or list(_INDICATOR_UNITS.keys())
        records: List[Dict[str, Any]] = []
        for code in indicators[:4]:
            meta_def = _INDICATOR_UNITS.get(code, {"units": [], "label": code})
            data, meta = self._get(
                f"{descriptor.base_url}/country/{country}/indicator/{code}",
                params={"format": "json", "per_page": 50, "date": "2010:2024"},
            )
            rows = data[1] if isinstance(data, list) and len(data) > 1 else []
            latest = next((r for r in rows if r.get("value") is not None), None)
            records.append(make_dataset_record(
                source_id=self.source_id,
                provider="World Bank WDI",
                dataset_id=f"wdi:{code}:{country}",
                title=meta_def["label"],
                summary=(
                    f"Latest reported value {latest.get('value')} ({latest.get('date')}) "
                    f"for {latest.get('country', {}).get('value', country)}."
                    if latest else "No recent non-null value in the requested window."
                ),
                topics=["economics", "food_security", code],
                geospatial={"bbox": None, "countries": [country] if country != "all" else [],
                            "coverage_note": "National aggregate; not parcel-level."},
                temporal={"start_year": 2010, "end_year": 2024, "period_note": "World Bank reporting window"},
                units=meta_def["units"],
                url=f"https://data.worldbank.org/indicator/{code}",
                license_raw="World Bank open data terms",
                data_status="REAL" if latest else "UNAVAILABLE",
                fetched_at=meta["fetched_at"],
                reliability=meta.get("reliability", 0.5),
                method="worldbank_indicator_query",
            ))
        return records


class LocalCropCatalogConnector(BaseSourceConnector):
    """Registers the curated FAO ECOCROP local mirror as ESTIMATED dataset descriptors."""

    source_id = "fao_ecocrop_local"

    def search(self, query: str = "", *, limit: int = 50, db=None, **kwargs) -> List[Dict[str, Any]]:
        from app.models import Plant

        if db is None:
            return []
        plants = db.query(Plant).limit(limit).all()
        records: List[Dict[str, Any]] = []
        q = (query or "").lower()
        for plant in plants:
            haystack = " ".join(filter(None, [
                plant.name_en, plant.name_fr, plant.scientific_name, plant.family, plant.type,
            ])).lower()
            if q and q not in haystack:
                continue
            records.append(make_dataset_record(
                source_id=self.source_id,
                provider="FAO ECOCROP local mirror (curated advisory catalogue)",
                dataset_id=f"ecocrop:{plant.id}",
                title=plant.name_en or plant.name_fr or plant.scientific_name or "Unnamed crop",
                summary=(
                    f"{plant.family or 'family n/a'} · {plant.type or 'type n/a'}. "
                    f"Temperature {plant.temp_min}–{plant.temp_max} °C; rainfall {plant.rain_min}–{plant.rain_max} mm; "
                    f"pH {plant.ph_min}–{plant.ph_max}; reference yield {plant.yield_t_ha} t/ha."
                ),
                topics=[plant.type or "crop", plant.family or "family"],
                units=["°C", "mm", "pH", "t/ha", "EUR/t", "EUR/ha"],
                url="https://www.fao.org/agriculture/ecodomains/ecocrop/en/",
                license_raw="FAO ECOCROP reference compilation; advisory mirror",
                data_status="ESTIMATED",
                method="local_catalog_registration",
                reliability=get_source(self.source_id).reliability_default,
            ))
        return records


DATASET_CONNECTORS = {
    "gbif": GbifConnector,
    "world_bank_wdi": WorldBankConnector,
    "fao_ecocrop_local": LocalCropCatalogConnector,
}
