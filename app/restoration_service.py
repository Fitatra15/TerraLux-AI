"""
TerraLux AI — Phase 3: multi-use reforestation, agro-tourism, and GPS validation.

Principles:
- Useful trees for local communities (timber/firewood, food, medicinal, fodder, living fence)
  AND the environment (N-fixation, soil cover, windbreak, riparian buffer, biodiversity).
- Indicative biomass/CO₂ estimate only: not certified; carbon credits require an external standard.
- Nearby agro-tourism points of interest with computed GPS distance.
- Coordinate consistency checks (Diana / Luxembourg bounding boxes)
  with suggestions when a GPS point is missing, peripheral, or out of range.
"""
from __future__ import annotations

import math
from typing import Dict, Any, List, Optional


# ---------------------------------------------------------------------------
# 1. Multi-use species catalog by ecozone
# ---------------------------------------------------------------------------
SPECIES_CATALOG: Dict[str, List[Dict[str, Any]]] = {
    "MDG": [
        {
            "scientific_name": "Moringa oleifera",
            "common_name": "Moringa (miracle tree)",
            "uses": ["edible leaves and pods", "traditional medicinal use", "short windbreak", "light shade", "soil cover"],
            "wood_use": "Light timber, poles, and fast-growing firewood",
            "climate": {"temp_c": [22, 38], "rain_mm": [500, 2500], "soil_ph": [5.0, 7.5]},
            "spacing_m": 4.0,
            "cycle_months_to_first_harvest": 12,
            "maintenance": "Prune twice per year; clippings provide nutrient-rich mulch.",
            "role": "Household nutrition and rapid establishment of vegetative soil cover",
            "biomass_tco2_ha_yr_estimate": 12.8,
        },
        {
            "scientific_name": "Gliricidia sepium",
            "common_name": "Gliricidia / Madre de Cacao",
            "uses": ["green manure (nitrogen fixation)", "living fence", "fodder", "vanilla/cocoa shade"],
            "wood_use": "Small logs, stakes, and firewood",
            "climate": {"temp_c": [22, 35], "rain_mm": [900, 3000], "soil_ph": [4.8, 7.0]},
            "spacing_m": 5.0,
            "cycle_months_to_first_harvest": 18,
            "maintenance": "Coppice every 6–12 months between crop rows.",
            "role": "Living green manure paired with perennial crops (vanilla, cocoa)",
            "biomass_tco2_ha_yr_estimate": 15.0,
        },
        {
            "scientific_name": "Tectona grandis",
            "common_name": "Teak",
            "uses": ["long-term structural timber", "protective canopy", "erosion control"],
            "wood_use": "High-value timber wood (construction, furniture)",
            "climate": {"temp_c": [24, 36], "rain_mm": [1200, 2800], "soil_ph": [5.0, 7.5]},
            "spacing_m": 8.0,
            "cycle_months_to_first_harvest": 120,
            "maintenance": "Progressive thinning; keep crown focused on the upper stem.",
            "role": "Long-cycle timber asset over 8–10 years",
            "biomass_tco2_ha_yr_estimate": 16.8,
        },
        {
            "scientific_name": "Albizia lebbeck",
            "common_name": "Lebbeck tree (Bois Noir)",
            "uses": ["nitrogen-fixing shade", "windbreak", "humus-rich litter"],
            "wood_use": "Poles and utility wood",
            "climate": {"temp_c": [22, 36], "rain_mm": [700, 2200], "soil_ph": [5.0, 8.0]},
            "spacing_m": 6.0,
            "cycle_months_to_first_harvest": 36,
            "maintenance": "Formative pruning during the first year.",
            "role": "Stabilization of lateritic soils and diffused canopy shade",
            "biomass_tco2_ha_yr_estimate": 14.2,
        },
        {
            "scientific_name": "Cinnamomum verum",
            "common_name": "Ceylon cinnamon",
            "uses": ["spice bark", "medicinal use", "perennial shade"],
            "wood_use": "Small craft wood after bark harvest",
            "climate": {"temp_c": [23, 32], "rain_mm": [1500, 3500], "soil_ph": [5.5, 7.0]},
            "spacing_m": 5.0,
            "cycle_months_to_first_harvest": 36,
            "maintenance": "Selective shoot cutting and coppice regrowth for bark harvest.",
            "role": "Supplementary income and understory biodiversity",
            "biomass_tco2_ha_yr_estimate": 9.5,
        },
        {
            "scientific_name": "Adansonia madagascariensis",
            "common_name": "Malagasy baobab",
            "uses": ["cultural and landscape value", "water storage", "structural windbreak"],
            "wood_use": "Soft fibrous wood, not suitable for heavy carpentry",
            "climate": {"temp_c": [24, 38], "rain_mm": [400, 1600], "soil_ph": [5.5, 8.5]},
            "spacing_m": 15.0,
            "cycle_months_to_first_harvest": 120,
            "maintenance": "Protect young seedlings against brushfires.",
            "role": "Heritage landmark tree and dry-season water micro-reserve",
            "biomass_tco2_ha_yr_estimate": 8.4,
        },
    ],
    "LUX": [
        {
            "scientific_name": "Quercus robur",
            "common_name": "Pedunculate oak",
            "uses": ["premium structural timber", "biodiversity", "acorns/forage", "shade"],
            "wood_use": "Dense firewood and long-lasting carpentry timber",
            "climate": {"temp_c": [8, 24], "rain_mm": [700, 1200], "soil_ph": [5.0, 7.8]},
            "spacing_m": 10.0,
            "cycle_months_to_first_harvest": 180,
            "maintenance": "Formative pruning; protect young saplings from browsing wildlife.",
            "role": "Long-term forestry asset and landscape backbone",
            "biomass_tco2_ha_yr_estimate": 14.5,
        },
        {
            "scientific_name": "Castanea sativa",
            "common_name": "Sweet chestnut",
            "uses": ["edible fruit", "pruning wood", "coppicing", "landscape value"],
            "wood_use": "Logs, stakes, and woodturning timber",
            "climate": {"temp_c": [7, 23], "rain_mm": [800, 1300], "soil_ph": [4.5, 6.5]},
            "spacing_m": 8.0,
            "cycle_months_to_first_harvest": 60,
            "maintenance": "Graft productive cultivars; seasonal fruiting pruning.",
            "role": "Fruit income and small timber on acidic soils",
            "biomass_tco2_ha_yr_estimate": 11.7,
        },
        {
            "scientific_name": "Tilia cordata",
            "common_name": "Small-leaved lime",
            "uses": ["honeybee forage", "public shade", "floral tea", "light wood"],
            "wood_use": "Carving and lightweight framing wood",
            "climate": {"temp_c": [6, 22], "rain_mm": [750, 1100], "soil_ph": [5.5, 7.5]},
            "spacing_m": 8.0,
            "cycle_months_to_first_harvest": 72,
            "maintenance": "Crown pruning every 3–5 years.",
            "role": "Beekeeping support and landscape quality",
            "biomass_tco2_ha_yr_estimate": 13.2,
        },
        {
            "scientific_name": "Salix alba",
            "common_name": "White willow",
            "uses": ["riparian buffer", "fast biomass", "basketry", "bank erosion protection"],
            "wood_use": "Short-rotation firewood and osier wood",
            "climate": {"temp_c": [4, 24], "rain_mm": [800, 1400], "soil_ph": [5.0, 8.0]},
            "spacing_m": 4.0,
            "cycle_months_to_first_harvest": 24,
            "maintenance": "Coppice every 3 years on damp soils.",
            "role": "Water retention and riverbank erosion control",
            "biomass_tco2_ha_yr_estimate": 10.0,
        },
        {
            "scientific_name": "Alnus glutinosa",
            "common_name": "Common alder",
            "uses": ["nitrogen fixation", "riparian buffer", "medium wood", "biodiversity"],
            "wood_use": "Turning and light carpentry wood",
            "climate": {"temp_c": [5, 22], "rain_mm": [800, 1300], "soil_ph": [5.0, 7.5]},
            "spacing_m": 6.0,
            "cycle_months_to_first_harvest": 60,
            "maintenance": "Plant on cool-to-moist soils; avoid synthetic N fertilizer.",
            "role": "Restoration of damp valley bottoms",
            "biomass_tco2_ha_yr_estimate": 12.1,
        },
        {
            "scientific_name": "Carpinus betulus",
            "common_name": "European hornbeam",
            "uses": ["windbreak hedge", "hardwood for tools", "dense shade"],
            "wood_use": "Tool-handle and decorative hardwood",
            "climate": {"temp_c": [6, 23], "rain_mm": [700, 1200], "soil_ph": [5.5, 7.8]},
            "spacing_m": 3.0,
            "cycle_months_to_first_harvest": 84,
            "maintenance": "Shape as a hedge or free-standing canopy depending on use.",
            "role": "Protective windbreak around cultivated fields",
            "biomass_tco2_ha_yr_estimate": 12.1,
        },
    ],
}


# ---------------------------------------------------------------------------
# 2. Planting plan by use, zone, and 0–38 month schedule
# ---------------------------------------------------------------------------
ZONE_PLAN = [
    {
        "zone": "Field edge / windbreak",
        "purpose": "Shield sensitive crops (vanilla, young trees, cereals) from cyclone winds or cold gusts.",
        "pattern": "Continuous border line of compact, wind-resistant trees.",
    },
    {
        "zone": "Riparian buffer / valley bottom",
        "purpose": "Slow surface runoff, filter inputs, and stabilize stream banks.",
        "pattern": "Moisture-tolerant species in staggered bands along the watercourse.",
    },
    {
        "zone": "Contour lines (slope > 5%)",
        "purpose": "Reduce erosion and retain organic matter on sloped plots.",
        "pattern": "Hedges and shrubs aligned along elevation contours.",
    },
    {
        "zone": "Understory / intercropping",
        "purpose": "Provide partial shade for vanilla, cocoa, coffee, and medicinal plants.",
        "pattern": "Spaced canopy trees every 5–10 m with intercropped rows underneath.",
    },
]

SCHEDULE_MONTHS = [
    {"window": "M0–3", "actions": ["Nursery sowing and cuttings", "GPS boundary marking of planting zones", "Mulching and initial organic matter input"]},
    {"window": "M3–12", "actions": ["Plant windbreaks and riparian buffers", "Formative pruning", "Establish initial living ground cover"]},
    {"window": "M12–24", "actions": ["Young-tree maintenance (2–3 passes/year)", "First food/medicinal harvests for fast-growing species", "Growth monitoring every 6 months"]},
    {"window": "M24–38", "actions": ["Thinning and selection of future timber stems", "Utility wood harvest (poles, firewood, small chips)", "Internal biomass review and future carbon-standard scoping"]},
]


def build_restoration_plan(parcel: Optional[Any], country: str) -> Dict[str, Any]:
    catalog = SPECIES_CATALOG.get(country, SPECIES_CATALOG["MDG"])
    area_ha = float(getattr(parcel, "area_ha", 5.0) or 5.0)

    # Indicative allocation by functional use (share of wooded area)
    use_mix = [
        {"use": "Utility wood / firewood / poles", "share_pct": 35, "examples": [s["common_name"] for s in catalog if "wood" in s["wood_use"].lower() or "timber" in s["wood_use"].lower()][:3]},
        {"use": "Food / fruit / spice / medicinal", "share_pct": 30, "examples": [s["common_name"] for s in catalog if any(k in " ".join(s["uses"]).lower() for k in ["fruit", "edible", "medic", "spice", "leaves", "tea"])][:3]},
        {"use": "Windbreak / fence / protection", "share_pct": 20, "examples": [s["common_name"] for s in catalog if any(k in " ".join(s["uses"]).lower() for k in ["windbreak", "fence", "shade", "hedge"])][:3]},
        {"use": "Soil and water (N-fixation, erosion, riparian)", "share_pct": 15, "examples": [s["common_name"] for s in catalog if any(k in " ".join(s["uses"]).lower() for k in ["erosion", "soil", "nitrogen", "riparian"])][:3]},
    ]

    # Internal biomass estimate: simple catalog average × indicative wooded area
    planted_area_ha = round(area_ha * 0.12, 2)  # 12% of the parcel under companion trees
    avg_biomass = round(sum(s["biomass_tco2_ha_yr_estimate"] for s in catalog) / len(catalog), 1)
    estimated_tco2_yr = round(planted_area_ha * avg_biomass, 1)

    return {
        "country": country,
        "parcel_name": getattr(parcel, "name", None) or "Unnamed parcel",
        "area_ha": area_ha,
        "planted_area_ha_estimate": planted_area_ha,
        "species": catalog,
        "use_mix": use_mix,
        "zones": ZONE_PLAN,
        "schedule_months": SCHEDULE_MONTHS,
        "biomass_estimate": {
            "estimated_tco2_ha_yr": avg_biomass,
            "estimated_total_tco2_yr_on_parcel": estimated_tco2_yr,
            "note": "Internal planning estimate, not certified. Any carbon credit requires a recognized standard (e.g., VCS, Plan Vivo) and an external auditor.",
        },
        "data_mode": "reference_catalog",
    }


# ---------------------------------------------------------------------------
# 3. Agro-tourism: nearby points of interest sorted by GPS distance
# ---------------------------------------------------------------------------
TOURISM_POINTS: Dict[str, List[Dict[str, Any]]] = {
    "MDG": [
        {"name": "Ambanja Vanilla Farm", "type": "Farm / crop", "lat": -13.68, "lng": 48.45,
         "interest": "Guided visit covering vanilla cultivation, harvesting, and curing", "season": "October–March"},
        {"name": "Nosy Be — beaches and coastal trails", "type": "Coastal landscape", "lat": -13.32, "lng": 48.24,
         "interest": "Nature excursion after estate visits, beaches, and palm groves", "season": "May–November"},
        {"name": "Montagne d'Ambre National Park", "type": "Nature reserve", "lat": -12.58, "lng": 49.16,
         "interest": "Endemic rainforest, waterfalls, and guided walking trails", "season": "Year-round, best May–October"},
        {"name": "Lokobe (protected dry forest, west Nosy Be)", "type": "Protected forest", "lat": -13.42, "lng": 48.22,
         "interest": "Lemurs and old-growth trees; biodiversity educational complement", "season": "May–November"},
        {"name": "Tsingy Rouge", "type": "Geological site", "lat": -12.27, "lng": 49.29,
         "interest": "Red laterite formations; short hike near Antsiranana", "season": "Year-round"},
        {"name": "Ambilobe Spice & Food Market", "type": "Local market", "lat": -13.65, "lng": 48.46,
         "interest": "Vanilla, clove, and ginger value chains; meet local producers", "season": "Weekly markets"},
    ],
    "LUX": [
        {"name": "Heritage Orchard & Flavor Trail (Clervaux)", "type": "Orchard / agro-tourism", "lat": 50.04, "lng": 6.03,
         "interest": "Regional fruit varieties and seasonal picking", "season": "June–October"},
        {"name": "Alzette Valley and Wet Meadows", "type": "Nature hike", "lat": 49.50, "lng": 6.12,
         "interest": "Walking loops along restored riparian buffer zones", "season": "April–October"},
        {"name": "Moselle Vineyard Slopes", "type": "Wine landscape", "lat": 49.61, "lng": 6.37,
         "interest": "Terraced vineyards complementing the broader agricultural landscape", "season": "August–November"},
        {"name": "Grünewald Forest / peri-urban woodland", "type": "Forest trail", "lat": 49.62, "lng": 6.13,
         "interest": "Family trails showcasing multi-layered forest structure", "season": "May–September"},
        {"name": "Hop & Diversified Local Farm (Eischen area)", "type": "Farm visit", "lat": 49.69, "lng": 5.87,
         "interest": "Diversified farm products and crop-rotation discussion", "season": "June–September"},
    ],
}


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 1)


def list_tourism_points(lat: Optional[float], lng: Optional[float], country: str) -> Dict[str, Any]:
    points = TOURISM_POINTS.get(country, TOURISM_POINTS["MDG"])
    enriched = []
    for p in points:
        item = dict(p)
        if lat is not None and lng is not None:
            item["distance_km_from_parcel"] = _haversine(lat, lng, p["lat"], p["lng"])
        enriched.append(item)
    enriched.sort(key=lambda x: x.get("distance_km_from_parcel", 0))
    return {
        "country": country,
        "points": enriched,
        "note": "Educational agro-tourism selection; bookings must be arranged directly with local guides or sites.",
    }


# ---------------------------------------------------------------------------
# 4. Parcel GPS validation
# ---------------------------------------------------------------------------
GEOBOX = {
    "MDG": {"lat_min": -14.6, "lat_max": -11.3, "lng_min": 47.4, "lng_max": 50.7,
            "reference_name": "Diana Region (Northern Madagascar)",
            "center": {"lat": -13.25, "lng": 49.0}},
    "LUX": {"lat_min": 49.40, "lat_max": 50.18, "lng_min": 5.72, "lng_max": 6.50,
            "reference_name": "Grand Duchy of Luxembourg",
            "center": {"lat": 49.77, "lng": 6.10}},
}


def gps_check(parcel: Any) -> Dict[str, Any]:
    country = getattr(parcel, "country", None) or "MDG"
    lat = getattr(parcel, "latitude", None)
    lng = getattr(parcel, "longitude", None)
    box = GEOBOX.get(country, GEOBOX["MDG"])

    issues: List[str] = []
    status = "ok"

    if lat is None or lng is None:
        status = "missing"
        issues.append("GPS coordinates missing: record a point at the center of the parcel.")
    else:
        if not (box["lat_min"] <= lat <= box["lat_max"] and box["lng_min"] <= lng <= box["lng_max"]):
            status = "out_of_box"
            issues.append(
                f"Point outside expected bounding box ({box['reference_name']}). Check units (decimal degrees), "
                f"latitude sign (negative for Madagascar), and the field reading."
            )
        if abs(lng - box["center"]["lng"]) > 0.6 or abs(lat - box["center"]["lat"]) > 1.2:
            issues.append("Point near the regional periphery: add a second coordinate or polygon to define the parcel.")
        if getattr(parcel, "slope_pct", None) is None:
            issues.append("Slope missing: an estimated slope improves anti-erosion species selection.")
        if getattr(parcel, "elevation_m", None) is None:
            issues.append("Elevation missing: record GPS altitude to refine climate tolerance checks.")

    if status == "ok" and issues:
        status = "warn"

    return {
        "status": status,
        "country": country,
        "coordinates": {"latitude": lat, "longitude": lng},
        "valid_range": box,
        "issues": issues,
        "suggestions": [
            "Use the geometric center of the parcel when a single reading is uncertain.",
            "Record 3 to 6 boundary points or a polygon for elongated or fragmented parcels.",
            "Retake the reading early in the morning with low cloud cover and enable GPS before entering the field.",
            "For large parcels, cross-check the GPS coordinate against orthophotography (Esri/NASA).",
        ],
        "reference_center": box["center"],
    }
