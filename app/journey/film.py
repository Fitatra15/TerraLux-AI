"""Cinematic film composition for the automatic public 3D homepage.

This module is a read-only composition layer. It never introduces a new
agronomic model: it reuses ``app.journey.service`` slices and wraps them with

1. a single stable parcel identity used by every beat of the film,
2. the ordered cinematic scene list (planet → approach → parcel → weather →
   soil → recommendation → farm → growth → harvest → finale),
3. explicit backend-field → 3D-property bindings (deterministic, tested), and
4. a sources inventory that keeps the REAL / ESTIMATED / SIMULATED /
   UNAVAILABLE vocabulary and names the exact blocker when a source is missing.

The frontend consumes ``GET /api/journey/film``; missing upstream sources are
reported as labelled UNAVAILABLE entries rather than fabricated observations.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models import Observation, Parcel
from app.provenance import DataStatus, build_provenance
from app.journey import service as journey_service

logger = logging.getLogger("terralux.journey.film")

CONTRACT_VERSION = "cinematic-film-v1"

# Ordered beats of the automatic presentation. ``duration_s`` drives the
# internal director only; no playback controls are exposed to the visitor.
CINEMA_SCENES: List[Dict[str, Any]] = [
    {"index": 1, "key": "planet", "title": "Earth in space",
     "slice": "context", "duration_s": 14,
     "visual_kind": "webgl_3d",
     "description": "Rotating Earth, atmospheric rim and depth starfield; camera pushes in."},
    {"index": 2, "key": "approach", "title": "Europe to Luxembourg",
     "slice": "context", "duration_s": 12,
     "visual_kind": "webgl_3d",
     "description": "Continuous orbital descent toward Europe and the Luxembourg coordinates."},
    {"index": 3, "key": "parcel", "title": "A real Luxembourg agricultural parcel",
     "slice": "context", "duration_s": 14,
     "visual_kind": "webgl_3d",
     "description": "Terrain, field boundaries and the selected parcel's real coordinates."},
    {"index": 4, "key": "weather", "title": "Weather and climate intelligence",
     "slice": "climate", "duration_s": 14,
     "visual_kind": "webgl_3d",
     "description": "Clouds, rain, wind, temperature and soil moisture driven by climate slices."},
    {"index": 5, "key": "soil", "title": "Soil and satellite intelligence",
     "slice": "soil", "duration_s": 14,
     "visual_kind": "webgl_3d",
     "description": "Soil cutaway layers, moisture, organic carbon and observation status."},
    {"index": 6, "key": "recommendation", "title": "AI crop recommendations",
     "slice": "recommendation", "duration_s": 13,
     "visual_kind": "webgl_3d",
     "description": "Ranked crop candidates visualized from the rule-engine output."},
    {"index": 7, "key": "farm", "title": "Digital agricultural farm",
     "slice": "farm", "duration_s": 15,
     "visual_kind": "webgl_3d",
     "description": "Baseline and drought digital-twin scenarios over the parcel."},
    {"index": 8, "key": "growth", "title": "Crop growth lifecycle",
     "slice": "growth", "duration_s": 16,
     "visual_kind": "webgl_3d",
     "description": "Seed to harvest: phenology stages, roots and canopy proxies over 12 months."},
    {"index": 9, "key": "harvest", "title": "Harvest and market intelligence",
     "slice": "market", "duration_s": 15,
     "visual_kind": "webgl_3d",
     "description": "Yield, storage, transport, indicative price band, margin and FX status."},
    {"index": 10, "key": "finale", "title": "Aerial return and TerraLux-AI identity",
     "slice": "context", "duration_s": 12,
     "visual_kind": "webgl_3d",
     "description": "Pull-back over the Luxembourg landscape and short brand statement."},
]

# Deterministic backend-field -> visual-property bindings. The frontend mirrors
# these with pure functions; tests validate key coverage and unit preservation.
FIELD_BINDINGS: List[Dict[str, Any]] = [
    {"scene": "approach", "backend_field": "parcel.latitude", "visual_property": "globe surface marker latitude",
     "transform": "WGS84 degrees → unit-sphere direction; marker rendered at radius + offset", "unit": "degrees_north"},
    {"scene": "approach", "backend_field": "parcel.longitude", "visual_property": "globe surface marker longitude",
     "transform": "WGS84 degrees → unit-sphere direction", "unit": "degrees_east"},
    {"scene": "parcel", "backend_field": "parcel.area_ha", "visual_property": "plot footprint scale",
     "transform": "visual plot side ∝ sqrt(area_ha); not a survey-grade polygon", "unit": "hectares"},
    {"scene": "parcel", "backend_field": "parcel.elevation_m", "visual_property": "terrain base elevation offset",
     "transform": "metres scaled into scene units; gentle relief only", "unit": "metres"},
    {"scene": "parcel", "backend_field": "parcel.slope_pct", "visual_property": "terrain tilt tint",
     "transform": "percent → mild inclination factor", "unit": "percent"},
    {"scene": "parcel", "backend_field": "parcel.latitude / parcel.longitude",
     "visual_property": "Esri World Imagery basemap tile centre (visual reference only)",
     "transform": "WGS84 degrees → Web Mercator tile coordinates at zoom 15; fallback procedural texture offline",
     "unit": "degrees_wgs84"},
    {"scene": "weather", "backend_field": "climate.current.temperature_2m", "visual_property": "sunlight warmth tint",
     "transform": "°C mapped to warm/cool light colour; neutral when current is {}", "unit": "degrees_celsius"},
    {"scene": "weather", "backend_field": "climate.forecast_days[].rain_mm", "visual_property": "rain particle density and fall speed",
     "transform": "mm/day clipped 0–40; particles = round(rain_mm * factor)", "unit": "millimetres_per_day"},
    {"scene": "weather", "backend_field": "climate.forecast_days[].wind_max_kmh", "visual_property": "vegetation sway and wind drift speed",
     "transform": "km/h → sway amplitude 0–1 and drift velocity", "unit": "kilometres_per_hour"},
    {"scene": "weather", "backend_field": "climate.reference_12m.mean_relative_humidity_pct",
     "visual_property": "cloud deck opacity", "transform": "0–100 % → opacity 0.15–0.75", "unit": "percent"},
    {"scene": "weather", "backend_field": "climate.reference_12m.total_rain_mm",
     "visual_property": "soil surface moisture tint", "transform": "annual mm → soil blue-green moisture factor", "unit": "millimetres_per_year"},
    {"scene": "soil", "backend_field": "soil.profile_rows[].ph", "visual_property": "cutaway band colour acidity tint",
     "transform": "pH 4–8.5 mapped to band hue", "unit": "pH_H2O"},
    {"scene": "soil", "backend_field": "soil.profile_rows[].clay_pct / sand_pct / silt_pct",
     "visual_property": "cutaway band texture density", "transform": "weight % 0–100 → band speckle density", "unit": "weight_percent"},
    {"scene": "soil", "backend_field": "soil.profile_rows[].soc_pct", "visual_property": "organic-rich band darkness",
     "transform": "g/kg-equivalent percent → band brightness", "unit": "percent"},
    {"scene": "soil", "backend_field": "soil.profile_rows[].wrb_class", "visual_property": "layer caption text",
     "transform": "string label rendered as subtitle", "unit": "WRB_class_name"},
    {"scene": "recommendation", "backend_field": "recommendation.top[0].name",
     "visual_property": "highlighted crop 3D model class",
     "transform": "name normalized → wheat | barley | rapeseed fallback unknown_cereal", "unit": "crop_name"},
    {"scene": "recommendation", "backend_field": "recommendation.top[].score",
     "visual_property": "model scale and highlight ring", "transform": "0–100 score → ring emphasis and canopy scale", "unit": "score_0_100"},
    {"scene": "farm", "backend_field": "farm.comparison.rows[0].metrics.yield_t_ha",
     "visual_property": "baseline field greenness", "transform": "t/ha → vegetation saturation factor", "unit": "tonnes_per_ha"},
    {"scene": "farm", "backend_field": "farm.comparison.rows[1].metrics.stress_index",
     "visual_property": "drought field dry tint", "transform": "0–1 stress → yellow-brown lerp factor", "unit": "ratio"},
    {"scene": "farm", "backend_field": "farm.comparison.rows[].metrics.margin_eur",
     "visual_property": "silo fill level", "transform": "EUR → fill fraction clipped 0–1", "unit": "euro"},
    {"scene": "growth", "backend_field": "growth.baseline.timeline[].stage",
     "visual_property": "lifecycle phase geometry group",
     "transform": "germination|vegetative|flowering|maturity → phase index", "unit": "phenology_stage_key"},
    {"scene": "growth", "backend_field": "growth.baseline.timeline[].canopy_proxy",
     "visual_property": "above-ground plant scale", "transform": "0–1 proxy → stem/leaf scale", "unit": "proxy_0_1"},
    {"scene": "growth", "backend_field": "growth.baseline.timeline[].root_depth_cm",
     "visual_property": "underground root geometry length", "transform": "cm → root line length in scene units", "unit": "centimetres"},
    {"scene": "growth", "backend_field": "growth.baseline.timeline[].water_stress",
     "visual_property": "wilting / leaf droop tint", "transform": "boolean → dry material colour", "unit": "flag"},
    {"scene": "growth", "backend_field": "growth.baseline.metrics.simulated_yield_t_ha",
     "visual_property": "harvest bundle volume", "transform": "t/ha → bundle cluster count/scale", "unit": "tonnes_per_ha"},
    {"scene": "harvest", "backend_field": "market.economics.crops_economics[0].expected_yield_t",
     "visual_property": "stored crate / silo volume", "transform": "tonnes → crate count", "unit": "tonnes"},
    {"scene": "harvest", "backend_field": "market.economics.crops_economics[0].price_eur_t",
     "visual_property": "price caption value", "transform": "EUR/t displayed verbatim with unit", "unit": "euro_per_tonne"},
    {"scene": "harvest", "backend_field": "market.economics.crops_economics[0].net_margin_eur",
     "visual_property": "economic summary caption", "transform": "EUR displayed verbatim with unit", "unit": "euro"},
    {"scene": "harvest", "backend_field": "market.fx.rate",
     "visual_property": "secondary currency caption when REAL", "transform": "rate numeric formatted 2 decimals; hidden when not REAL", "unit": "eur_to_target"},
    {"scene": "harvest", "backend_field": "market.risk.risk_level",
     "visual_property": "risk caption tint", "transform": "Low|Medium|High → green|amber|red", "unit": "risk_class"},
]


def _observation_inventory(db: Session, parcel: Optional[Parcel]) -> Dict[str, Any]:
    if parcel is None:
        return {"available": False, "count": 0, "variables": [],
                "data_status": DataStatus.UNAVAILABLE.value,
                "limitations": ["No parcel record; EO observations unavailable."]}
    rows = db.query(Observation).filter(Observation.parcel_id == parcel.id).order_by(Observation.date.asc()).all()
    variables = sorted({r.variable for r in rows if r.variable})
    latest: Dict[str, Any] = {}
    for r in rows:
        latest[r.variable] = {"date": r.date.isoformat() if r.date else None,
                              "value": r.value, "source": r.source,
                              "resolution_km": r.resolution_km}
    status = DataStatus.REAL.value if rows else DataStatus.UNAVAILABLE.value
    return {
        "available": bool(rows),
        "count": len(rows),
        "variables": variables,
        "latest": latest,
        "data_status": status,
        "limitations": [] if rows else ["No seeded observation rows for this parcel; no live EO raster feed configured."],
    }


def _gate_inventory(parcel: Optional[Parcel], slices: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Honest external-source inventory with the exact blocker when unavailable."""
    gates: List[Dict[str, Any]] = []

    # High-resolution satellite raster (Sentinel-2 L2A via CDSE).
    try:
        from app.eo.connectors.cdse_auth import is_cdse_configured
        cdse_configured = is_cdse_configured()
    except Exception:  # pragma: no cover - defensive import path
        cdse_configured = False
    gates.append({
        "key": "sentinel2_raster",
        "label": "Sentinel-2 high-resolution raster (CDSE)",
        "data_status": DataStatus.REAL.value if cdse_configured else DataStatus.UNAVAILABLE.value,
        "source": "Copernicus Data Space Ecosystem STAC + processing API",
        "blocker": None if cdse_configured else (
            "CDSE_CLIENT_ID and CDSE_CLIENT_SECRET are not configured in the Render environment; "
            "STAC metadata discovery remains public but band/raster acquisition and NDVI raster "
            "visualization are disabled. No satellite pixels are fabricated for the parcel scene."
        ),
    })

    # Official vector cadastre / parcel boundaries.
    gates.append({
        "key": "cadastre_vector_boundary",
        "label": "Luxembourg official cadastre vector boundary",
        "data_status": DataStatus.UNAVAILABLE.value,
        "source": "Official cadastre WMS/vector feed (not integrated in this deployment)",
        "blocker": (
            "No official cadastre vector service or API key is configured; parcel geometry uses the "
            "demo point coordinate plus seeded area_ha. A real boundary polygon requires the official "
            "cadastre layer (e.g. cadastre.geoportail.lu WFS/WMS) with CRS transformation to EPSG:4326."
        ),
    })

    # Live Open-Meteo current + forecast.
    climate = slices.get("climate", {})
    om_live = any(
        p.get("status") == DataStatus.REAL.value
        and "open-meteo" in f"{p.get('source') or ''} {p.get('method') or ''}".lower()
        for p in climate.get("provenance", [])
    )
    gates.append({
        "key": "open_meteo_live",
        "label": "Open-Meteo current conditions and 16-day forecast",
        "data_status": DataStatus.REAL.value if om_live else DataStatus.UNAVAILABLE.value,
        "source": "https://api.open-meteo.com/v1/forecast (no key)",
        "blocker": None if om_live else (
            "Open-Meteo request did not succeed from this runtime (current = {} and forecast_days = []). "
            "NASA POWER 12-month reference climatology remains REAL; the weather scene must not invent "
            "current readings or daily forecasts."
        ),
    })

    # Live ISRIC SoilGrids REST point extraction.
    soil = slices.get("soil", {})
    sg_status = (soil.get("soilgrids") or {}).get("data_status")
    gates.append({
        "key": "soilgrids_live",
        "label": "ISRIC SoilGrids v2.0 live point query",
        "data_status": sg_status or DataStatus.UNAVAILABLE.value,
        "source": "https://rest.isric.org/soilgrids/v2.0/properties/query",
        "blocker": None if sg_status == DataStatus.REAL.value else (
            "Live SoilGrids REST query unreachable from this runtime; the scene uses seeded "
            "SoilGrids-derived profile rows (REAL demo record) and labels live extraction UNAVAILABLE."
        ),
    })

    # Live commodity price quotes.
    economics = (slices.get("market", {}) or {}).get("economics", {}) or {}
    crops = economics.get("crops_economics") or []
    live_quote = any((c.get("market_quote") or {}).get("data_status") == DataStatus.REAL.value for c in crops)
    gates.append({
        "key": "live_market_quotes",
        "label": "Live commodity market price quotes",
        "data_status": DataStatus.REAL.value if live_quote else DataStatus.UNAVAILABLE.value,
        "source": "Configured market provider (MARKET_API_BASE_URL / MARKET_API_KEY)",
        "blocker": None if live_quote else (
            "No live commodity provider is configured (MARKET_API_KEY absent); prices stay on the "
            "FAO ECOCROP / Statec indicative reference band (ESTIMATED). FX EUR spot adapter may still "
            "be REAL independently."
        ),
    })

    # FX spot adapter.
    fx = (slices.get("market", {}) or {}).get("fx", {}) or {}
    gates.append({
        "key": "fx_spot",
        "label": "FX spot reference (EUR → MGA)",
        "data_status": fx.get("data_status") or DataStatus.UNAVAILABLE.value,
        "source": fx.get("provider") or "FX reference adapter",
        "blocker": None if fx.get("data_status") == DataStatus.REAL.value else (
            "FX adapter unreachable; a static reference table would be labelled ESTIMATED, never REAL."
        ),
    })

    # Client-side satellite basemap framing (visual reference only).
    gates.append({
        "key": "esri_basemap_tiles",
        "label": "Esri World Imagery client basemap (visual reference only)",
        "data_status": DataStatus.ESTIMATED.value,
        "source": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer (browser tile render)",
        "blocker": None,
        "limitations": "Reference imagery used to frame the real WGS84 parcel coordinates; it is not "
                        "analysis-ready Sentinel-2 NDVI pixels and not an official cadastre polygon. Offline "
                        "browsers fall back to a deterministic procedural pasture texture; no scientific "
                        "measurement is inferred from the basemap.",
    })
    return gates


def _parcel_identity(parcel: Optional[Parcel]) -> Dict[str, Any]:
    identity = {
        "parcel_id": getattr(parcel, "id", None),
        "name": getattr(parcel, "name", None) or "Luxembourg demonstration site",
        "country": getattr(parcel, "country", None) or "LUX",
        "canton": getattr(parcel, "canton", None),
        "region_natural": getattr(parcel, "region_natural", None),
        "latitude": getattr(parcel, "latitude", None) or journey_service.JOURNEY_COORDINATES["latitude"],
        "longitude": getattr(parcel, "longitude", None) or journey_service.JOURNEY_COORDINATES["longitude"],
        "area_ha": float(parcel.area_ha) if parcel is not None and parcel.area_ha is not None else None,
        "elevation_m": getattr(parcel, "elevation_m", None),
        "slope_pct": getattr(parcel, "slope_pct", None),
        "boundary_geojson": getattr(parcel, "boundary_geojson", None),
        "perimeter_m": getattr(parcel, "perimeter_m", None),
        "geometry_source": getattr(parcel, "geometry_source", None),
        "data_status": DataStatus.REAL.value if parcel is not None else DataStatus.ESTIMATED.value,
    }
    return identity


def build_film(db: Session) -> Dict[str, Any]:
    parcel = journey_service.select_demo_parcel(db)
    identity = _parcel_identity(parcel)

    slices: Dict[str, Any] = {
        "context": journey_service.get_context(db),
        "climate": journey_service.get_climate(db, parcel),
        "soil": journey_service.get_soil(db, parcel),
        "recommendation": journey_service.get_recommendation(db, parcel),
        "farm": journey_service.get_farm(db, parcel),
        "growth": journey_service.get_growth(db, parcel),
        "market": journey_service.get_market(db, parcel),
    }

    # Stamp identity onto every slice so the 3D layer can assert one parcel only.
    for key, payload in slices.items():
        if isinstance(payload, dict):
            payload.setdefault("film_parcel_id", identity["parcel_id"])
            payload.setdefault("film_coordinates", {
                "latitude": identity["latitude"], "longitude": identity["longitude"],
            })

    observations = _observation_inventory(db, parcel)
    gates = _gate_inventory(parcel, slices)

    status_counts: Dict[str, int] = {s.value: 0 for s in DataStatus}
    for payload in slices.values():
        status = payload.get("data_status")
        if status in status_counts:
            status_counts[status] += 1

    provenance = [build_provenance(
        source="Cinematic film composition layer (read-only over existing engines)",
        status=DataStatus.ESTIMATED,
        method="film_payload_composition",
        uncertainty="Visual orchestration only; scientific values come from the wrapped engine slices.",
        limitations=["This layer performs no new agronomic calculation."],
        model_or_method_version=CONTRACT_VERSION,
    ).model_dump()]

    return {
        "contract_version": CONTRACT_VERSION,
        "film_title": "TerraLux-AI — Luxembourg agricultural intelligence film",
        "auto_presentation": True,
        "visitor_controls": False,
        "scenes": CINEMA_SCENES,
        "parcel_identity": identity,
        "slices": slices,
        "observations": observations,
        "sources_inventory": gates,
        "bindings": FIELD_BINDINGS,
        "status_counts": status_counts,
        "units": {
            "coordinates": "WGS84 decimal degrees",
            "area": "hectares",
            "elevation": "metres",
            "temperature": "degrees Celsius",
            "rainfall": "millimetres",
            "wind": "kilometres per hour",
            "soil_ph": "pH H2O",
            "yield": "tonnes per hectare",
            "economics": "EUR (reference band); MGA conversion only when FX is REAL",
        },
        "provenance": provenance,
    }
