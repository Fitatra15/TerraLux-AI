"""
TerraLux AI — CDSE STAC Catalogue Search Client (Mission 1.1-C)

Queries the official public Copernicus Data Space Ecosystem STAC API:
  POST https://stac.dataspace.copernicus.eu/v1/search
  collection: "sentinel-2-l2a"

Crucial honesty distinction:
- A STAC catalogue hit has ``scene_status = "DISCOVERED"`` (metadata only).
- It is NEVER labeled as an acquired or processed parcel observation until bands are
  retrieved and validated through Mission 1.1-B.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.config import settings
from app.eo.connectors.cdse_auth import (
    CdseRateLimitError,
    CdseTimeoutError,
    CdseUpstreamError,
)
from app.geometry import GeometryValidationError, validate_and_normalize_geojson

logger = logging.getLogger("terralux.eo.cdse_stac")

SENTINEL2_L2A_COLLECTION = "sentinel-2-l2a"
REQUIRED_BAND_ASSET_PREFIXES = ("B02", "B03", "B04", "B08", "B11", "SCL")


@dataclass(frozen=True)
class StacScene:
    scene_id: str
    product_id: Optional[str]
    collection: str
    acquired_at: str
    cloud_cover_pct: Optional[float]
    processing_baseline: Optional[str]
    platform: Optional[str]
    bbox: Optional[List[float]]
    geometry: Optional[Dict[str, Any]]
    available_bands: List[str] = field(default_factory=list)
    missing_required_bands: List[str] = field(default_factory=list)
    spatial_coverage_note: str = "Tile footprint intersects parcel geometry; pixel-level coverage verified only after acquisition."
    catalogue_url: Optional[str] = None
    scene_status: str = "DISCOVERED"  # DISCOVERED | AVAILABLE | DOWNLOADED | PROCESSED

    @property
    def required_bands_present(self) -> bool:
        return len(self.missing_required_bands) == 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "product_id": self.product_id,
            "collection": self.collection,
            "acquired_at": self.acquired_at,
            "cloud_cover_pct": self.cloud_cover_pct,
            "cloud_cover_scope": "scene_tile",
            "processing_baseline": self.processing_baseline,
            "platform": self.platform,
            "bbox": self.bbox,
            "available_bands": list(self.available_bands),
            "missing_required_bands": list(self.missing_required_bands),
            "required_bands_present": self.required_bands_present,
            "spatial_coverage_note": self.spatial_coverage_note,
            "catalogue_url": self.catalogue_url,
            "scene_status": self.scene_status,
        }


@dataclass(frozen=True)
class StacSearchResult:
    scenes: List[StacScene]
    returned_count: int
    matched_count: Optional[int]
    next_page_token: Optional[str]
    search_window: str
    max_cloud_cover_pct: float
    provider: str = "Copernicus Data Space Ecosystem (STAC v1)"
    collection: str = SENTINEL2_L2A_COLLECTION

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider": self.provider,
            "collection": self.collection,
            "search_window": self.search_window,
            "max_cloud_cover_pct": self.max_cloud_cover_pct,
            "returned_count": self.returned_count,
            "matched_count": self.matched_count,
            "next_page_token": self.next_page_token,
            "scenes": [s.to_dict() for s in self.scenes],
        }


def _parse_iso_date(val: str, field_name: str) -> date:
    raw = (val or "").strip()
    try:
        if "T" in raw:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid {field_name} '{val}'; expected YYYY-MM-DD or ISO-8601 date.") from exc


def validate_date_window(
    start_date: str,
    end_date: str,
    *,
    max_days: Optional[int] = None,
) -> Tuple[str, str]:
    cap = max_days if max_days is not None else settings.CDSE_MAX_DATE_RANGE_DAYS
    d_start = _parse_iso_date(start_date, "start_date")
    d_end = _parse_iso_date(end_date, "end_date")
    if d_end < d_start:
        raise ValueError("end_date must be on or after start_date.")
    if (d_end - d_start).days > cap:
        raise ValueError(f"Date range exceeds the maximum allowed window of {cap} days.")
    return (
        f"{d_start.isoformat()}T00:00:00Z",
        f"{d_end.isoformat()}T23:59:59Z",
    )


def _extract_bands(assets: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    keys = sorted(str(k) for k in assets.keys())
    found_prefixes = set()
    for k in keys:
        upper = k.upper()
        for prefix in REQUIRED_BAND_ASSET_PREFIXES:
            if upper == prefix or upper.startswith(f"{prefix}_"):
                found_prefixes.add(prefix)
    missing = [p for p in REQUIRED_BAND_ASSET_PREFIXES if p not in found_prefixes]
    return sorted(found_prefixes), missing


def _parse_feature(feature: Dict[str, Any], stac_base_url: str) -> Optional[StacScene]:
    scene_id = feature.get("id")
    if not scene_id:
        return None
    props = feature.get("properties") or {}
    assets = feature.get("assets") or {}
    links = feature.get("links") or []

    dt = props.get("datetime") or props.get("start_datetime") or ""
    raw_cloud = props.get("eo:cloud_cover")
    cloud_pct: Optional[float] = None
    if raw_cloud is not None:
        try:
            cloud_pct = round(float(raw_cloud), 2)
        except (TypeError, ValueError):
            cloud_pct = None

    baseline = (
        props.get("s2:processing_baseline")
        or props.get("processing:version")
        or None
    )
    platform = props.get("platform") or props.get("constellation") or None
    product_id = (
        props.get("product:title")
        or props.get("s2:product_uri")
        or scene_id
    )

    avail_bands, missing_bands = _extract_bands(assets)
    self_link = next(
        (lnk.get("href") for lnk in links if isinstance(lnk, dict) and lnk.get("rel") == "self"),
        None,
    )
    catalogue_url = self_link or f"{stac_base_url.rstrip('/')}/collections/{SENTINEL2_L2A_COLLECTION}/items/{scene_id}"

    # Distinguish DISCOVERED (missing bands or unverified metadata) vs AVAILABLE (required assets listed)
    status = "AVAILABLE" if len(missing_bands) == 0 else "DISCOVERED"

    return StacScene(
        scene_id=str(scene_id),
        product_id=str(product_id) if product_id else None,
        collection=str(feature.get("collection") or SENTINEL2_L2A_COLLECTION),
        acquired_at=str(dt),
        cloud_cover_pct=cloud_pct,
        processing_baseline=str(baseline) if baseline is not None else None,
        platform=str(platform) if platform else None,
        bbox=list(feature["bbox"]) if isinstance(feature.get("bbox"), list) else None,
        geometry=feature.get("geometry") if isinstance(feature.get("geometry"), dict) else None,
        available_bands=avail_bands,
        missing_required_bands=missing_bands,
        catalogue_url=catalogue_url,
        scene_status=status,
    )


def _extract_next_token(data: Dict[str, Any]) -> Optional[str]:
    for lnk in data.get("links") or []:
        if not isinstance(lnk, dict) or lnk.get("rel") != "next":
            continue
        body = lnk.get("body")
        if isinstance(body, dict) and body.get("token"):
            return str(body["token"])
        href = str(lnk.get("href") or "")
        if "token=" in href:
            return href.split("token=", 1)[1].split("&", 1)[0]
    return None


class CdseStacClient:
    """Queries Sentinel-2 L2A scenes from CDSE STAC v1 API."""

    def __init__(
        self,
        *,
        stac_url: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        max_retries: Optional[int] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.stac_url = (stac_url or settings.CDSE_STAC_URL).rstrip("/")
        self.timeout_seconds = (
            float(timeout_seconds) if timeout_seconds is not None else float(settings.CDSE_TIMEOUT_SECONDS)
        )
        self.max_retries = (
            int(max_retries) if max_retries is not None else int(settings.CDSE_MAX_RETRIES)
        )
        self._http_client = http_client

    def search_scenes(
        self,
        parcel_geojson: Dict[str, Any],
        start_date: str,
        end_date: str,
        *,
        max_cloud_cover_pct: float = 60.0,
        limit: int = 10,
        page_token: Optional[str] = None,
    ) -> StacSearchResult:
        """Searches Sentinel-2 L2A scenes intersecting ``parcel_geojson``."""
        if not (0.0 <= max_cloud_cover_pct <= 100.0):
            raise ValueError("max_cloud_cover_pct must be between 0 and 100.")
        if not (1 <= limit <= 50):
            raise ValueError("limit must be between 1 and 50.")

        try:
            validated = validate_and_normalize_geojson(parcel_geojson, source="imported_geojson")
        except GeometryValidationError as exc:
            raise ValueError(f"Invalid parcel geometry for STAC search: {exc}") from exc

        dt_from, dt_to = validate_date_window(start_date, end_date)
        search_window = f"{dt_from}/{dt_to}"

        # Request slightly wider page when applying client-side cloud filtering safely
        payload: Dict[str, Any] = {
            "collections": [SENTINEL2_L2A_COLLECTION],
            "intersects": validated.geojson,
            "datetime": search_window,
            "limit": min(50, max(limit, 20) if max_cloud_cover_pct < 100.0 else limit),
        }
        if page_token:
            payload["token"] = page_token

        url = f"{self.stac_url}/search"
        data = self._post_with_retry(url, payload)

        features = data.get("features")
        if not isinstance(features, list):
            raise CdseUpstreamError("CDSE STAC response missing 'features' list.")

        scenes: List[StacScene] = []
        for feat in features:
            if not isinstance(feat, dict):
                continue
            scene = _parse_feature(feat, self.stac_url)
            if scene is None:
                continue
            if (
                scene.cloud_cover_pct is not None
                and scene.cloud_cover_pct > max_cloud_cover_pct
            ):
                continue
            scenes.append(scene)
            if len(scenes) >= limit:
                break

        # Sort newest first for operator usability
        scenes.sort(key=lambda s: s.acquired_at, reverse=True)
        matched = data.get("numberMatched")
        next_tok = _extract_next_token(data)

        return StacSearchResult(
            scenes=scenes,
            returned_count=len(scenes),
            matched_count=int(matched) if isinstance(matched, int) else None,
            next_page_token=next_tok,
            search_window=search_window,
            max_cloud_cover_pct=float(max_cloud_cover_pct),
        )

    def get_scene(self, scene_id: str) -> Optional[StacScene]:
        """Fetches metadata for a specific Sentinel-2 L2A STAC item."""
        clean_id = (scene_id or "").strip()
        if not clean_id or "/" in clean_id or ".." in clean_id:
            raise ValueError("Invalid scene_id.")
        url = f"{self.stac_url}/collections/{SENTINEL2_L2A_COLLECTION}/items/{clean_id}"
        try:
            if self._http_client is not None:
                resp = self._http_client.get(url, timeout=self.timeout_seconds)
            else:
                with httpx.Client(timeout=self.timeout_seconds) as client:
                    resp = client.get(url)
        except httpx.TimeoutException:
            raise CdseTimeoutError("CDSE STAC item request timed out.") from None
        except httpx.HTTPError:
            raise CdseUpstreamError("Unable to reach CDSE STAC item endpoint.") from None

        if resp.status_code == 404:
            return None
        if resp.status_code == 429:
            raise CdseRateLimitError("CDSE STAC rate limit exceeded (HTTP 429).")
        if resp.status_code != 200:
            raise CdseUpstreamError(f"CDSE STAC item lookup failed with HTTP {resp.status_code}.")
        try:
            feat = resp.json()
        except Exception:
            raise CdseUpstreamError("CDSE STAC item response was not valid JSON.") from None
        return _parse_feature(feat, self.stac_url)

    def _post_with_retry(self, url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        for attempt in range(self.max_retries + 1):
            try:
                if self._http_client is not None:
                    resp = self._http_client.post(url, json=payload, timeout=self.timeout_seconds)
                else:
                    with httpx.Client(timeout=self.timeout_seconds) as client:
                        resp = client.post(url, json=payload)
            except httpx.TimeoutException:
                if attempt < self.max_retries:
                    time.sleep(0.5 * (2 ** attempt))
                    continue
                raise CdseTimeoutError("CDSE STAC search request timed out.") from None
            except httpx.HTTPError as exc:
                if attempt < self.max_retries:
                    time.sleep(0.5 * (2 ** attempt))
                    continue
                logger.warning("CDSE STAC transport error: %s", type(exc).__name__)
                raise CdseUpstreamError("Unable to reach CDSE STAC catalogue.") from None

            if resp.status_code == 200:
                try:
                    return resp.json()
                except Exception:
                    raise CdseUpstreamError("CDSE STAC response was not valid JSON.") from None

            if resp.status_code == 429:
                if attempt < self.max_retries:
                    retry_after = resp.headers.get("Retry-After")
                    try:
                        delay = min(float(retry_after), 5.0) if retry_after else 0.5 * (2 ** attempt)
                    except ValueError:
                        delay = 0.5 * (2 ** attempt)
                    time.sleep(delay)
                    continue
                raise CdseRateLimitError("CDSE STAC search rate limit exceeded (HTTP 429).")

            if 500 <= resp.status_code < 600 and attempt < self.max_retries:
                time.sleep(0.5 * (2 ** attempt))
                continue

            raise CdseUpstreamError(f"CDSE STAC search failed with HTTP {resp.status_code}.")

        raise CdseUpstreamError("CDSE STAC search failed after bounded retries.")
