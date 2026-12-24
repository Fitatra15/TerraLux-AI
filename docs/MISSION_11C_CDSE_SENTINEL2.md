# TerraLux AI — Mission 1.1-C: CDSE Sentinel-2 L2A Acquisition Pipeline

> **Status:** `ACCEPTED WITH CONDITIONS (Final Validation Complete — Public STAC Live • Process API Ready, Awaiting CDSE OAuth2 Credentials)`  
> **Engine Version:** `eo-indices-v1.1.0` / `s2-scl-qc-v1.1.0` / `cdse-s2l2a-v1.0.0`  
> **Scope Boundary:** This document covers Sentinel-2 L2A optical acquisition. Temporal scalar change detection (`1.1-E`, `app/eo/change.py`) and the Sentinel-1 SAR readiness descriptor (`1.1-F`, `app/eo/connectors/s1_radar.py`) have code-ready foundations, but neither emits live observations nor radar measurements; see the status table in `MISSION_11_EARTH_OBSERVATION_BLUEPRINT.md`.  
> **Language Policy:** Strict English-only across code, APIs, errors, UI, and documentation.

---

## 1. Selected Official CDSE APIs

| Purpose | Official Endpoint | Auth Required | Verified Status |
|---|---|---|---|
| **OAuth2 Token** | `https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token` | `CDSE_CLIENT_ID` + `CDSE_CLIENT_SECRET` (`client_credentials`) | Implemented (`cdse_auth.py`); live token exchange awaits credentials. |
| **Scene Discovery (STAC v1)** | `https://stac.dataspace.copernicus.eu/v1/search` (`sentinel-2-l2a`) | **No (public)** | **Verified LIVE (HTTP 200)** returning real Sentinel-2B L2A items (`PB 05.13`). |
| **Parcel-Clipped Band Acquisition** | `https://sh.dataspace.copernicus.eu/api/v1/process` (`Accept: application/tar`) | Bearer JWT from OAuth2 | Implemented (`cdse_process.py`); returns 7 single-band TIFFs (`B02`, `B03`, `B04`, `B08`, `B11`, `SCL`, `dataMask`) decoded in memory via Pillow — **zero GDAL/rasterio**. |

### Why Process API Instead of Full SAFE Downloads?
- Full Sentinel-2 L2A SAFE products exceed **600 MB per scene** — impractical on a 512 MB RAM Render instance.
- Process API clips strictly to the parcel GeoJSON polygon, applies `harmonizeValues: true` (handling ESA Processing Baseline `04.00+` radiometric offset), and streams a compact TAR of single-band TIFFs decoded directly into NumPy arrays.

### Verified Free-Tier Quotas & Safeguards
- CDSE fair-use resets monthly (see official CDSE Quotas & Limitations docs: ~50,000 Sentinel Hub/Process API requests/month on standard tiers, strict concurrency ceilings).
- TerraLux enforces:
  - `CDSE_TIMEOUT_SECONDS = 30.0`, bounded retries (`CDSE_MAX_RETRIES = 2`) with backoff on `429`/`5xx`.
  - `CDSE_MAX_CONCURRENT_REQUESTS = 2` via `BoundedSemaphore`.
  - `CDSE_MAX_OUTPUT_DIM_PX = 512` (memory guard).
  - `CDSE_MIN_SECONDS_BETWEEN_USER_ACQUISITIONS = 5.0` per user.
  - DB deduplication via unique constraint `(parcel_id, scene_id, index_name)`.
  - `CDSE_MAX_DATE_RANGE_DAYS = 365`.

---

## 2. Architecture & Reuse of Mission 1.1-B

```
Parcel GeoJSON (Mission 1.1-A, app/geometry.py)
  → CdseStacClient.search_scenes()   (app/eo/connectors/cdse_stac.py)   [DISCOVERED / AVAILABLE]
  → CdseProcessClient.fetch_parcel_bands() (app/eo/connectors/cdse_process.py) [OAUTH2 + TAR/TIFF]
  → compute_parcel_spectral_index()  (app/eo/pipeline.py — Mission 1.1-B)
  → EOObservation scalar rows + JSON provenance (app/models.py, migration 0005)
```

No spectral formulas or SCL masking rules were duplicated.

---

## 3. Data Persistence & Infrastructure Status

- **New additive migration:** `migrations/versions/0005_eo_observations.py` (chains off `0004_parcel_geometry_geojson`; reversible; `0003` untouched).
- **Stored in SQL:** scalar stats (`mean`, `median`, `std`, `min`, `max`, `p10`, `p90`), tile vs parcel cloud ratios, `valid_pixel_ratio`, `processing_baseline`, `harmonized_values`, `geometry_hash`, and full `provenance_json`.
- **Not stored in SQL / ephemeral disk:** raw raster TIFFs and archives are processed strictly in memory. Durable preview/COG storage awaits **S3/MinIO (Mission 0.4)**.

---

## 4. Scientific Integrity & Cloud Separation

- `scene_status`: strictly distinguishes `DISCOVERED` (missing bands / metadata only), `AVAILABLE` (required assets listed), and `PROCESSED` (bands acquired and computed).
- `scene_cloud_cover_pct` (STAC tile-level) is stored **separately** from `parcel_cloud_shadow_ratio` (computed inside the parcel boundary from SCL classes `3, 8, 9, 10`).
- `data_status = "REAL"` is written **only** when Process API actually returned valid band arrays meeting coverage thresholds; otherwise `UNAVAILABLE`.
- **v1.1.0 scientific refinements:**
  - **EVI** no longer clips valid finite values outside `[-1, 1]` to `NaN`; they are preserved and counted in `unusual_value_count`.
  - **Index-specific SCL policies:** `NDVI`/`NDMI`/`EVI` exclude `WATER (6)` by default (`valid_scl_classes=(4, 5)`); `NDWI` preserves `WATER (6)` (`(4, 5, 6)`). Callers may explicitly override for flooded-paddy monitoring.
  - **Native resolution provenance:** `band_native_resolutions_m` (`B11: 20`, `SCL: 20`, `B02/B03/B04/B08: 10`) is preserved in every observation's reproducibility metadata, and server-side alignment from CDSE Process API is explicitly recorded as `resampling_method="cdse_server_aligned_grid"`.
- If `CDSE_CLIENT_ID` / `CDSE_CLIENT_SECRET` are missing, `POST /api/parcels/{id}/eo/acquisitions` honestly returns **`HTTP 503`** without fabricating data.

---

## 5. API Endpoints (All Authenticated; Parcel Routes Enforce Ownership)

- `GET /api/eo/status` — Engine readiness, `stac_discovery_available`, boolean `cdse_credentials_configured`, `durable_raster_storage` (zero secrets).
- `GET /api/parcels/{id}/eo/scenes` — Public STAC discovery using saved parcel GeoJSON (`start_date`, `end_date`, `max_cloud`, `limit`, `page_token`).
- `POST /api/parcels/{id}/eo/acquisitions` — Acquires & processes one Sentinel-2 L2A scene (deduplicated cache hit if already stored).
- `GET /api/parcels/{id}/eo/observations` — Paginated scalar observations for the owned parcel.
- `GET /api/parcels/{id}/eo/observations/{observation_id}` — Single observation with full provenance JSON.

---

## 6. Frontend (`EarthObservationPanel.jsx`)

Integrated into `ParcelDetail.jsx` (English-only):
- Honest readiness banner when CDSE OAuth2 credentials are absent.
- Date-range & tile cloud-cover filter + **Search Scenes** button.
- Lists discovered scenes (`DISCOVERED` / `AVAILABLE`), acquisition UTC timestamp, tile cloud %, processing baseline.
- **Request Observation** button + persisted observations cards showing `ProvenanceBadge`, `mean/median/std`, `valid_pixel_ratio`, and **parcel** cloud/shadow ratio.
- Zero fake maps, zero placeholder curves.

---

## 7. Remaining Blockers Before First Real Pixel Observation

1. **CDSE OAuth2 Credentials:** `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET` are not yet set in the local environment or Render secrets. (Register a free OAuth client on `dataspace.copernicus.eu` and add them to Render environment variables — never commit them or paste them into chat.)
2. **Persistent Object Storage (Mission 0.4):** Required before archiving clipped GeoTIFF/PNG raster previews.
3. **PostgreSQL / PostGIS (Mission 0.4):** Recommended for durable production persistence of `eo_observations` across Render restarts (free SQLite remains ephemeral).
