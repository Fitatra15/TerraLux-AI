"""
TerraLux AI — Parcel Geometry Validation & Geodesic Calculation Engine (Mission 1.1-A)

Provides:
- Strict RFC 7946 GeoJSON validation for Polygon and MultiPolygon in WGS84 (EPSG:4326, [lon, lat]).
- Topological validation via Shapely (self-intersections, holes, ring closure, degeneracy).
- Resource-exhaustion guards (vertex, ring, and polygon count limits).
- WGS84 ellipsoidal geodesic area (hectares) via authalic latitude projection (exact on
  the WGS84 surface-area-preserving sphere, with hole subtraction).
- WGS84 ellipsoidal geodesic perimeter (meters) via Vincenty's inverse formula.
- Deterministic canonical rounding (7 decimal places ~ 1.1 cm) and SHA-256 geometry hash.
- Honest provenance metadata using TerraLux's canonical DataStatus enum.

No synthetic polygons are ever invented from centroid point coordinates.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from shapely.geometry import shape
from shapely.validation import explain_validity

from app.provenance import DataStatus, ProvenanceRecord, build_provenance

# =====================================================================
# Scientific & Safety Limits
# =====================================================================
WGS84_A = 6378137.0  # Semi-major axis (m)
WGS84_F = 1.0 / 298.257223563  # Flattening
WGS84_B = WGS84_A * (1.0 - WGS84_F)  # Semi-minor axis (m)
WGS84_E2 = 2.0 * WGS84_F - WGS84_F * WGS84_F  # First eccentricity squared
WGS84_E = math.sqrt(WGS84_E2)

# Exact WGS84 authalic sphere radius R_A (m)
_QP = (1.0 - WGS84_E2) * (
    1.0 / (1.0 - WGS84_E2)
    - (1.0 / (2.0 * WGS84_E)) * math.log((1.0 - WGS84_E) / (1.0 + WGS84_E))
)
WGS84_AUTHALIC_RADIUS_M = WGS84_A * math.sqrt(_QP / 2.0)

COORD_PRECISION_DECIMALS = 7  # ~1.1 cm at equator
CENTROID_PRECISION_DECIMALS = 6  # ~11 cm at equator
AREA_DECIMALS = 4  # 0.0001 ha = 1 m²
PERIMETER_DECIMALS = 2  # 0.01 m = 1 cm

MAX_TOTAL_VERTICES = 5000
MAX_RINGS_PER_POLYGON = 50
MAX_POLYGONS_IN_MULTI = 50
MIN_AREA_HA = 0.01  # 100 m²
MAX_AREA_HA = 50000.0  # 500 km²

ALLOWED_GEOMETRY_TYPES = ("Polygon", "MultiPolygon")
ALLOWED_GEOMETRY_SOURCES = ("user_drawn", "imported_geojson")

CALCULATION_METHOD = (
    "WGS84 authalic-sphere ellipsoidal area (Chamberlain-Duquette ring integral with "
    "exact WGS84 authalic latitude and hole subtraction) + Vincenty inverse geodesic "
    "perimeter (ellipsoid WGS84, EPSG:4326)"
)
CALCULATION_VERSION = "geometry-wgs84-v1"

GEOMETRY_LIMITATIONS: List[str] = [
    "Surface and perimeter are computed on the WGS84 reference ellipsoid without local DEM terrain slope correction.",
    "Area calculation uses authalic latitude projection on the WGS84 ellipsoid; sub-0.01% approximation error may apply for edges exceeding ~50 km.",
    "Perimeter includes exterior and interior hole rings (consistent with PostGIS ST_Perimeter).",
    "For concave polygons or MultiPolygons, the geometric centroid may fall outside the parcel boundary.",
]


class GeometryValidationError(ValueError):
    """Raised when a submitted GeoJSON parcel geometry is invalid or exceeds safety limits."""


@dataclass(frozen=True)
class ValidatedGeometry:
    """Normalized, validated parcel geometry and derived geodesic metrics."""

    geojson: Dict[str, Any]
    geometry_type: str
    source: str
    area_ha: float
    perimeter_m: float
    exterior_perimeter_m: float
    centroid_lat: float
    centroid_lon: float
    bbox: List[float]  # [min_lon, min_lat, max_lon, max_lat]
    vertex_count: int
    ring_count: int
    geometry_hash: str


# =====================================================================
# WGS84 Geodesic Math (pure Python, zero extra dependencies)
# =====================================================================

def _authalic_sin_lat(lat_deg: float) -> float:
    """Returns sin(beta), where beta is the exact WGS84 authalic latitude."""
    phi = math.radians(lat_deg)
    sin_phi = math.sin(phi)
    esin = WGS84_E * sin_phi
    # Clamp slightly to avoid log(0) at exact poles
    esin = max(-0.999999999999, min(0.999999999999, esin))
    q = (1.0 - WGS84_E2) * (
        sin_phi / (1.0 - esin * esin)
        - (1.0 / (2.0 * WGS84_E)) * math.log((1.0 - esin) / (1.0 + esin))
    )
    return max(-1.0, min(1.0, q / _QP))


def _ring_area_m2(ring: List[List[float]]) -> float:
    """
    Unsigned geodesic area (m²) of a closed WGS84 ring [lon, lat] using
    the Chamberlain-Duquette formula projected onto the WGS84 authalic sphere.
    """
    n = len(ring)
    if n < 4:
        return 0.0
    total = 0.0
    for i in range(n - 1):
        lon1, lat1 = ring[i][0], ring[i][1]
        lon2, lat2 = ring[i + 1][0], ring[i + 1][1]
        dlon = math.radians(lon2 - lon1)
        # Wrap delta lon safely to (-pi, pi]
        if dlon > math.pi:
            dlon -= 2.0 * math.pi
        elif dlon <= -math.pi:
            dlon += 2.0 * math.pi
        total += dlon * (2.0 + _authalic_sin_lat(lat1) + _authalic_sin_lat(lat2))
    r2 = WGS84_AUTHALIC_RADIUS_M * WGS84_AUTHALIC_RADIUS_M
    return abs(total * r2 / 2.0)


def _haversine_distance_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Fallback spherical distance (m) for nearly antipodal degenerate segments."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    )
    return 2.0 * WGS84_AUTHALIC_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def vincenty_distance_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """
    Exact WGS84 ellipsoidal distance (m) between two [lon, lat] points using
    Vincenty's inverse formula (~0.5 mm accuracy).
    """
    if lon1 == lon2 and lat1 == lat2:
        return 0.0

    U1 = math.atan((1.0 - WGS84_F) * math.tan(math.radians(lat1)))
    U2 = math.atan((1.0 - WGS84_F) * math.tan(math.radians(lat2)))
    L = math.radians(lon2 - lon1)
    sinU1, cosU1 = math.sin(U1), math.cos(U1)
    sinU2, cosU2 = math.sin(U2), math.cos(U2)

    lam = L
    for _ in range(200):
        sin_lam = math.sin(lam)
        cos_lam = math.cos(lam)
        sin_sigma = math.sqrt(
            (cosU2 * sin_lam) ** 2
            + (cosU1 * sinU2 - sinU1 * cosU2 * cos_lam) ** 2
        )
        if sin_sigma == 0.0:
            return 0.0
        cos_sigma = sinU1 * sinU2 + cosU1 * cosU2 * cos_lam
        sigma = math.atan2(sin_sigma, cos_sigma)
        sin_alpha = cosU1 * cosU2 * sin_lam / sin_sigma
        cos2_alpha = 1.0 - sin_alpha * sin_alpha
        if cos2_alpha == 0.0:
            cos_2sigma_m = 0.0
        else:
            cos_2sigma_m = cos_sigma - 2.0 * sinU1 * sinU2 / cos2_alpha
        C = (WGS84_F / 16.0) * cos2_alpha * (4.0 + WGS84_F * (4.0 - 3.0 * cos2_alpha))
        lam_prev = lam
        lam = L + (1.0 - C) * WGS84_F * sin_alpha * (
            sigma
            + C * sin_sigma * (cos_2sigma_m + C * cos_sigma * (-1.0 + 2.0 * cos_2sigma_m ** 2))
        )
        if abs(lam - lam_prev) < 1e-12:
            u2 = cos2_alpha * (WGS84_A * WGS84_A - WGS84_B * WGS84_B) / (WGS84_B * WGS84_B)
            A = 1.0 + (u2 / 16384.0) * (4096.0 + u2 * (-768.0 + u2 * (320.0 - 175.0 * u2)))
            B = (u2 / 1024.0) * (256.0 + u2 * (-128.0 + u2 * (74.0 - 47.0 * u2)))
            delta_sigma = B * sin_sigma * (
                cos_2sigma_m
                + (B / 4.0) * (
                    cos_sigma * (-1.0 + 2.0 * cos_2sigma_m ** 2)
                    - (B / 6.0)
                    * cos_2sigma_m
                    * (-3.0 + 4.0 * sin_sigma ** 2)
                    * (-3.0 + 4.0 * cos_2sigma_m ** 2)
                )
            )
            return WGS84_B * A * (sigma - delta_sigma)

    # Rare nearly-antipodal fallback
    return _haversine_distance_m(lon1, lat1, lon2, lat2)


def _ring_perimeter_m(ring: List[List[float]]) -> float:
    """Geodesic perimeter (m) of a closed WGS84 ring [lon, lat]."""
    total = 0.0
    for i in range(len(ring) - 1):
        p1, p2 = ring[i], ring[i + 1]
        total += vincenty_distance_m(p1[0], p1[1], p2[0], p2[1])
    return total


# =====================================================================
# Coordinate & GeoJSON Validation
# =====================================================================

def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def _validate_position(pos: Any, ring_idx: int, pos_idx: int) -> List[float]:
    if not isinstance(pos, (list, tuple)) or len(pos) < 2:
        raise GeometryValidationError(
            f"Invalid coordinate at ring {ring_idx}, position {pos_idx}: expected [longitude, latitude]."
        )
    lon, lat = pos[0], pos[1]
    if not _is_finite_number(lon) or not _is_finite_number(lat):
        raise GeometryValidationError(
            f"Non-numeric or non-finite coordinate at ring {ring_idx}, position {pos_idx}."
        )
    lon_f = float(lon)
    lat_f = float(lat)
    if lon_f < -180.0 or lon_f > 180.0:
        raise GeometryValidationError(
            f"Longitude {lon_f} out of WGS84 bounds [-180, 180] at ring {ring_idx}, position {pos_idx}."
        )
    if lat_f < -90.0 or lat_f > 90.0:
        raise GeometryValidationError(
            f"Latitude {lat_f} out of WGS84 bounds [-90, 90] at ring {ring_idx}, position {pos_idx}."
        )
    return [round(lon_f, COORD_PRECISION_DECIMALS), round(lat_f, COORD_PRECISION_DECIMALS)]


def _validate_ring(raw_ring: Any, ring_idx: int) -> List[List[float]]:
    if not isinstance(raw_ring, (list, tuple)):
        raise GeometryValidationError(f"Ring {ring_idx} must be an array of [lon, lat] positions.")
    if len(raw_ring) < 4:
        raise GeometryValidationError(
            f"Ring {ring_idx} has only {len(raw_ring)} positions; a valid closed linear ring requires at least 4."
        )
    coords = [_validate_position(p, ring_idx, i) for i, p in enumerate(raw_ring)]
    if coords[0] != coords[-1]:
        raise GeometryValidationError(
            f"Ring {ring_idx} is not closed: the first position {coords[0]} must equal the last position {coords[-1]}."
        )
    lons = [p[0] for p in coords]
    if max(lons) - min(lons) > 180.0:
        raise GeometryValidationError(
            f"Ring {ring_idx} spans more than 180 degrees of longitude (antimeridian crossing is not supported)."
        )
    return coords


def _validate_polygon_coords(
    raw_rings: Any,
    poly_label: str,
) -> Tuple[List[List[List[float]]], int]:
    if not isinstance(raw_rings, (list, tuple)) or len(raw_rings) == 0:
        raise GeometryValidationError(f"{poly_label} must contain at least one exterior linear ring.")
    if len(raw_rings) > MAX_RINGS_PER_POLYGON:
        raise GeometryValidationError(
            f"{poly_label} has {len(raw_rings)} rings, exceeding the maximum allowed ({MAX_RINGS_PER_POLYGON})."
        )
    norm_rings: List[List[List[float]]] = []
    vertex_count = 0
    for idx, raw_ring in enumerate(raw_rings):
        ring = _validate_ring(raw_ring, idx)
        norm_rings.append(ring)
        # Count distinct ring vertices (excluding closing repeat)
        vertex_count += len(ring) - 1
    return norm_rings, vertex_count


def validate_and_normalize_geojson(
    geojson: Any,
    source: str = "user_drawn",
) -> ValidatedGeometry:
    """
    Validates an RFC 7946 GeoJSON Polygon or MultiPolygon (EPSG:4326 [lon, lat]),
    checks topology via Shapely, enforces area and complexity limits, and computes
    geodesic area (ha), perimeter (m), centroid, bbox, and canonical SHA-256 hash.
    """
    if source not in ALLOWED_GEOMETRY_SOURCES:
        raise GeometryValidationError(
            f"Invalid geometry source '{source}'. Expected one of: {', '.join(ALLOWED_GEOMETRY_SOURCES)}."
        )

    if not isinstance(geojson, dict):
        raise GeometryValidationError("Geometry payload must be a valid GeoJSON object.")

    geom_type = geojson.get("type")
    if geom_type not in ALLOWED_GEOMETRY_TYPES:
        raise GeometryValidationError(
            f"Unsupported GeoJSON geometry type '{geom_type}'. Only Polygon and MultiPolygon are allowed."
        )

    raw_coords = geojson.get("coordinates")
    if raw_coords is None:
        raise GeometryValidationError("GeoJSON geometry is missing the 'coordinates' field.")

    total_vertices = 0
    total_rings = 0
    polygons_coords: List[List[List[List[float]]]] = []

    if geom_type == "Polygon":
        norm_rings, vcount = _validate_polygon_coords(raw_coords, "Polygon")
        polygons_coords.append(norm_rings)
        total_vertices = vcount
        total_rings = len(norm_rings)
        normalized_geojson: Dict[str, Any] = {
            "type": "Polygon",
            "coordinates": norm_rings,
        }
    else:
        if not isinstance(raw_coords, (list, tuple)) or len(raw_coords) == 0:
            raise GeometryValidationError("MultiPolygon must contain at least one polygon.")
        if len(raw_coords) > MAX_POLYGONS_IN_MULTI:
            raise GeometryValidationError(
                f"MultiPolygon contains {len(raw_coords)} polygons, exceeding the maximum allowed ({MAX_POLYGONS_IN_MULTI})."
            )
        norm_multi: List[List[List[List[float]]]] = []
        for p_idx, raw_poly in enumerate(raw_coords):
            norm_rings, vcount = _validate_polygon_coords(raw_poly, f"MultiPolygon[{p_idx}]")
            norm_multi.append(norm_rings)
            polygons_coords.append(norm_rings)
            total_vertices += vcount
            total_rings += len(norm_rings)
        normalized_geojson = {
            "type": "MultiPolygon",
            "coordinates": norm_multi,
        }

    if total_vertices > MAX_TOTAL_VERTICES:
        raise GeometryValidationError(
            f"Geometry has {total_vertices} vertices, exceeding the maximum allowed ({MAX_TOTAL_VERTICES})."
        )

    # Topological validation via Shapely
    try:
        shapely_geom = shape(normalized_geojson)
    except Exception as exc:
        raise GeometryValidationError(f"Malformed GeoJSON geometry: {exc}") from exc

    if shapely_geom.is_empty:
        raise GeometryValidationError("Geometry is empty.")
    if shapely_geom.geom_type not in ALLOWED_GEOMETRY_TYPES:
        raise GeometryValidationError(
            f"Resolved geometry type '{shapely_geom.geom_type}' is not supported; expected Polygon or MultiPolygon."
        )
    if not shapely_geom.is_valid:
        reason = explain_validity(shapely_geom)
        raise GeometryValidationError(f"Invalid polygon topology: {reason}.")

    # Geodesic area (subtract interior hole areas) and perimeter (sum all rings)
    area_m2 = 0.0
    exterior_perim_m = 0.0
    total_perim_m = 0.0
    for poly_rings in polygons_coords:
        ext_area = _ring_area_m2(poly_rings[0])
        hole_area = sum(_ring_area_m2(h) for h in poly_rings[1:])
        net_area = ext_area - hole_area
        if net_area <= 0.0:
            raise GeometryValidationError("Polygon has zero or negative effective area.")
        area_m2 += net_area
        ext_p = _ring_perimeter_m(poly_rings[0])
        hole_p = sum(_ring_perimeter_m(h) for h in poly_rings[1:])
        exterior_perim_m += ext_p
        total_perim_m += ext_p + hole_p

    area_ha = area_m2 / 10000.0
    if area_ha < MIN_AREA_HA:
        raise GeometryValidationError(
            f"Computed area ({area_ha:.4f} ha) is below the minimum allowed parcel size ({MIN_AREA_HA} ha / 100 m²)."
        )
    if area_ha > MAX_AREA_HA:
        raise GeometryValidationError(
            f"Computed area ({area_ha:.2f} ha) exceeds the maximum allowed parcel size ({MAX_AREA_HA:.0f} ha)."
        )

    centroid = shapely_geom.centroid
    minx, miny, maxx, maxy = shapely_geom.bounds

    canonical_json = json.dumps(normalized_geojson, sort_keys=True, separators=(",", ":"))
    geometry_hash = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()

    return ValidatedGeometry(
        geojson=normalized_geojson,
        geometry_type=geom_type,
        source=source,
        area_ha=round(area_ha, AREA_DECIMALS),
        perimeter_m=round(total_perim_m, PERIMETER_DECIMALS),
        exterior_perimeter_m=round(exterior_perim_m, PERIMETER_DECIMALS),
        centroid_lat=round(float(centroid.y), CENTROID_PRECISION_DECIMALS),
        centroid_lon=round(float(centroid.x), CENTROID_PRECISION_DECIMALS),
        bbox=[
            round(float(minx), COORD_PRECISION_DECIMALS),
            round(float(miny), COORD_PRECISION_DECIMALS),
            round(float(maxx), COORD_PRECISION_DECIMALS),
            round(float(maxy), COORD_PRECISION_DECIMALS),
        ],
        vertex_count=total_vertices,
        ring_count=total_rings,
        geometry_hash=geometry_hash,
    )


def inspect_stored_geometry(
    boundary_geojson: Optional[Dict[str, Any]],
    geometry_source: Optional[str],
    fallback_lat: float,
    fallback_lon: float,
    fallback_area_ha: Optional[float],
    stored_perimeter_m: Optional[float],
    stored_hash: Optional[str],
) -> Dict[str, Any]:
    """
    Builds a consistent API dictionary describing a parcel's persisted geometry.
    Never invents a polygon when `boundary_geojson` is absent.
    """
    if not boundary_geojson:
        prov: ProvenanceRecord = build_provenance(
            source="None (parcel centroid coordinates only)",
            status=DataStatus.UNAVAILABLE,
            method="No persisted GeoJSON boundary; no polygon synthesized from point coordinates",
            resolution=None,
            geographic_coverage=f"Point ({fallback_lat:.6f}, {fallback_lon:.6f})",
            uncertainty="Parcel boundary unknown; area_ha is user-declared or default estimate.",
            limitations=[
                "No GeoJSON polygon boundary is saved for this parcel.",
                "Satellite pixel masking and exact parcel-level spatial extraction require a saved boundary.",
            ],
            model_or_method_version=CALCULATION_VERSION,
        )
        return {
            "has_geometry": False,
            "geometry": None,
            "geometry_source": "centroid_only",
            "area_ha": float(fallback_area_ha) if fallback_area_ha is not None else None,
            "perimeter_m": None,
            "centroid": {"latitude": float(fallback_lat), "longitude": float(fallback_lon)},
            "bbox": None,
            "vertex_count": 0,
            "geometry_hash": None,
            "calculation_method": CALCULATION_METHOD,
            "limitations": [
                "No GeoJSON polygon boundary is stored for this parcel.",
                "Draw or import a boundary polygon to enable accurate spatial area and perimeter calculation.",
            ],
            "provenance": prov.model_dump(),
        }

    try:
        validated = validate_and_normalize_geojson(
            boundary_geojson,
            source=geometry_source if geometry_source in ALLOWED_GEOMETRY_SOURCES else "imported_geojson",
        )
        bbox = validated.bbox
        vertex_count = validated.vertex_count
        geometry_hash = stored_hash or validated.geometry_hash
        perimeter_m = stored_perimeter_m if stored_perimeter_m is not None else validated.perimeter_m
        area_ha = float(fallback_area_ha) if fallback_area_ha is not None else validated.area_ha
        centroid = {
            "latitude": validated.centroid_lat,
            "longitude": validated.centroid_lon,
        }
        repro = {
            "crs": "EPSG:4326",
            "geometry_type": validated.geometry_type,
            "ring_count": validated.ring_count,
            "vertex_count": validated.vertex_count,
            "exterior_perimeter_m": validated.exterior_perimeter_m,
            "geometry_hash": geometry_hash,
        }
    except GeometryValidationError:
        bbox = None
        vertex_count = 0
        geometry_hash = stored_hash
        perimeter_m = stored_perimeter_m
        area_ha = float(fallback_area_ha) if fallback_area_ha is not None else None
        centroid = {"latitude": float(fallback_lat), "longitude": float(fallback_lon)}
        repro = {"warning": "Stored geometry failed current validation rules."}

    effective_source = geometry_source or "imported_geojson"
    prov = build_provenance(
        source=f"User-supplied GeoJSON boundary ({effective_source})",
        status=DataStatus.REAL,
        method=CALCULATION_METHOD,
        resolution="Vector coordinates rounded to 7 decimal degrees (~1.1 cm at equator)",
        geographic_coverage=f"EPSG:4326 bbox {bbox}" if bbox else "EPSG:4326 parcel polygon",
        uncertainty="Boundary positional accuracy depends on user tracing, basemap imagery, or imported GPS/survey source.",
        limitations=GEOMETRY_LIMITATIONS,
        model_or_method_version=CALCULATION_VERSION,
        reproducibility=repro,
    )
    return {
        "has_geometry": True,
        "geometry": boundary_geojson,
        "geometry_source": effective_source,
        "area_ha": round(area_ha, AREA_DECIMALS) if area_ha is not None else None,
        "perimeter_m": round(float(perimeter_m), PERIMETER_DECIMALS) if perimeter_m is not None else None,
        "centroid": centroid,
        "bbox": bbox,
        "vertex_count": vertex_count,
        "geometry_hash": geometry_hash,
        "calculation_method": CALCULATION_METHOD,
        "limitations": list(GEOMETRY_LIMITATIONS),
        "provenance": prov.model_dump(),
    }
