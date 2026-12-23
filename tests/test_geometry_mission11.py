"""
Mission 1.1-A — Parcel Geometry Foundation Tests

Covers:
1. WGS84 geodesic area & perimeter accuracy at 50°N (Luxembourg) and 13°S (Madagascar).
2. Polygons with interior holes (area subtraction + perimeter inclusion) and MultiPolygons.
3. Rejection of malformed, unclosed, self-intersecting, out-of-range, empty, degenerate,
   too-small (<0.01 ha), too-large (>50,000 ha), and overly complex (>5000 vertices) geometries.
4. Coordinate precision, deterministic SHA-256 hash, and honest centroid-only behavior.
5. API persistence round-trip (PUT/GET /api/parcels/{id}/geometry and POST /parcels with boundary).
6. Strict JWT authentication (401) and ownership/IDOR protection (403).
7. Reversible Alembic migration 0002 -> 0004 -> 0002 preserving existing parcels.
"""
from __future__ import annotations

import math
import os
import sqlite3
import uuid

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

from app.geometry import (
    MAX_TOTAL_VERTICES,
    WGS84_A,
    WGS84_E2,
    GeometryValidationError,
    validate_and_normalize_geojson,
    vincenty_distance_m,
)
from app.main import app

client = TestClient(app)


def _rect_at(lat0: float, lon0: float, dlat: float, dlon: float) -> dict:
    """Closed CCW WGS84 rectangle [lon, lat]."""
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [lon0, lat0],
                [lon0 + dlon, lat0],
                [lon0 + dlon, lat0 + dlat],
                [lon0, lat0 + dlat],
                [lon0, lat0],
            ]
        ],
    }


def _ellipsoidal_local_rect_area_ha(lat_center_deg: float, dlat_deg: float, dlon_deg: float) -> float:
    """Independent reference area using WGS84 meridional (M) and prime-vertical (N) radii."""
    phi = math.radians(lat_center_deg)
    sin2 = math.sin(phi) ** 2
    w = math.sqrt(1.0 - WGS84_E2 * sin2)
    M = WGS84_A * (1.0 - WGS84_E2) / (w ** 3)
    N = WGS84_A / w
    dy = M * math.radians(dlat_deg)
    dx = N * math.cos(phi) * math.radians(dlon_deg)
    return (dx * dy) / 10000.0


def _register_and_login(prefix: str) -> tuple[str, dict]:
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    password = "StrongPassword123!"
    r_reg = client.post("/api/auth/register", json={"email": email, "password": password})
    assert r_reg.status_code == 201, r_reg.text
    r_log = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r_log.status_code == 200, r_log.text
    token = r_log.json()["access_token"]
    return email, {"Authorization": f"Bearer {token}"}


def _alembic_cfg(db_url: str) -> Config:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg = Config(os.path.join(root, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(root, "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


# ---------------------------------------------------------------------
# 1. Scientific & Mathematical Geodesic Validation
# ---------------------------------------------------------------------

def test_geodesic_area_and_perimeter_at_luxembourg_50n():
    """Verify ellipsoidal area & perimeter at ~50°N (Luxembourg)."""
    poly = _rect_at(50.0, 6.0, 0.005, 0.005)
    res = validate_and_normalize_geojson(poly, source="user_drawn")
    ref_area_ha = _ellipsoidal_local_rect_area_ha(50.0025, 0.005, 0.005)

    # Tolerance < 0.1% compared to independent WGS84 M/N approximation
    assert abs(res.area_ha - ref_area_ha) / ref_area_ha < 0.001
    # Check perimeter directly against independent edge sum (~1830 m)
    expected_p = (
        vincenty_distance_m(6.0, 50.0, 6.005, 50.0)
        + vincenty_distance_m(6.005, 50.0, 6.005, 50.005)
        + vincenty_distance_m(6.005, 50.005, 6.0, 50.005)
        + vincenty_distance_m(6.0, 50.005, 6.0, 50.0)
    )
    assert abs(res.perimeter_m - expected_p) < 0.05
    assert 50.002 <= res.centroid_lat <= 50.003
    assert 6.002 <= res.centroid_lon <= 6.003


def test_geodesic_area_and_perimeter_at_madagascar_13s():
    """Verify ellipsoidal area & perimeter at ~13°S (Madagascar - Diana)."""
    poly = _rect_at(-13.0, 49.0, 0.005, 0.005)
    res = validate_and_normalize_geojson(poly, source="imported_geojson")
    ref_area_ha = _ellipsoidal_local_rect_area_ha(-12.9975, 0.005, 0.005)

    assert abs(res.area_ha - ref_area_ha) / ref_area_ha < 0.001
    # Same degree delta at 13°S must be ~1.5x larger than at 50°N due to cos(lat)
    lux_res = validate_and_normalize_geojson(_rect_at(50.0, 6.0, 0.005, 0.005))
    assert res.area_ha > lux_res.area_ha * 1.45
    assert -12.998 <= res.centroid_lat <= -12.997


def test_polygon_with_hole_subtracts_area_and_includes_hole_perimeter():
    """Exterior 0.01° x 0.01° with 0.002° x 0.002° interior hole at 13°S."""
    outer = [
        [49.0, -13.0],
        [49.01, -13.0],
        [49.01, -12.99],
        [49.0, -12.99],
        [49.0, -13.0],
    ]
    hole = [
        [49.004, -12.996],
        [49.004, -12.994],
        [49.006, -12.994],
        [49.006, -12.996],
        [49.004, -12.996],
    ]
    no_hole = validate_and_normalize_geojson({"type": "Polygon", "coordinates": [outer]})
    hole_only = validate_and_normalize_geojson(
        {"type": "Polygon", "coordinates": [list(reversed(hole))]}
    )
    with_hole = validate_and_normalize_geojson({"type": "Polygon", "coordinates": [outer, hole]})

    assert abs(with_hole.area_ha - (no_hole.area_ha - hole_only.area_ha)) < 0.01
    assert with_hole.perimeter_m > with_hole.exterior_perimeter_m
    assert abs(with_hole.perimeter_m - (no_hole.perimeter_m + hole_only.perimeter_m)) < 0.05


def test_multipolygon_and_canonical_hash_precision():
    """MultiPolygon aggregates area/perimeter; rounding & SHA-256 hash are deterministic."""
    p1 = _rect_at(49.6, 6.1, 0.002, 0.002)["coordinates"]
    p2 = _rect_at(49.605, 6.105, 0.002, 0.002)["coordinates"]
    mp = {"type": "MultiPolygon", "coordinates": [p1, p2]}

    r1 = validate_and_normalize_geojson(mp, source="imported_geojson")
    # Small jitter below 1e-8 degree must round to identical canonical hash
    mp_jitter = {
        "type": "MultiPolygon",
        "coordinates": [
            [[[c[0] + 1e-9, c[1] - 1e-9] for c in ring] for ring in p1],
            p2,
        ],
    }
    r2 = validate_and_normalize_geojson(mp_jitter, source="imported_geojson")
    assert r1.geometry_hash == r2.geometry_hash
    assert r1.geometry_type == "MultiPolygon"
    assert r1.vertex_count == 8


# ---------------------------------------------------------------------
# 2. Invalid & Boundary Geometry Rejection
# ---------------------------------------------------------------------

@pytest.mark.parametrize(
    "label,payload,match",
    [
        ("wrong_type_point", {"type": "Point", "coordinates": [6.1, 49.6]}, "Unsupported GeoJSON"),
        ("missing_coords", {"type": "Polygon"}, "missing the 'coordinates'"),
        ("empty_rings", {"type": "Polygon", "coordinates": []}, "at least one exterior"),
        (
            "too_few_positions",
            {"type": "Polygon", "coordinates": [[[6.0, 50.0], [6.01, 50.0], [6.0, 50.0]]]},
            "at least 4",
        ),
        (
            "unclosed_ring",
            {"type": "Polygon", "coordinates": [[[6.0, 50.0], [6.01, 50.0], [6.01, 50.01], [6.0, 50.01]]]},
            "not closed",
        ),
        (
            "self_intersecting_bowtie",
            {
                "type": "Polygon",
                "coordinates": [[[6.0, 50.0], [6.01, 50.01], [6.01, 50.0], [6.0, 50.01], [6.0, 50.0]]],
            },
            "Invalid polygon topology",
        ),
        (
            "lon_out_of_bounds",
            {"type": "Polygon", "coordinates": [[[181.0, 50.0], [181.01, 50.0], [181.01, 50.01], [181.0, 50.0]]]},
            "out of WGS84 bounds",
        ),
        (
            "lat_out_of_bounds",
            {"type": "Polygon", "coordinates": [[[6.0, -91.0], [6.01, -91.0], [6.01, -90.99], [6.0, -91.0]]]},
            "out of WGS84 bounds",
        ),
        (
            "too_small_under_0_01_ha",
            _rect_at(49.6, 6.1, 0.00001, 0.00001),
            "below the minimum allowed",
        ),
        (
            "too_large_over_50000_ha",
            _rect_at(49.0, 5.5, 0.5, 0.5),
            "exceeds the maximum allowed",
        ),
        (
            "non_numeric_coord",
            {"type": "Polygon", "coordinates": [[["bad", 50.0], [6.01, 50.0], [6.01, 50.01], ["bad", 50.0]]]},
            "Non-numeric",
        ),
    ],
)
def test_invalid_geometries_rejected(label, payload, match):
    with pytest.raises(GeometryValidationError, match=match):
        validate_and_normalize_geojson(payload)


def test_excessive_vertex_count_rejected():
    """Guard against resource exhaustion (> MAX_TOTAL_VERTICES vertices)."""
    n = MAX_TOTAL_VERTICES + 10
    ring = []
    for i in range(n):
        angle = 2.0 * math.pi * i / n
        ring.append([6.1 + 0.005 * math.cos(angle), 49.6 + 0.005 * math.sin(angle)])
    ring.append(ring[0])
    with pytest.raises(GeometryValidationError, match="exceeding the maximum allowed"):
        validate_and_normalize_geojson({"type": "Polygon", "coordinates": [ring]})


def test_invalid_geometry_source_rejected():
    with pytest.raises(GeometryValidationError, match="Invalid geometry source"):
        validate_and_normalize_geojson(_rect_at(49.6, 6.1, 0.002, 0.002), source="satellite_auto")


# ---------------------------------------------------------------------
# 3. API Integration, Persistence & Security (401 / 403 / 400)
# ---------------------------------------------------------------------

def test_parcel_geometry_api_auth_idor_and_roundtrip():
    _, headers_a = _register_and_login("geom_owner_a")
    _, headers_b = _register_and_login("geom_other_b")

    # 1. Create parcel WITHOUT geometry -> GET must report centroid_only (no invented polygon)
    r_create = client.post(
        "/api/parcels",
        headers=headers_a,
        json={"name": "Luxembourg Test Field", "latitude": 49.6116, "longitude": 6.1319, "area_ha": 2.0},
    )
    assert r_create.status_code == 201, r_create.text
    parcel_id = r_create.json()["id"]
    assert r_create.json()["has_geometry"] is False
    assert r_create.json()["boundary_geojson"] is None

    r_get_empty = client.get(f"/api/parcels/{parcel_id}/geometry", headers=headers_a)
    assert r_get_empty.status_code == 200
    body_empty = r_get_empty.json()
    assert body_empty["has_geometry"] is False
    assert body_empty["geometry"] is None
    assert body_empty["geometry_source"] == "centroid_only"
    assert body_empty["provenance"]["status"] == "UNAVAILABLE"

    # 2. Unauthenticated requests -> 401
    poly = _rect_at(49.610, 6.130, 0.003, 0.004)
    assert client.get(f"/api/parcels/{parcel_id}/geometry").status_code == 401
    assert client.put(f"/api/parcels/{parcel_id}/geometry", json={"geometry": poly}).status_code == 401

    # 3. Foreign user B -> 403 (IDOR protection)
    assert client.get(f"/api/parcels/{parcel_id}/geometry", headers=headers_b).status_code == 403
    assert (
        client.put(f"/api/parcels/{parcel_id}/geometry", headers=headers_b, json={"geometry": poly}).status_code
        == 403
    )

    # 4. Invalid bowtie polygon -> 400
    bowtie = {
        "type": "Polygon",
        "coordinates": [[[6.13, 49.61], [6.134, 49.613], [6.134, 49.61], [6.13, 49.613], [6.13, 49.61]]],
    }
    r_bad = client.put(
        f"/api/parcels/{parcel_id}/geometry",
        headers=headers_a,
        json={"geometry": bowtie, "source": "user_drawn"},
    )
    assert r_bad.status_code == 400

    # 5. Valid PUT -> persists geometry, updates centroid, area_ha, perimeter_m, provenance=REAL
    r_put = client.put(
        f"/api/parcels/{parcel_id}/geometry",
        headers=headers_a,
        json={"geometry": poly, "source": "user_drawn"},
    )
    assert r_put.status_code == 200, r_put.text
    put_data = r_put.json()
    assert put_data["has_geometry"] is True
    assert put_data["geometry_source"] == "user_drawn"
    assert put_data["area_ha"] > 9.0
    assert put_data["perimeter_m"] > 1200.0
    assert put_data["geometry_hash"] is not None
    assert put_data["provenance"]["status"] == "REAL"

    # 6. GET round-trip matches persisted polygon & parcel list/detail reflects updated fields
    r_get = client.get(f"/api/parcels/{parcel_id}/geometry", headers=headers_a)
    assert r_get.status_code == 200
    assert r_get.json()["geometry"] == put_data["geometry"]
    assert r_get.json()["geometry_hash"] == put_data["geometry_hash"]

    r_detail = client.get(f"/api/parcels/{parcel_id}", headers=headers_a)
    assert r_detail.status_code == 200
    assert r_detail.json()["has_geometry"] is True
    assert r_detail.json()["perimeter_m"] == put_data["perimeter_m"]
    assert abs(r_detail.json()["latitude"] - put_data["centroid"]["latitude"]) < 1e-6


def test_create_parcel_with_optional_boundary_geojson():
    """POST /api/parcels persists optional boundary_geojson atomically."""
    _, headers = _register_and_login("geom_create")
    poly = _rect_at(-12.280, 49.290, 0.002, 0.002)
    r = client.post(
        "/api/parcels",
        headers=headers,
        json={
            "name": "Diana Vanilla Plot",
            "latitude": -12.280,
            "longitude": 49.290,
            "boundary_geojson": poly,
            "geometry_source": "imported_geojson",
        },
    )
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["country"] == "MDG"
    assert data["has_geometry"] is True
    assert data["geometry_source"] == "imported_geojson"
    assert data["perimeter_m"] > 800.0
    assert data["area_ha"] > 4.0


# ---------------------------------------------------------------------
# 4. Reversible Alembic Migration 0002 -> 0004 -> 0002
# ---------------------------------------------------------------------

def test_alembic_0004_upgrade_and_downgrade_preserves_existing_parcels(tmp_path):
    """Ensure 0004 adds nullable columns cleanly and downgrades back to 0002 without data loss."""
    db_file = tmp_path / "geom_migration.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    cfg = _alembic_cfg(db_url)

    # Upgrade to 0002 and insert a historical parcel without user_id or geometry
    command.upgrade(cfg, "0002_parcel_photo_metadata")
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        "INSERT INTO parcels (id, name, latitude, longitude, country, area_ha) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        ("hist-1", "Historical Parcel", -12.2794, 49.2914, "MDG", 5.0),
    )
    conn.commit()
    conn.close()

    # Upgrade to 0004
    command.upgrade(cfg, "0004_parcel_geometry_geojson")
    eng = create_engine(db_url)
    cols = {c["name"]: c for c in inspect(eng).get_columns("parcels")}
    for col_name in ("boundary_geojson", "perimeter_m", "geometry_source", "geometry_hash"):
        assert col_name in cols
        assert cols[col_name]["nullable"] is True
    eng.dispose()

    conn = sqlite3.connect(str(db_file))
    row = conn.execute(
        "SELECT id, name, user_id, boundary_geojson, perimeter_m FROM parcels WHERE id = 'hist-1'"
    ).fetchone()
    conn.close()
    assert row == ("hist-1", "Historical Parcel", None, None, None)

    # Downgrade cleanly back to 0002 while keeping the historical parcel
    command.downgrade(cfg, "0002_parcel_photo_metadata")
    eng = create_engine(db_url)
    cols_after = {c["name"] for c in inspect(eng).get_columns("parcels")}
    assert "boundary_geojson" not in cols_after
    assert "perimeter_m" not in cols_after
    eng.dispose()

    conn = sqlite3.connect(str(db_file))
    count = conn.execute("SELECT COUNT(*) FROM parcels WHERE id = 'hist-1'").fetchone()[0]
    conn.close()
    assert count == 1
