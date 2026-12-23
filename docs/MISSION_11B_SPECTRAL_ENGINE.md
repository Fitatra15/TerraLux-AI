# TerraLux AI — Mission 1.1-B: Spectral Indices & Scientific Quality Engine

> **Status:** `COMPLETED` (offline computation & quality foundation; connected to CDSE connector in **Mission 1.1-C** via `app/eo/processing.py`)  
> **Version:** `eo-indices-v1.1.0` / `s2-scl-qc-v1.1.0`  
> **Scope Boundary:** No Copernicus CDSE authentication, Sentinel-2 downloads, or external satellite APIs are implemented in this increment (planned for **Mission 1.1-C**).  
> **Language Policy:** Strict English-only across code, APIs, errors, and documentation.

---

## 1. Architecture & Modules (`app/eo/`)

| File | Responsibility |
|---|---|
| `app/eo/indices.py` | Band specs, reflectance DN normalization, resampling helpers, centralized NDVI/NDMI/NDWI/EVI formulas, numerical safety guards. |
| `app/eo/quality.py` | All 12 Sentinel-2 L2A `SCL` classes (0–11), configurable `QualityPolicy`, cloud/shadow vs non-cloud invalid separation, descriptive stats & status classification. |
| `app/eo/masking.py` | Lightweight EPSG:4326 `RasterGrid` & Shapely 2.x/GEOS parcel rasterization reusing Mission 1.1-A `validate_and_normalize_geojson` (`Polygon`, holes, `MultiPolygon`). |
| `app/eo/pipeline.py` | End-to-end `compute_parcel_spectral_index()` returning typed `SpectralIndexResult` embedding a canonical `ProvenanceRecord`. |
| `app/eo/__init__.py` | Clean public exports for downstream modules (1.1-C connector, 1.1-E change detection, Agricultural/Environmental Intelligence, Digital Twin, Multi-Agent Core). |

### Dependency Assessment (512 MB RAM Compatibility)
- Uses **only** already-installed lightweight libraries: **`numpy 2.2.6`** and **`shapely 2.1.2`** (plus Python stdlib).
- No `GDAL`, `rasterio`, `scipy`, or `PyTorch` added.
- Enforces `MAX_RASTER_PIXELS = 4,000,000` (2000 × 2000 float32 ≈ 16 MB per band) to prevent uncontrolled memory allocations.

---

## 2. Implemented Spectral Indices

| Index | Full Name | Formula (Sentinel-2 L2A Bands) | Native Res. | Output Range | Notes |
|---|---|---|---|---|---|
| **NDVI** | Normalized Difference Vegetation Index | `(B08 - B04) / (B08 + B04)` | **10 m** | `[-1, 1]` | Rouse et al. (1974). Saturates in dense tropical canopy; sensitive to soil brightness. |
| **NDMI** | Normalized Difference Moisture Index (Gao) | `(B08 - B11) / (B08 + B11)` | **20 m** | `[-1, 1]` | Gao (1996). Canopy water content proxy. Distinct from McFeeters NDWI. |
| **NDWI** | Normalized Difference Water Index (McFeeters) | `(B03 - B08) / (B03 + B08)` | **10 m** | `[-1, 1]` | McFeeters (1996). Open surface water detection; confounded by shadows/built-up surfaces. |
| **EVI** | Enhanced Vegetation Index | `2.5 * (B08 - B04) / (B08 + 6*B04 - 7.5*B02 + 1)` | **10 m** | Unbounded (typical `[-1, 1]`) | Huete et al. (2002). Strictly assumes reflectance scaled to `[0, 1]`. **v1.1.0:** finite values outside `[-1, 1]` are preserved and flagged in `unusual_value_count` rather than converted to `NaN`. |

### Band Definitions & Reflectance Scaling
- `B02` (Blue, ~492 nm, **10 m**), `B03` (Green, ~560 nm, **10 m**), `B04` (Red, ~665 nm, **10 m**), `B08` (NIR, ~833 nm, **10 m**), `B11` (SWIR1, ~1614 nm, **20 m**), `SCL` (discrete classes 0–11, **20 m**).
- Expected input unit: **unitless surface reflectance in `[0.0, 1.0]`** (configurable).
- Helper `normalize_reflectance(dn, quantification_value=10000.0, boa_add_offset=0.0)` explicitly documents **Sentinel-2 Processing Baseline 04.00+** (`BOA_ADD_OFFSET = -1000` since 2022-01-25).

### Resampling Policy
- Shape mismatches between `B08` (10 m) and `B11` (20 m) raise `SpectralInputError` **unless** `allow_resample_b11=True`.
- Supported methods for `B11`: `nearest_neighbor` (default; preserves original radiometry) or `bilinear` (propagates `NaN` honestly).
- Discrete `SCL` arrays are **always** resampled using `nearest_neighbor` (never bilinear).
- **Resampling does NOT create new native spatial information**; this limitation is recorded automatically in `SpectralIndexResult.limitations` and `provenance`.

---

## 3. Numerical Safety Rules

All computations run vectorized inside `np.errstate(divide="ignore", invalid="ignore")` with zero runtime warnings:

| Condition | Behavior |
|---|---|
| Missing band, non-2D array, empty array, shape mismatch | Raises `SpectralInputError` |
| Pixels > `MAX_RASTER_PIXELS` (4,000,000) | Raises `SpectralInputError` |
| Non-finite input (`NaN`, `+inf`, `-inf`) | Output `NaN`; counted in `invalid_pixel_counts["non_finite_input"]` |
| Reflectance outside `[min_reflectance, max_reflectance]` | Output `NaN`; counted in `invalid_pixel_counts["out_of_reflectance_range"]` |
| `abs(denominator) <= eps` (default `1e-6`) | Output `NaN`; counted in `invalid_pixel_counts["zero_or_near_zero_denominator"]` |
| Computed index outside hard bounds (`[-1, 1]` for NDVI/NDMI/NDWI only) | Output `NaN`; counted in `invalid_pixel_counts["index_out_of_range"]` |
| Non-finite computed result (`±inf`, `NaN`) | Output `NaN`; counted in `invalid_pixel_counts["non_finite_result"]` |
| EVI finite value outside typical range `[-1, 1]` | **Preserved** (NOT converted to `NaN`); counted separately in `unusual_value_count` |

Invalid pixels **always remain `NaN`** — never replaced with `0` or fabricated vegetation values.

---

## 4. Sentinel-2 L2A `SCL` Cloud & Quality Policy

| Code | Name | Default Valid | Cloud/Shadow Flag | Treatment Note |
|---:|---|:---:|:---:|---|
| 0 | `NO_DATA` | No | No | Missing satellite observation |
| 1 | `SATURATED_OR_DEFECTIVE` | No | No | Saturated/defective detector |
| 2 | `DARK_AREA_PIXELS` | No | No | Topographic shadow / very dark area |
| 3 | `CLOUD_SHADOWS` | No | **Yes** | Cloud shadow biases indices |
| 4 | `VEGETATION` | **Yes** | No | Classified vegetation |
| 5 | `BARE_SOILS` | **Yes** | No | Bare soil (fallow/emergence) |
| 6 | `WATER` | Canopy: No / **NDWI: Yes** | No | Excluded from terrestrial canopy indices (`NDVI`/`NDMI`/`EVI`); preserved for open-water detection (`NDWI`) and configurable via `QualityPolicy` (e.g., flooded rice paddies). |
| 7 | `UNCLASSIFIED` | No | No | Ambiguous class (opt-in via `QualityPolicy`) |
| 8 | `CLOUD_MEDIUM_PROBABILITY` | No | **Yes** | Medium-probability cloud |
| 9 | `CLOUD_HIGH_PROBABILITY` | No | **Yes** | High-probability cloud |
| 10 | `THIN_CIRRUS` | No | **Yes** | Thin cirrus atmospheric distortion |
| 11 | `SNOW_ICE` | No | No | Snow/ice (opt-in for winter monitoring) |

Non-integer or out-of-domain SCL values (`< 0` or `> 11`) are treated as invalid (`UNKNOWN_INVALID`).

### Coverage Metrics & Initial Operational Thresholds
`QualitySummary` separates:
- `cloud_and_shadow_pixels` / `cloud_and_shadow_ratio` (`SCL ∈ {3, 8, 9, 10}`)
- `non_cloud_invalid_pixels` (no data, saturated, dark, unclassified, snow, bad reflectance, zero denominator, out-of-range)
- `valid_pixel_ratio` & descriptive statistics (`mean`, `median`, `std`, `min`, `max`, `p10`, `p90`)

Default configurable thresholds (**operational defaults, NOT universal agronomic health standards**):
- **`VALID`**: `valid_pixel_ratio >= 0.60` (`change_detection_eligible = True`)
- **`LOW_COVERAGE`**: `0.20 <= valid_pixel_ratio < 0.60` (descriptive stats computed; `change_detection_eligible = False`)
- **`UNAVAILABLE`**: `valid_pixel_ratio < 0.20` or `0` parcel pixels (all stats strictly `None`)
- **`INVALID_INPUT`**: malformed shape / invalid array inputs

---

## 5. Parcel-Level Spatial Masking

- Reuses `app/geometry.py` (`validate_and_normalize_geojson`) so Mission 1.1-A validation rules and `geometry_hash` are never duplicated.
- Evaluates only the polygon's bounding-box slice of `RasterGrid` (`EPSG:4326`, north-up).
- **`pixel_center` (default):** pixel included iff cell center `(lon, lat)` satisfies `shapely.contains_xy(prepared_geom, x, y)`. Handles exterior exclusion, **interior holes**, and **MultiPolygons** exactly via GEOS.
- **`all_touched` (optional):** pixel included iff the pixel cell box intersects the prepared polygon (may include mixed boundary pixels).

---

## 6. Provenance & Status Endpoint

- Every `SpectralIndexResult` carries a `ProvenanceRecord` with: index name, formula, `eo-indices-v1.0.0`, input bands, sensor, acquisition date, processing timestamp, native resolution, resampling method, cloud-mask method, `parcel_geometry_hash`, `mask_policy`, `valid_pixel_ratio`, quality status, uncertainty, and limitations.
- **`is_simulated=True` is the default** in Mission 1.1-B, guaranteeing `DataStatus.SIMULATED` on test/reference inputs.
- Authenticated endpoint **`GET /api/eo/status`** (and `/eo/status`) reports `spectral_engine_ready: true`, `satellite_acquisition_connected: false`, `acquisition_status: "UNAVAILABLE"`, `supported_indices`, `scl_policy`, and zero secrets.
- `app/provenance.py` catalog includes `eo_spectral_engine` (`SIMULATED`) and `eo_sentinel2_acquisition` (`UNAVAILABLE`).

---

## 7. Known Scientific & Technical Limitations

1. **No live satellite data yet:** Real Sentinel-2 L2A acquisition via Copernicus CDSE awaits **Mission 1.1-C**.
2. **Operational thresholds are not crop-health thresholds:** Interpreting NDVI/NDMI/EVI agronomically requires crop-, stage-, region-, and season-specific calibration.
3. **Mixed pixels on smallholders:** Parcels `< 0.2 ha` contain fewer than 20 Sentinel-2 10 m pixels (higher edge-effect uncertainty).
4. **EPSG:4326 grid assumption:** Lightweight rasterization assumes north-up geographic grids; projected UTM/local CRS GeoTIFF handling will be evaluated if local raster files are later ingested.
5. **Atmospheric/BRDF effects:** Surface reflectance quality depends on upstream Sen2Cor L2A correction; residual cirrus/adjacency effects may persist.
