"""
TerraLux AI — CDSE Sentinel Hub Process API Band Acquisition (Mission 1.1-C)

Acquires parcel-clipped Sentinel-2 Level-2A bands without downloading full 600+ MB
SAFE archives:
  POST https://sh.dataspace.copernicus.eu/api/v1/process
  Accept: application/tar

Returned single-band TIFFs inside the TAR archive are decoded in memory with Pillow
(`PIL.Image`) into NumPy 2D arrays — zero GDAL/rasterio/tifffile dependency required.
- Optical/SWIR bands (`B02`, `B03`, `B04`, `B08`, `B11`): FLOAT32 reflectance [0, 1]
  with `harmonizeValues: true` (normalizes Sentinel-2 PB 04.00+ radiometric offset).
- `SCL`: UINT8 discrete classes (0..11).
- `dataMask`: UINT8 binary mask (1 valid observation, 0 outside scene/no-data).
"""
from __future__ import annotations

import io
import logging
import math
import tarfile
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

import httpx
import numpy as np
from PIL import Image

from app.config import settings
from app.eo.connectors.cdse_auth import (
    CdseAuthClient,
    CdseAuthError,
    CdseRateLimitError,
    CdseTimeoutError,
    CdseUpstreamError,
)
from app.eo.masking import RasterGrid
from app.geometry import GeometryValidationError, validate_and_normalize_geojson

logger = logging.getLogger("terralux.eo.cdse_process")

MAX_TAR_ENTRY_BYTES = 16 * 1024 * 1024  # 16 MB safety cap per band TIFF
BAND_FILE_STEMS = ("b02", "b03", "b04", "b08", "b11", "scl", "data_mask")

SENTINEL2_EVALSCRIPT_V3 = """//VERSION=3
function setup() {
  return {
    input: [{
      bands: ["B02", "B03", "B04", "B08", "B11", "SCL", "dataMask"],
      units: ["REFLECTANCE", "REFLECTANCE", "REFLECTANCE", "REFLECTANCE", "REFLECTANCE", "DN", "DN"]
    }],
    output: [
      { id: "b02", bands: 1, sampleType: "FLOAT32" },
      { id: "b03", bands: 1, sampleType: "FLOAT32" },
      { id: "b04", bands: 1, sampleType: "FLOAT32" },
      { id: "b08", bands: 1, sampleType: "FLOAT32" },
      { id: "b11", bands: 1, sampleType: "FLOAT32" },
      { id: "scl", bands: 1, sampleType: "UINT8" },
      { id: "data_mask", bands: 1, sampleType: "UINT8" }
    ]
  };
}
function evaluatePixel(s) {
  return {
    b02: [s.B02],
    b03: [s.B03],
    b04: [s.B04],
    b08: [s.B08],
    b11: [s.B11],
    scl: [s.SCL],
    data_mask: [s.dataMask]
  };
}
"""


@dataclass(frozen=True)
class AcquiredBandStack:
    bands: Dict[str, np.ndarray]  # B02, B03, B04, B08, B11 as float32
    scl: np.ndarray  # uint8
    data_mask: np.ndarray  # uint8 (1=valid scene pixel, 0=no data)
    grid: RasterGrid
    harmonized_values: bool
    processing_note: str
    band_native_resolutions_m: Dict[str, int] = None  # type: ignore[assignment]
    server_side_resampling: Optional[str] = "cdse_server_aligned_grid"

    def __post_init__(self) -> None:
        if self.band_native_resolutions_m is None:
            object.__setattr__(
                self,
                "band_native_resolutions_m",
                {"B02": 10, "B03": 10, "B04": 10, "B08": 10, "B11": 20, "SCL": 20},
            )


def compute_output_dimensions(
    bbox: list[float],
    *,
    target_resolution_m: float = 10.0,
    min_px: int = 16,
    max_px: Optional[int] = None,
) -> Tuple[int, int]:
    """Computes memory-safe (width, height) pixels for an EPSG:4326 bbox at ~10 m resolution."""
    cap = int(max_px if max_px is not None else settings.CDSE_MAX_OUTPUT_DIM_PX)
    min_lon, min_lat, max_lon, max_lat = bbox
    mid_lat_rad = math.radians((min_lat + max_lat) / 2.0)
    m_per_deg_lat = 111132.92
    m_per_deg_lon = max(1.0, 111412.84 * math.cos(mid_lat_rad))

    width_m = max(1.0, (max_lon - min_lon) * m_per_deg_lon)
    height_m = max(1.0, (max_lat - min_lat) * m_per_deg_lat)

    w_px = max(min_px, int(math.ceil(width_m / target_resolution_m)))
    h_px = max(min_px, int(math.ceil(height_m / target_resolution_m)))
    scale = min(1.0, cap / max(w_px, h_px))
    return max(1, int(round(w_px * scale))), max(1, int(round(h_px * scale)))


def _scene_time_window(acquired_at: str) -> Tuple[str, str]:
    """Builds a tight ±2 hour UTC window around a known STAC acquisition timestamp."""
    try:
        dt = datetime.fromisoformat(acquired_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Invalid scene acquisition timestamp '{acquired_at}'.") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    start = (dt - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    end = (dt + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return start, end


def decode_tar_band_archive(tar_bytes: bytes) -> Dict[str, np.ndarray]:
    """Safely extracts single-band TIFFs from a CDSE Process API `.tar` response."""
    if not tar_bytes:
        raise CdseUpstreamError("CDSE Process API returned an empty archive.")

    decoded: Dict[str, np.ndarray] = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:*") as tf:
            for member in tf.getmembers():
                if not member.isfile():
                    continue
                if ".." in member.name or member.name.startswith("/"):
                    raise CdseUpstreamError("Rejected unsafe entry path in CDSE TAR archive.")
                if member.size <= 0 or member.size > MAX_TAR_ENTRY_BYTES:
                    raise CdseUpstreamError(
                        f"TAR entry '{member.name}' size ({member.size} bytes) exceeds safety limit."
                    )
                base = member.name.rsplit("/", 1)[-1].lower()
                stem = base.split(".", 1)[0]
                if stem not in BAND_FILE_STEMS:
                    continue
                extracted = tf.extractfile(member)
                if extracted is None:
                    continue
                raw = extracted.read(MAX_TAR_ENTRY_BYTES + 1)
                if len(raw) > MAX_TAR_ENTRY_BYTES:
                    raise CdseUpstreamError(f"TAR entry '{member.name}' exceeded max byte limit.")
                with Image.open(io.BytesIO(raw)) as img:
                    arr = np.asarray(img)
                if arr.ndim != 2:
                    raise CdseUpstreamError(
                        f"Expected 2D single-band TIFF for '{stem}', got shape {arr.shape}."
                    )
                decoded[stem] = arr.copy()
    except CdseUpstreamError:
        raise
    except Exception as exc:
        raise CdseUpstreamError(f"Failed to decode CDSE TAR/TIFF band archive: {type(exc).__name__}") from None

    missing = [s for s in BAND_FILE_STEMS if s not in decoded]
    if missing:
        raise CdseUpstreamError(f"CDSE Process API response missing expected band outputs: {missing}.")
    return decoded


class CdseProcessClient:
    """Fetches parcel-clipped Sentinel-2 L2A bands from CDSE Sentinel Hub Process API."""

    _concurrency_lock = threading.Lock()
    _semaphore: Optional[threading.BoundedSemaphore] = None

    def __init__(
        self,
        auth_client: Optional[CdseAuthClient] = None,
        *,
        process_url: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        max_retries: Optional[int] = None,
        harmonize_values: Optional[bool] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.auth_client = auth_client or CdseAuthClient()
        self.process_url = process_url or settings.CDSE_PROCESS_URL
        self.timeout_seconds = (
            float(timeout_seconds) if timeout_seconds is not None else float(settings.CDSE_TIMEOUT_SECONDS)
        )
        self.max_retries = (
            int(max_retries) if max_retries is not None else int(settings.CDSE_MAX_RETRIES)
        )
        self.harmonize_values = (
            bool(harmonize_values)
            if harmonize_values is not None
            else bool(settings.CDSE_HARMONIZE_VALUES)
        )
        self._http_client = http_client

    @classmethod
    def _get_semaphore(cls) -> threading.BoundedSemaphore:
        with cls._concurrency_lock:
            if cls._semaphore is None:
                cls._semaphore = threading.BoundedSemaphore(
                    max(1, int(settings.CDSE_MAX_CONCURRENT_REQUESTS))
                )
            return cls._semaphore

    def fetch_parcel_bands(
        self,
        parcel_geojson: Dict[str, Any],
        acquired_at: str,
        *,
        max_cloud_coverage: float = 100.0,
        max_output_dim_px: Optional[int] = None,
    ) -> AcquiredBandStack:
        """
        Requests Sentinel-2 L2A bands (B02, B03, B04, B08, B11, SCL, dataMask) clipped to
        ``parcel_geojson`` for the specific acquisition timestamp.
        """
        try:
            validated = validate_and_normalize_geojson(parcel_geojson, source="imported_geojson")
        except GeometryValidationError as exc:
            raise ValueError(f"Invalid parcel geometry for Process API: {exc}") from exc

        time_from, time_to = _scene_time_window(acquired_at)
        width_px, height_px = compute_output_dimensions(
            validated.bbox, max_px=max_output_dim_px
        )

        body: Dict[str, Any] = {
            "input": {
                "bounds": {
                    "geometry": validated.geojson,
                    "properties": {
                        "crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
                    },
                },
                "data": [
                    {
                        "type": "sentinel-2-l2a",
                        "dataFilter": {
                            "timeRange": {"from": time_from, "to": time_to},
                            "maxCloudCoverage": float(max_cloud_coverage),
                            "mosaickingOrder": "leastCC",
                        },
                        "processing": {
                            "harmonizeValues": self.harmonize_values,
                        },
                    }
                ],
            },
            "output": {
                "width": width_px,
                "height": height_px,
                "responses": [
                    {"identifier": stem, "format": {"type": "image/tiff"}}
                    for stem in BAND_FILE_STEMS
                ],
            },
            "evalscript": SENTINEL2_EVALSCRIPT_V3,
        }

        sem = self._get_semaphore()
        acquired_slot = sem.acquire(timeout=self.timeout_seconds)
        if not acquired_slot:
            raise CdseRateLimitError("Too many concurrent CDSE acquisition requests; retry shortly.")

        try:
            raw_tar = self._execute_with_retry(body)
        finally:
            sem.release()

        decoded = decode_tar_band_archive(raw_tar)
        data_mask = (decoded["data_mask"] > 0).astype(np.uint8)
        scl = decoded["scl"].astype(np.uint8)

        # Invalidate pixels outside CDSE dataMask cleanly as NaN so they never contaminate stats
        bands_f32: Dict[str, np.ndarray] = {}
        for b_upper, stem in (("B02", "b02"), ("B03", "b03"), ("B04", "b04"), ("B08", "b08"), ("B11", "b11")):
            arr = decoded[stem].astype(np.float32, copy=True)
            arr[data_mask == 0] = np.nan
            bands_f32[b_upper] = arr

        min_lon, min_lat, max_lon, max_lat = validated.bbox
        actual_h, actual_w = scl.shape
        grid = RasterGrid(
            height=actual_h,
            width=actual_w,
            min_lon=min_lon,
            min_lat=min_lat,
            max_lon=max_lon,
            max_lat=max_lat,
            crs="EPSG:4326",
            resolution_m=10.0,
        )

        return AcquiredBandStack(
            bands=bands_f32,
            scl=scl,
            data_mask=data_mask,
            grid=grid,
            harmonized_values=self.harmonize_values,
            processing_note=(
                "CDSE Process API returned parcel-clipped Sentinel-2 L2A bands on a common grid "
                f"({actual_w}x{actual_h} px); B11 and SCL native resolution remains 20 m "
                "(server-side alignment does not add native SWIR detail). "
                f"harmonizeValues={self.harmonize_values}."
            ),
        )

    def _execute_with_retry(self, body: Dict[str, Any]) -> bytes:
        refreshed_once = False
        attempt = 0
        while True:
            token = self.auth_client.get_access_token(force_refresh=refreshed_once)
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "application/tar",
            }
            try:
                if self._http_client is not None:
                    resp = self._http_client.post(
                        self.process_url, json=body, headers=headers, timeout=self.timeout_seconds
                    )
                else:
                    with httpx.Client(timeout=self.timeout_seconds) as client:
                        resp = client.post(self.process_url, json=body, headers=headers)
            except httpx.TimeoutException:
                if attempt < self.max_retries:
                    time.sleep(0.5 * (2 ** attempt))
                    attempt += 1
                    continue
                raise CdseTimeoutError("CDSE Process API request timed out.") from None
            except httpx.HTTPError as exc:
                if attempt < self.max_retries:
                    time.sleep(0.5 * (2 ** attempt))
                    attempt += 1
                    continue
                logger.warning("CDSE Process API transport error: %s", type(exc).__name__)
                raise CdseUpstreamError("Unable to reach CDSE Process API.") from None

            if resp.status_code == 200:
                return resp.content

            if resp.status_code == 401 and not refreshed_once:
                self.auth_client.invalidate()
                refreshed_once = True
                continue

            if resp.status_code in (401, 403):
                raise CdseAuthError(
                    f"CDSE Process API authorization failed (HTTP {resp.status_code})."
                )

            if resp.status_code == 429:
                if attempt < self.max_retries:
                    retry_after = resp.headers.get("Retry-After")
                    try:
                        delay = min(float(retry_after), 5.0) if retry_after else 0.5 * (2 ** attempt)
                    except ValueError:
                        delay = 0.5 * (2 ** attempt)
                    time.sleep(delay)
                    attempt += 1
                    continue
                raise CdseRateLimitError("CDSE Process API rate limit exceeded (HTTP 429).")

            if 500 <= resp.status_code < 600 and attempt < self.max_retries:
                time.sleep(0.5 * (2 ** attempt))
                attempt += 1
                continue

            raise CdseUpstreamError(f"CDSE Process API request failed with HTTP {resp.status_code}.")
