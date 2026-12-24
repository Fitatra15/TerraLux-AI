# TerraLux AI — Mission 1.1: Earth Observation Intelligence Blueprint

> **Document Type:** Architecture & Implementation Blueprint (Planning Only — No Code Modified)  
> **Baseline Commit:** `e85551f` (`origin/main` / `mission-0.5/real-cv-diagnosis`, verified live on Render via `index-UKGl_K33.js`)  
> **Strategic Loop:** `OBSERVE → UNDERSTAND → PREDICT → DECIDE → EVALUATE → LEARN`  
> **Language Policy:** Strict English-only across UI, APIs, alerts, reports, and user-facing content.

---

## 1. Current-State Audit (Real vs. Missing)

| Capability | Actual State in Repo (`e85551f`) | Status |
|---|---|---|
| **Parcel geometry persistence** (`app/models.py`, `app/schemas.py`) | `Parcel` stores **point coordinates only** (`latitude`, `longitude`, `area_ha`). No polygon/GeoJSON/PostGIS geometry column exists. | **Missing** |
| **Interactive map & polygon drawing** (`frontend/src/components/ParcelMapDrawer.jsx`) | Leaflet map lets users click points to draw a polygon and calculates spherical area (`calculatePolygonAreaHa`), **but discards the polygon vertices** — only `latitude`, `longitude`, and `area_ha` are sent to `POST /parcels`. | **Partial (UI-only)** |
| **Satellite imagery layers** (`frontend/src/utils/nasaGibs.js`) | Renders **NASA GIBS MODIS Terra TrueColor** (~250 m native resolution, D-2 lag) and **Esri World Imagery** basemap tiles for visual display only. No parcel masking, no Sentinel-1/2 scenes, no pixel values. | **Display only** |
| **Vegetation indices (NDVI / NDWI / EVI)** | Zero real calculation pipeline. `PastEventsScreen.jsx` shows a hardcoded `dataVegetation` curve already honestly labeled **`SIMULATED`**. | **Missing** |
| **Observation time-series table** (`app/models.py:84`) | `observations` table exists (`parcel_id`, `variable`, `date`, `value`, `source`, `resolution_km`), usable for scalar metrics, but lacks `scene_id`, `sensor`, `cloud_pct`, `valid_pixel_ratio`, `processing_version`, and `provenance`. | **Partial** |
| **Geospatial libraries** (`requirements.txt`) | `shapely>=2.0.2` and `geoalchemy2>=0.14.3` are already listed; no `rasterio`, `pyproj`, or EO SDK installed (keep server lightweight for 512 MB RAM). | **Partial** |
| **Legacy weather fallback note** (`app/realtime_weather.py`) | Legacy helper still contains numeric fallback defaults (lines 117–120, 198–200, 306–309) and French labels; `app/weather_service.py` (used by `/api/weather/*`) is clean and English-only. | **Debt noted** |
| **Provenance contract** (`app/provenance.py`, `ProvenanceBadge.jsx`) | Canonical `REAL` / `ESTIMATED` / `SIMULATED` / `UNAVAILABLE` enum and accessible React badge ready to reuse directly. | **Ready** |

---

## 2. Satellite Data Source Evaluation

| Source | Type / Bands | Native Resolution | Revisit | Historical Archive | License & Cost | Access Method & Quotas | Fit for TerraLux |
|---|---|---|---|---|---|---|---|
| **Copernicus Sentinel-2 L2A** (recommended primary optical) | Surface reflectance multispectral (B02, B03, B04, B08, B8A, B11, B12 + **SCL cloud/shadow mask**) | **10 m** (B02/B03/B04/B08), **20 m** (B8A/B11/B12/SCL) | ~5 days (S2A + S2B) | 2015–present (global L2A consistently 2017+) | **Open & free** incl. commercial use (Copernicus attribution required) | **CDSE Sentinel Hub Process API / Catalog STAC API** — free tier: **10,000 req/mo, 10,000 PU/mo, 300 req/min** | **Primary optical source** (best balance for smallholder & medium parcels) |
| **Copernicus Sentinel-1 GRD** (recommended radar complement) | C-band SAR backscatter (**VV, VH** polarizations; cloud-penetrating) | **10 m** pixel spacing (~20 m effective) | 6–12 days (region-dependent) | 2014–present | **Open & free** incl. commercial use (Copernicus attribution) | **CDSE Sentinel Hub Process API / Catalog STAC API** (same free quota) | **Essential for Madagascar Diana** (persistent cloud cover during Nov–Apr cyclone/monsoon season) |
| **NASA / USGS Landsat 8–9 L2** (optional backup) | Optical + thermal (SR + ST) | 30 m (optical), 100 m (thermal) | 8 days (L8+L9) | 2013–present (legacy back to 1984) | Public domain (USGS) | Planetary Computer / Earthdata STAC | Optional **long-term historical baseline** (pre-2017) & thermal stress research |
| **NASA MODIS / GIBS** (already in `nasaGibs.js`) | Visual TrueColor / coarse indices | 250 m–1 km | Daily | 2000–present | Public domain (NASA) | WMTS tiles (no key) | **Basemap / regional context only** — too coarse for parcels < 10 ha! |
| **Esri World Imagery** (already in `nasaGibs.js`) | High-res composite basemap | Sub-meter to 15 m | Irregular / undated | Single mosaic | Esri Terms of Use (basemap display only, no pixel analytics/redistribution) | ArcGIS XYZ tiles | **Drawing reference basemap only** — never claim as dated parcel observation |

**Important operational reality:** None of these open satellites provide continuous real-time imagery. Optical Sentinel-2 revisits every ~5 days and is blocked by clouds (especially in northern Madagascar). TerraLux must always surface exact `acquisition_datetime` and `cloud_cover_pct`, never pretending imagery is "live today".

---

## 3. Target Modular Architecture

Avoid microservices and heavy GDAL/Torch stacks on the 512 MB Render instance. Offload AOI clipping, mosaicking, cloud masking, and band math to the **CDSE Process / Statistical API**, keeping TerraLux modules small, typed, and testable:

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          Frontend (React + Leaflet)                     │
│  ParcelMapDrawer (GeoJSON draw/import) • EO Observation Viewer          │
│  Index Chart (NDVI/NDWI/EVI) • Date Compare • ProvenanceBadge           │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ HTTPS + JWT Bearer
┌───────────────────────────────▼─────────────────────────────────────────┐
│                    API Layer (app/routers/earth_obs.py)                 │
│  require_parcel_owner • Strict GeoJSON validation • Rate/quota guards   │
└───────┬───────────────────────┬──────────────────────────┬──────────────┘
        │                       │                          │
┌───────▼─────────┐   ┌─────────▼──────────┐    ┌──────────▼──────────────┐
│ Parcel Geometry │   │ EO Ingestion &     │    │ Time-Series & Change    │
│ Service         │   │ Connectors         │    │ Detection Service       │
│ app/geometry.py │   │ app/eo/connectors/ │    │ app/eo/change.py        │
│ (Shapely valid. │   │  - cdse_stac.py    │    │ (cloud-aware deltas,    │
│  area/perim.,   │   │  - cdse_process.py │    │  seasonal baseline      │
│  GeoJSON/PostGIS│   │  - s1_radar.py     │    │  filtering, alerts)     │
└───────┬─────────┘   └─────────┬──────────┘    └──────────┬──────────────┘
        │                       │                          │
        │             ┌─────────▼──────────┐               │
        │             │ Quality Control &  │               │
        │             │ Index Specs        │               │
        │             │ app/eo/indices.py  │               │
        │             │ (SCL mask, stats,  │               │
        │             │  NDVI/NDWI/EVI)    │               │
        │             └─────────┬──────────┘               │
        │                       │                          │
        ▼                       ▼                          ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Persistence & Provenance                                                │
│ - DB: `parcels` (boundary_geojson / PostGIS geom) + `eo_observations`   │
│ - StorageBackend: clipped COG/PNG previews (`eo/{parcel_id}/{scene}.png`)│
│ - `app/provenance.py`: ProvenanceRecord attached to every response      │
│ - Quota ledger: track monthly CDSE requests & PUs before exhaustion     │
└─────────────────────────────────────────────────────────────────────────┘
```

### Multi-Agent & Cross-Module Interfaces
- Expose typed service functions returning Pydantic models embedding `ProvenanceRecord`:
  - `get_parcel_geometry(parcel_id, user_id)`
  - `list_available_scenes(parcel_id, start_date, end_date, max_cloud_pct)`
  - `get_parcel_index_series(parcel_id, index_name, start_date, end_date)`
  - `detect_parcel_changes(parcel_id, window_a, window_b)`
- Downstream consumers:
  - **1.2 Agricultural Intelligence:** correlates crop stage + NDVI/EVI drop with leaf photos (0.5) & soil profile.
  - **1.3 Climate Intelligence:** explains NDVI drops via rainfall deficit / heat stress / cyclone tracks.
  - **1.5 RAG & Research:** cites exact scene IDs and observed anomalies alongside agronomic guides.
  - **1.7 Digital Twin:** calibrates simulated growth curves against real `eo_observations`.
  - **1.8 Environmental Intelligence:** aggregates polygon changes for forest, riparian, and land-cover monitoring.
  - **1.6 Multi-Agent Orchestrator:** calls the typed EO tools directly with `user_id` ownership enforcement.

---

## 4. Parcel Geospatial Intelligence Design

### Dual-Stage Persistence (SQLite Local → PostgreSQL/PostGIS Prod)
- **Immediate (works on SQLite AND PostgreSQL today):** add nullable columns to `parcels` via a new non-destructive Alembic migration (`0004_parcel_geometry_geojson.py` — keeping `0003` in `pending/`):
  - `boundary_geojson` (`JSON`, RFC 7946 `Polygon` or `MultiPolygon`, EPSG:4326 `[lon, lat]` order).
  - `perimeter_m` (`Float`, geodesic perimeter).
  - `geometry_source` (`String(50)`: `user_drawn`, `imported_geojson`, `centroid_only`).
  - `centroid` kept synced to existing `latitude` / `longitude` for 100% backward compatibility.
- **Production upgrade (when PostgreSQL/PostGIS provisioned in 0.4):** add `geom Geometry('MULTIPOLYGON', 4326)` with GiST spatial index synced from `boundary_geojson` for fast regional/national spatial queries (`ST_Intersects`, `ST_Within`).

### Geometry Validation Rules (`app/geometry.py`, using `shapely` already in `requirements.txt`)
1. Accept RFC 7946 GeoJSON `Polygon` / `MultiPolygon` only (strict coordinate bounds: `lon ∈ [-180, 180]`, `lat ∈ [-90, 90]`).
2. Reject empty, unclosed, self-intersecting, or degenerate polygons (zero area).
3. Compute **geodesic area (ha)** and **perimeter (m)** on WGS84 ellipsoid (use equal-area projection or ellipsoidal formula — avoid naive planar degree math!).
4. Enforce sensible size bounds (e.g., `0.01 ha` minimum to `50,000 ha` max) to prevent abuse of CDSE Processing Units.
5. Apply **strict polygon masking** inside CDSE Process API evalscripts (`dataMask` clipped to exact GeoJSON polygon) so pixels outside the parcel boundary are excluded (`NaN` / transparent) — never averaged into parcel statistics!
6. If a parcel has **no polygon** (`geometry_source == "centroid_only"`), **refuse** to present a buffered rectangle as exact parcel-level NDVI; either prompt the user to draw/import boundaries or explicitly tag any coarse point sample as `"unmasked_point_estimate"` (`ESTIMATED`).

---

## 5. Scientific Methodology — Vegetation & Environmental Indicators

| Index | Purpose | Required Bands (S2 L2A) | Exact Formula | Spatial Res. | Valid Range | Key Limitations & Cloud Handling |
|---|---|---|---|---|---|---|
| **NDVI** | Photosynthetic biomass & canopy vigor | B08 (NIR), B04 (Red) | `(B08 - B04) / (B08 + B04)` | **10 m** | `[-1, 1]` | Saturates in dense tropical canopy (e.g., Diana cocoa/vanilla shade); sensitive to bare soil brightness. Requires `B08 + B04 > 0`. |
| **NDWI** (Gao / McFeeters — **explicitly document McFeeters vs Gao!**) | Surface water / canopy moisture | **Gao NDMI/NDWI:** B08 (NIR), B11 (SWIR1) for canopy moisture *(prefer `NDMI` label to avoid confusion)*; **McFeeters NDWI:** B03 (Green), B08 (NIR) for open water | Gao: `(B08 - B11) / (B08 + B11)` • McFeeters: `(B03 - B08) / (B03 + B08)` | **20 m** (Gao) / **10 m** (McFeeters) | `[-1, 1]` | B11 resampled from 20 m → 10 m if stacked; clearly distinguish canopy moisture (`NDMI`) from open-water detection (`NDWI`). |
| **EVI** | High-biomass tropical canopy vigor (reduced soil & atmospheric noise) | B08 (NIR), B04 (Red), B02 (Blue) | `2.5 * (B08 - B04) / (B08 + 6*B04 - 7.5*B02 + 1)` | **10 m** | `[-1, 1]` (clamp outliers outside `[-1, 1]`) | Sensitive to aerosol/blue-band residual haze; verify reflectance scaled to `[0, 1]` (`DN / 10000`). |
| **Sentinel-1 SAR VH/VV Ratio** *(Increment 5)* | Cloud-free structure & moisture proxy | S1 GRD VV, VH (dB or linear ratio) | `VH / VV` (linear) or `VH_dB - VV_dB` | **~10–20 m** | Sensor-dependent | Affected by speckle, slope layover/foreshortening in steep terrain, and surface wetness — never equate directly to NDVI! |

### Cloud, Shadow & Quality Masking Rules (Sentinel-2 L2A `SCL` Band)
- **Valid pixels kept:** `SCL ∈ {4 (vegetation), 5 (bare soils), 6 (water), 7 (unclassified - optional flag)}`.
- **Masked (excluded from math):** `0 (no data)`, `1 (saturated/defective)`, `2 (dark area/shadow)`, `3 (cloud shadow)`, `8 (cloud medium prob)`, `9 (cloud high prob)`, `10 (thin cirrus)`, `11 (snow/ice — configurable in LUX winter)`.
- **Minimum validity threshold:** If `valid_pixel_ratio < 0.60` (60% of parcel area cloud-free), mark observation quality as `LOW_COVERAGE` and **suppress automated change alerts** (return `UNAVAILABLE` for statistics if `valid_pixel_ratio < 0.20`).
- **Never interpolate missing pixels as `REAL` observations:** gaps remain visible as gaps in the time series.

### Change Detection & Anti-False-Alarm Rules
- Compare **two cloud-screened composites or scenes** with `valid_pixel_ratio >= 0.60` and documented `Δt`.
- Require minimum spatial consistency (e.g., mean `|ΔNDVI| >= 0.15` across >= 25% of parcel pixels, or z-score vs. prior year same-month baseline when >= 2 years of history exist) to distinguish **genuine stress/clearing/harvest** from noise or normal phenology.
- Cross-check radar (S1) during persistent cloud cover in Diana (Madagascar) and always explain confounding factors (recent harvest, mowing, cloud edge, solar angle).

---

## 6. Infrastructure & Dependency Matrix

| Component | Immediately Buildable Locally (SQLite)? | Requires PostgreSQL/PostGIS? | Requires Persistent S3/MinIO? | External Credentials Needed |
|---|---|---|---|---|
| Polygon validation, GeoJSON storage (`JSON`), area/perimeter (`app/geometry.py`) | **Yes** | No *(PostGIS upgrade later)* | No | None |
| Polygon drawing/import UI (`ParcelMapDrawer.jsx`) | **Yes** | No | No | None |
| Index formulas, SCL masking, statistics & unit tests (`app/eo/indices.py`) | **Yes** (using synthetic/fixture arrays) | No | No | None |
| CDSE STAC catalog search & Process API connector | **Yes** (mocked in CI; live in dev with key) | No | No | **CDSE OAuth2 Client ID & Secret** (free account) |
| Live clipped image caching & COG/PNG preview persistence | Temp/local only *(ephemeral on Render free!)* | No | **Yes (production)** | S3/MinIO bucket credentials (0.4) |
| Regional/national multi-parcel spatial queries (`ST_Intersects`) | No | **Yes (PostGIS)** | No | Managed PostgreSQL + PostGIS (0.4) |
| Historical multi-year EO raster archive & change alerts | Scalar stats only in SQLite | **Yes (recommended)** | **Yes** | CDSE + PG + S3 |

**Must remain disabled in production until provisioned:** persistent raster downloads/archives (until S3 is live), national spatial intersection queries (until PostGIS is live), and live CDSE calls (until OAuth2 credentials are set — endpoint must cleanly return `UNAVAILABLE` with explanation).

---

## 7. Security & Provenance Requirements

- **Strict tenant isolation:** Every EO endpoint enforces `require_parcel_owner` (401 anonymous, 403 foreign parcel). Cached preview images served only through authenticated owner-checked streaming endpoints (`StorageBackend`, `safe_path_within`, `nosniff`).
- **Quota & DoS protection:** Enforce per-user request limits, polygon area ceiling, date-range cap (e.g., max 12 months per sync request), and global monthly CDSE Processing Unit tracking.
- **Credential safety:** `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET` stored exclusively in deployment env secrets; never returned in logs or provenance payloads.
- **Provenance envelope (reusing `app/provenance.py`):** Every EO response includes:
  - `status`: `REAL` (actual S2/S1 scene meeting quality threshold), `ESTIMATED` (coarse/composite/unmasked fallback), `SIMULATED` (test/illustrative demo only), or `UNAVAILABLE` (missing credentials, cloudy scene, no polygon).
  - `source`, `sensor` (`Sentinel-2A/2B MSI`, `Sentinel-1A IW`), `scene_id`, `acquired_at` (UTC scene timestamp), `processed_at`, `resolution` (`10 m` / `20 m`), `cloud_cover_pct`, `valid_pixel_ratio`, `processing_version` (e.g., `eo-v1.0.0`), `geographic_coverage` (parcel polygon hash), `uncertainty`, and `limitations`.

---

## 8. API & Data Contracts (Proposed)

- `PUT /api/parcels/{id}/geometry` — validate & store RFC 7946 `Polygon`/`MultiPolygon`, auto-update `area_ha`, `perimeter_m`, centroid, `geometry_source`.
- `GET /api/parcels/{id}/geometry` — return stored GeoJSON boundary, area, perimeter, validation metadata.
- `GET /api/eo/status` — authenticated runtime readiness (CDSE configured? storage persistent? quota remaining? — zero secrets).
- `GET /api/parcels/{id}/eo/scenes?start=...&end=...&max_cloud=40` — list available S2/S1 scenes intersecting parcel polygon (metadata only, low PU cost).
- `POST /api/parcels/{id}/eo/observations/fetch` — trigger AOI-masked Process API calculation (NDVI, NDMI/NDWI, EVI) for selected scene(s) and store scalar stats + preview PNG.
- `GET /api/parcels/{id}/eo/timeseries?index=ndvi&start=...&end=...` — return stored real observations (gaps left null/absent, never fabricated) + `provenance`.
- `GET /api/parcels/{id}/eo/preview/{obs_id}` — authenticated owner-only PNG preview clipped tightly to the parcel mask.
- `POST /api/parcels/{id}/eo/compare` — compare two valid scenes (`obs_a`, `obs_b`) returning pixel-wise delta summary, confounding flags, and `provenance`.

### Proposed New Table: `eo_observations`
Columns: `id`, `parcel_id` (FK), `sensor`, `collection` (`sentinel-2-l2a` | `sentinel-1-grd`), `scene_id`, `acquired_at`, `processed_at`, `index_name` (`ndvi` | `ndmi` | `ndwi` | `evi` | `sar_vh_vv`), `mean`, `median`, `min_val`, `max_val`, `p10`, `p90`, `std_dev`, `cloud_cover_pct`, `valid_pixel_ratio`, `quality_flag` (`GOOD` | `LOW_COVERAGE` | `UNUSABLE`), `resolution_m`, `preview_key`, `processing_version`, `geometry_hash`, `provenance_json`. Unique constraint on `(parcel_id, scene_id, index_name)`.

---

## 9. Frontend Experience (English-Only)

Evolve existing React + Leaflet pages cleanly without a redesign:
1. **Map / Create Parcel (`ParcelMapDrawer.jsx`):** Persist drawn vertices as GeoJSON; add GeoJSON file upload (`.geojson`/`.json`) + live vertex count, geodesic area (ha), perimeter (m), and invalid-polygon warning.
2. **Parcel Detail — New "Satellite & Earth Observation" Section (`ParcelDetail.jsx`):**
   - Boundary overlay on Esri/NASA basemap (clearly marked as reference basemap).
   - "Find Satellite Scenes" action with cloud-cover filter and acquisition dates table.
   - Clipped parcel-only overlay/preview (pixels outside parcel transparent).
   - Index selector (`NDVI`, `NDMI (Moisture)`, `EVI`) + honest Recharts time series (breaks on cloudy gaps, zero fake smoothing).
   - Date A vs. Date B comparison panel with detected delta & confounding notes.
   - Compact `ProvenanceBadge` showing `REAL` / `UNAVAILABLE`, scene ID, sensor, cloud %, valid pixel %, and limitations.
3. **Past Events (`PastEventsScreen.jsx`):** Keep the existing `SIMULATED` illustrative curve clearly marked until real parcel `eo_observations` are populated; then switch transparently to `REAL` with scene citations.

---

## 10. Incremental Implementation Roadmap

| Increment | Objective | Key Files | Deps | Acceptance Criteria | Deploy / Limits |
|---|---|---|---|---|---|
| **1.1-A: Parcel Geometry Foundation** | Persist, validate, and display real GeoJSON parcel polygons + accurate geodesic area/perimeter | `app/geometry.py`, `app/models.py`, `migrations/versions/0004_parcel_geometry_geojson.py`, `app/schemas.py`, `app/main.py`, `ParcelMapDrawer.jsx`, `ParcelDetail.jsx`, `tests/test_geometry_mission11.py` | None (works on SQLite + PG!) | **COMPLETED (`1ef6dbc`)** — Live on Render; 20/20 geometry tests + 155/155 backend tests passed. | Deployed & verified. |
| **1.1-B: Spectral Indices & Scientific Quality Engine** | Pure-NumPy NDVI/NDMI/NDWI/EVI, SCL cloud masking, Shapely parcel rasterization & `GET /api/eo/status` (`docs/MISSION_11B_SPECTRAL_ENGINE.md`) | `app/eo/{__init__,indices,quality,masking,pipeline}.py`, `app/provenance.py`, `app/main.py`, `tests/test_eo_spectral_mission11b.py` | 1.1-A | **COMPLETED** — Analytical tests for all 4 indices, 12 SCL classes, holes/MultiPolygon masking, honest `SIMULATED`/`UNAVAILABLE` provenance. *(Note: `eo_observations` DB table deferred to 1.1-C.)* | Safe on Render; live fetch stays disabled until 1.1-C creds. |
| **1.1-C: CDSE Sentinel-2 Connector** | Public STAC discovery + OAuth2 Process API TAR/TIFF acquisition + `eo_observations` table + `EarthObservationPanel.jsx` (`docs/MISSION_11C_CDSE_SENTINEL2.md`) | `app/eo/connectors/{cdse_auth,cdse_stac,cdse_process}.py`, `app/eo/processing.py`, `app/models.py`, `migrations/versions/0005_eo_observations.py`, `app/main.py`, `EarthObservationPanel.jsx`, `tests/test_eo_cdse_mission11c.py` | 1.1-B + **CDSE OAuth2 creds** (for pixel acquisition) | **ACCEPTED WITH CONDITIONS** — `eo-indices-v1.1.0` & `s2-scl-qc-v1.1.0` scientific validation complete (EVI unbounded, per-index SCL water policy, native 20 m B11 provenance). Public STAC verified live on LUX & Diana; pixel acquisition awaits `CDSE_CLIENT_ID`/`SECRET`. | Previews ephemeral/in-memory until S3 (0.4). |
| **1.1-D: Optical EO Frontend Viewer** | Scene picker, clipped parcel preview, real NDVI/NDMI/EVI chart with gaps, `ProvenanceBadge` | `frontend/src/components/EarthObservationPanel.jsx`, `ParcelDetail.jsx`, `PastEventsScreen.jsx` | 1.1-C | **CODE PRESENT — NOT YET ACCEPTED.** Panel integrated; scene list, previews and charts render only real observations with `ProvenanceBadge`; zero simulated backfill enforced. No live acceptance yet because 1.1-C has no acquired pixels. | Blocked on 1.1-C live data; UI shows honest `UNAVAILABLE` state until observations exist. |
| **1.1-E: Temporal Change Detection** | Scene A vs. B comparison, anomaly thresholds, anti-cloud/seasonal confounding checks | `app/eo/change.py`, API `/eo/compare`, UI compare card | 1.1-D | **CODE + TESTS PRESENT — NOT LIVE-VERIFIED.** Scalar comparison over persisted observations; both records must be `REAL`/`VALID` with `valid_pixel_ratio >= 0.60`; rejects low-coverage/cloudy scenes; magnitude and coverage surfaced with both scene IDs. Pixel-level raster differencing remains out of scope until rasters are acquired and stored. | Requires >= 2 valid persisted observations; gated on CDSE acquisition (1.1-C). |
| **1.1-F: Sentinel-1 SAR & PostGIS Scale** | Cloud-penetrating VV/VH radar metrics for Madagascar rainy season + PostGIS `Geometry` column & S3 COG archive | `app/eo/connectors/s1_radar.py`, tests `test_eo_s1_mission11f.py`; PostGIS migration and S3 wiring not implemented | **0.4 (PG/PostGIS + S3)** | **READINESS METADATA ONLY — BLOCKED.** `describe_s1_readiness()` performs no network call and emits no backscatter numbers; `/api/eo/status` reports `sar_status=UNAVAILABLE` with the blocker list. Real S1 VV/VH processing, `ST_Intersects` PostGIS queries and S3 COG archives are not implemented. | Blocked on Mission 0.4 (PG/PostGIS + S3), SNAP RTC/terrain-flattening processor, CDSE credentials with GRD access, and field calibration data before any dB value can be labelled. |

---

## 11. Test Strategy

- **Geometry tests:** valid polygon, self-intersecting bowtie (400/422), unclosed ring, out-of-range coords, exact geodesic area comparison against known hectares (both LUX ~50°N and MDG ~13°S), auth/IDOR (401/403).
- **Index & masking tests:** exact NDVI/NDWI/NDMI/EVI math on NumPy fixture rasters, division-by-zero handling, reflectance scaling check, SCL cloud/shadow exclusion, `valid_pixel_ratio` gating (`< 0.20` → `UNAVAILABLE`, `< 0.60` → `LOW_COVERAGE`).
- **Connector tests:** mocked CDSE OAuth2 token refresh, STAC pagination, HTTP 429 quota backoff, timeout → honest `UNAVAILABLE`, strict GeoJSON mask sent in evalscript.
- **Change detection tests:** genuine drop vs. cloudy scene vs. single-pixel noise.
- **Security tests:** anonymous 401, cross-user 403 on scenes/timeseries/previews, path traversal immunity on `preview_key`, quota limit enforcement, zero secret exposure in `/api/eo/status`.
- **Live smoke test (post-credentials):** 1 real Luxembourg parcel + 1 real Diana parcel compared visually against Copernicus Browser.

---

## 12. Risks & Decisions Requiring Approval

### Key Risks
- **R-EO-1 (Cloud cover in Diana, Madagascar):** Nov–Apr cyclone/monsoon season can block optical Sentinel-2 for weeks → mitigate with explicit gap display + Sentinel-1 SAR in Increment 1.1-F.
- **R-EO-2 (Free CDSE quota exhaustion):** 10,000 PU/month can be drained by large polygons or repeated fetches → mitigate with caching in `eo_observations`, area cap, and per-user rate limit.
- **R-EO-3 (Ephemeral Render previews):** PNG previews stored locally vanish on redeploy until S3/MinIO (0.4) is live → scalar stats in Postgres remain safe; previews marked cacheable/re-fetchable.
- **R-EO-4 (Smallholder parcel size vs. 10 m pixel):** Parcels < 0.2 ha contain fewer than 20 Sentinel-2 pixels → display explicit mixed-pixel uncertainty warning!
- **R-EO-5 (Geodesic area error & legacy `realtime_weather.py` fallbacks):** Avoid planar math at 50°N; clean legacy fallbacks during Phase 1.3.

### Decisions Needed Before Increment 1.1-C
1. **Confirm Copernicus CDSE account registration:** Will you provide `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET` (free registration on `dataspace.copernicus.eu`) in Render env secrets for Increment 1.1-C?
2. **Confirm `NDMI` vs. `NDWI` naming:** Confirm displaying **Gao `(NIR-SWIR)/(NIR+SWIR)` as `NDMI (Canopy Moisture)`** and **McFeeters `(Green-NIR)/(Green+NIR)` as `NDWI (Surface Water)`** for scientific accuracy.
3. **Confirm polygon area limits:** Approve default allowed parcel polygon range (`0.01 ha` to `50,000 ha`) and minimum cloud-free pixel threshold (`60%` for change alerts, `20%` minimum for stats).
4. **Confirm approval to start Increment 1.1-A** (local-safe parcel polygon persistence & geodesic validation — zero external creds required).
