"""
TerraLux AI — Parcel-Level Spatial Rasterization & Masking (Mission 1.1-B)

Lightweight pure-NumPy + Shapely 2.x (GEOS) parcel rasterization reusing Mission 1.1-A's
``validate_and_normalize_geojson`` without adding GDAL or rasterio.

Supports:
- RFC 7946 ``Polygon`` (including interior holes) and ``MultiPolygon`` in EPSG:4326.
- ``pixel_center`` policy (default): pixel included iff its center (lon, lat) is strictly
  covered inside the polygon (GEOS ``contains_xy``). Exterior pixels are excluded and holes
  are excluded automatically.
- ``all_touched`` policy (optional): pixel included iff any part of the pixel cell rectangle
  intersects the prepared polygon. Useful for diagnostic comparison; may include mixed edge pixels.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Literal, Optional, Tuple

import numpy as np
import shapely
from shapely.geometry import box, shape

from app.eo.indices import MAX_RASTER_PIXELS, SpectralInputError
from app.geometry import GeometryValidationError, validate_and_normalize_geojson

MaskPolicy = Literal["pixel_center", "all_touched"]


@dataclass(frozen=True)
class RasterGrid:
    """North-up georeferenced 2D grid in EPSG:4326 (row 0 = northernmost edge)."""

    height: int
    width: int
    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float
    crs: str = "EPSG:4326"
    resolution_m: Optional[float] = None

    def __post_init__(self) -> None:
        if self.height <= 0 or self.width <= 0:
            raise SpectralInputError(f"Grid dimensions must be positive; got ({self.height}, {self.width}).")
        if self.height * self.width > MAX_RASTER_PIXELS:
            raise SpectralInputError(
                f"Grid size ({self.height}x{self.width}) exceeds MAX_RASTER_PIXELS ({MAX_RASTER_PIXELS})."
            )
        if not (-180.0 <= self.min_lon < self.max_lon <= 180.0):
            raise SpectralInputError(
                f"Invalid longitude bounds [{self.min_lon}, {self.max_lon}] for EPSG:4326 grid."
            )
        if not (-90.0 <= self.min_lat < self.max_lat <= 90.0):
            raise SpectralInputError(
                f"Invalid latitude bounds [{self.min_lat}, {self.max_lat}] for EPSG:4326 grid."
            )
        if self.crs != "EPSG:4326":
            raise SpectralInputError(
                f"Unsupported raster CRS '{self.crs}'; only 'EPSG:4326' is supported in this lightweight module."
            )

    @property
    def shape(self) -> Tuple[int, int]:
        return (self.height, self.width)

    @property
    def pixel_width_deg(self) -> float:
        return (self.max_lon - self.min_lon) / self.width

    @property
    def pixel_height_deg(self) -> float:
        return (self.max_lat - self.min_lat) / self.height


@dataclass(frozen=True)
class ParcelMaskResult:
    mask: np.ndarray  # boolean array (H, W): True inside parcel
    policy: MaskPolicy
    geometry_hash: str
    geometry_type: str
    pixel_count: int


def rasterize_parcel_geometry(
    geojson: Dict[str, Any],
    grid: RasterGrid,
    *,
    policy: MaskPolicy = "pixel_center",
    geometry_source: str = "imported_geojson",
) -> ParcelMaskResult:
    """
    Rasterizes a validated Mission 1.1-A GeoJSON Polygon (with optional holes) or
    MultiPolygon onto ``grid`` returning a boolean mask.
    """
    if policy not in ("pixel_center", "all_touched"):
        raise SpectralInputError(
            f"Unsupported mask policy '{policy}'. Expected 'pixel_center' or 'all_touched'."
        )

    try:
        validated = validate_and_normalize_geojson(geojson, source=geometry_source)
    except GeometryValidationError as exc:
        raise SpectralInputError(f"Invalid parcel geometry for raster masking: {exc}") from exc

    geom = shape(validated.geojson)
    shapely.prepare(geom)

    dx = grid.pixel_width_deg
    dy = grid.pixel_height_deg

    # Restrict evaluation to bounding-box rows/cols intersecting the polygon for speed & low RAM
    g_minx, g_miny, g_maxx, g_maxy = geom.bounds
    col_start = max(0, int(np.floor((g_minx - grid.min_lon) / dx)))
    col_end = min(grid.width, int(np.ceil((g_maxx - grid.min_lon) / dx)))
    row_start = max(0, int(np.floor((grid.max_lat - g_maxy) / dy)))
    row_end = min(grid.height, int(np.ceil((grid.max_lat - g_miny) / dy)))

    mask = np.zeros(grid.shape, dtype=bool)
    if col_start >= col_end or row_start >= row_end:
        return ParcelMaskResult(
            mask=mask,
            policy=policy,
            geometry_hash=validated.geometry_hash,
            geometry_type=validated.geometry_type,
            pixel_count=0,
        )

    if policy == "pixel_center":
        xs = grid.min_lon + (np.arange(col_start, col_end) + 0.5) * dx
        ys = grid.max_lat - (np.arange(row_start, row_end) + 0.5) * dy
        xx, yy = np.meshgrid(xs, ys)
        sub_mask = shapely.contains_xy(geom, xx, yy)
        mask[row_start:row_end, col_start:col_end] = sub_mask
    else:
        # all_touched: exact rectangle intersection test over bbox slice
        for r in range(row_start, row_end):
            y_top = grid.max_lat - r * dy
            y_bot = y_top - dy
            for c in range(col_start, col_end):
                x_left = grid.min_lon + c * dx
                x_right = x_left + dx
                if geom.intersects(box(x_left, y_bot, x_right, y_top)):
                    mask[r, c] = True

    return ParcelMaskResult(
        mask=mask,
        policy=policy,
        geometry_hash=validated.geometry_hash,
        geometry_type=validated.geometry_type,
        pixel_count=int(np.count_nonzero(mask)),
    )


def apply_parcel_mask(array: np.ndarray, parcel_mask: np.ndarray) -> np.ndarray:
    """
    Returns a float32 copy of ``array`` where all pixels outside ``parcel_mask`` are NaN.
    """
    arr = np.asarray(array, dtype=np.float32)
    mask = np.asarray(parcel_mask, dtype=bool)
    if arr.ndim != 2 or mask.ndim != 2 or arr.shape != mask.shape:
        raise SpectralInputError(
            f"Array shape {arr.shape} and parcel_mask shape {mask.shape} must be matching 2D arrays."
        )
    out = arr.copy()
    out[~mask] = np.nan
    return out
