"""
TerraLux AI — Real Sentinel-2 Acquisition & Processing Orchestrator (Mission 1.1-C)

Connects:
  Parcel GeoJSON (1.1-A)
    → CDSE STAC discovery (`cdse_stac.py`)
    → CDSE Process API band acquisition (`cdse_process.py`)
    → Mission 1.1-B scientific engine (`pipeline.compute_parcel_spectral_index`)
    → Scalar persistence & provenance (`EOObservation`)

Guarantees:
- Never duplicates spectral index formulas or SCL logic (delegates 100% to `app/eo/pipeline.py`).
- Never fabricates missing satellite scenes, bands, or pixels.
- Enforces deduplication per `(parcel_id, scene_id, index_name)` and per-user rate protection.
- Separates tile-level `scene_cloud_cover_pct` from parcel-level `parcel_cloud_shadow_ratio`.
- Emits `REAL` strictly when genuine Sentinel-2 bands were acquired and processed.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy.orm import Session

from app.config import settings
from app.eo.connectors.cdse_auth import CdseNotConfiguredError, CdseRateLimitError, is_cdse_configured
from app.eo.connectors.cdse_process import CdseProcessClient
from app.eo.connectors.cdse_stac import CdseStacClient, StacScene
from app.eo.indices import INDEX_SPECS
from app.eo.pipeline import compute_parcel_spectral_index
from app.eo.quality import SCL_MASK_VERSION, QualityPolicy
from app.models import EOObservation, Parcel
from app.provenance import DataStatus

logger = logging.getLogger("terralux.eo.processing")

DEFAULT_INDICES = ("NDVI", "NDMI", "NDWI", "EVI")

_rate_lock = threading.Lock()
_last_user_acquisition: Dict[str, float] = {}


def _enforce_user_cooldown(user_id: str) -> None:
    min_interval = float(settings.CDSE_MIN_SECONDS_BETWEEN_USER_ACQUISITIONS)
    if min_interval <= 0:
        return
    now = time.monotonic()
    with _rate_lock:
        last = _last_user_acquisition.get(user_id)
        if last is not None and (now - last) < min_interval:
            raise CdseRateLimitError(
                f"Please wait {min_interval:.0f}s between satellite acquisition requests."
            )
        _last_user_acquisition[user_id] = now


def _parse_utc_naive(ts: str) -> datetime:
    dt = datetime.fromisoformat((ts or "").replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def serialize_observation(obs: EOObservation) -> Dict[str, Any]:
    """Serializes an EOObservation ORM row to a clean, honest API dictionary."""
    return {
        "id": str(obs.id),
        "parcel_id": str(obs.parcel_id),
        "provider": obs.provider,
        "collection": obs.collection,
        "sensor": obs.sensor,
        "scene_id": obs.scene_id,
        "product_id": obs.product_id,
        "processing_baseline": obs.processing_baseline,
        "acquired_at": obs.acquired_at.replace(tzinfo=timezone.utc).isoformat() if obs.acquired_at else None,
        "processed_at": obs.processed_at.replace(tzinfo=timezone.utc).isoformat() if obs.processed_at else None,
        "index_name": obs.index_name,
        "formula": obs.formula,
        "engine_version": obs.engine_version,
        "scl_policy_version": obs.scl_policy_version,
        "resolution_m": obs.resolution_m,
        "resampling_method": obs.resampling_method,
        "harmonized_values": bool(obs.harmonized_values),
        "data_status": obs.data_status,
        "quality_status": obs.quality_status,
        "scene_cloud_cover_pct": obs.scene_cloud_cover_pct,
        "parcel_cloud_shadow_ratio": obs.parcel_cloud_shadow_ratio,
        "valid_pixel_ratio": obs.valid_pixel_ratio,
        "total_pixels": obs.total_pixels,
        "valid_pixels": obs.valid_pixels,
        "invalid_pixels": obs.invalid_pixels,
        "stats": {
            "mean": obs.mean_val,
            "median": obs.median_val,
            "std": obs.std_val,
            "min": obs.min_val,
            "max": obs.max_val,
            "p10": obs.p10_val,
            "p90": obs.p90_val,
        },
        "change_detection_eligible": bool(obs.change_detection_eligible),
        "geometry_hash": obs.geometry_hash,
        "mask_policy": obs.mask_policy,
        "preview_storage_key": obs.preview_storage_key,
        "provenance": obs.provenance_json,
    }


def _select_scene_for_acquisition(
    stac_client: CdseStacClient,
    parcel_geojson: Dict[str, Any],
    *,
    scene_id: Optional[str],
    start_date: Optional[str],
    end_date: Optional[str],
    max_cloud_cover_pct: float,
) -> Optional[StacScene]:
    if scene_id:
        return stac_client.get_scene(scene_id)
    if not start_date or not end_date:
        raise ValueError("Provide either 'scene_id' or both 'start_date' and 'end_date'.")
    search_res = stac_client.search_scenes(
        parcel_geojson,
        start_date,
        end_date,
        max_cloud_cover_pct=max_cloud_cover_pct,
        limit=10,
    )
    candidates = [s for s in search_res.scenes if s.required_bands_present]
    if not candidates:
        return None
    # Prefer lowest tile cloud cover, breaking ties by most recent acquisition
    candidates.sort(
        key=lambda s: (
            s.cloud_cover_pct if s.cloud_cover_pct is not None else 101.0,
            s.acquired_at,
        )
    )
    return candidates[0]


def acquire_and_process_parcel_scene(
    parcel: Parcel,
    user_id: str,
    db: Session,
    *,
    scene_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    max_cloud_cover_pct: float = 60.0,
    indices: Sequence[str] = DEFAULT_INDICES,
    force_refresh: bool = False,
    stac_client: Optional[CdseStacClient] = None,
    process_client: Optional[CdseProcessClient] = None,
    quality_policy: Optional[QualityPolicy] = None,
) -> Dict[str, Any]:
    """
    Executes the full real Sentinel-2 L2A acquisition & processing pipeline for a parcel.
    """
    boundary = getattr(parcel, "boundary_geojson", None)
    if not boundary:
        raise ValueError(
            "This parcel has no saved GeoJSON boundary. Draw or import a parcel polygon before requesting satellite observations."
        )

    norm_indices: List[str] = []
    for raw in indices:
        name = str(raw).strip().upper()
        if name not in INDEX_SPECS:
            raise ValueError(
                f"Unsupported index '{raw}'. Allowed: {', '.join(INDEX_SPECS.keys())}."
            )
        if name not in norm_indices:
            norm_indices.append(name)
    if not norm_indices:
        raise ValueError("At least one spectral index must be requested.")

    # Fail honestly before touching upstream if credentials are not configured (unless mocked client injected)
    if process_client is None and not is_cdse_configured():
        raise CdseNotConfiguredError(
            "CDSE_CLIENT_ID and CDSE_CLIENT_SECRET are not configured on this server. "
            "Scene discovery via public STAC is available, but band acquisition requires CDSE OAuth2 credentials."
        )

    _enforce_user_cooldown(user_id)

    stac = stac_client or CdseStacClient()
    scene = _select_scene_for_acquisition(
        stac,
        boundary,
        scene_id=scene_id,
        start_date=start_date,
        end_date=end_date,
        max_cloud_cover_pct=max_cloud_cover_pct,
    )
    if scene is None:
        return {
            "status": "UNAVAILABLE",
            "scene_id": scene_id,
            "cache_hit": False,
            "observations": [],
            "message": "No matching Sentinel-2 L2A scene with all required bands (B02, B03, B04, B08, B11, SCL) was found.",
        }
    if not scene.required_bands_present:
        return {
            "status": "UNAVAILABLE",
            "scene_id": scene.scene_id,
            "cache_hit": False,
            "observations": [],
            "message": (
                f"Scene '{scene.scene_id}' is missing required bands: {scene.missing_required_bands}."
            ),
        }

    # Deduplication / cache check
    if not force_refresh:
        existing = (
            db.query(EOObservation)
            .filter(
                EOObservation.parcel_id == parcel.id,
                EOObservation.scene_id == scene.scene_id,
                EOObservation.index_name.in_(norm_indices),
            )
            .all()
        )
        existing_by_idx = {row.index_name: row for row in existing}
        if len(existing_by_idx) == len(norm_indices):
            return {
                "status": "OK",
                "scene_id": scene.scene_id,
                "scene_status": "PROCESSED",
                "cache_hit": True,
                "observations": [serialize_observation(existing_by_idx[i]) for i in norm_indices],
                "message": "Returned cached parcel-level Sentinel-2 L2A observations for this scene.",
            }

    proc = process_client or CdseProcessClient()
    band_stack = proc.fetch_parcel_bands(
        boundary,
        scene.acquired_at,
        max_cloud_coverage=100.0,  # Parcel-level SCL decides validity, not coarse tile %
    )

    acquired_dt = _parse_utc_naive(scene.acquired_at)
    saved_rows: List[EOObservation] = []

    for idx_name in norm_indices:
        res = compute_parcel_spectral_index(
            idx_name,
            band_stack.bands,
            scl=band_stack.scl,
            parcel_geojson=boundary,
            grid=band_stack.grid,
            mask_policy="pixel_center",
            quality_policy=quality_policy,  # None -> applies index-specific default SCL policy
            allow_resample_b11=True,
            b11_resampling="nearest_neighbor",
            external_resampling_note=band_stack.server_side_resampling,
            sensor=f"Sentinel-2 L2A ({scene.platform or 'MSI'})",
            acquired_at=scene.acquired_at,
            source_label="Copernicus Data Space Ecosystem (Sentinel-2 L2A Process API)",
            is_simulated=False,
        )

        # Enrich provenance with full CDSE scene traceability
        prov_dict = res.provenance.model_dump()
        prov_dict["reproducibility"].update(
            {
                "provider": "Copernicus Data Space Ecosystem",
                "collection": scene.collection,
                "scene_id": scene.scene_id,
                "product_id": scene.product_id,
                "processing_baseline": scene.processing_baseline,
                "scene_cloud_cover_pct": scene.cloud_cover_pct,
                "parcel_cloud_shadow_ratio": res.quality.cloud_and_shadow_ratio,
                "harmonized_values": band_stack.harmonized_values,
                "catalogue_url": scene.catalogue_url,
            }
        )
        prov_dict["limitations"] = list(prov_dict.get("limitations", [])) + [
            band_stack.processing_note,
            "Tile-level STAC cloud cover is distinct from parcel-level SCL cloud+shadow ratio.",
            "Scalar metrics only are persisted; durable raster preview storage requires S3/MinIO (Mission 0.4).",
        ]

        data_status = res.provenance.status.value
        existing_row = (
            db.query(EOObservation)
            .filter(
                EOObservation.parcel_id == parcel.id,
                EOObservation.scene_id == scene.scene_id,
                EOObservation.index_name == idx_name,
            )
            .first()
        )
        if existing_row is None:
            row = EOObservation(
                parcel_id=parcel.id,
                scene_id=scene.scene_id,
                index_name=idx_name,
            )
            db.add(row)
        else:
            row = existing_row

        row.provider = "Copernicus Data Space Ecosystem"
        row.collection = scene.collection
        row.sensor = f"Sentinel-2 L2A ({scene.platform or 'MSI'})"
        row.product_id = scene.product_id
        row.processing_baseline = scene.processing_baseline
        row.acquired_at = acquired_dt
        row.processed_at = _parse_utc_naive(res.processed_at)
        row.formula = res.formula
        row.engine_version = res.engine_version
        row.scl_policy_version = SCL_MASK_VERSION
        row.resolution_m = res.spatial_resolution_m
        row.resampling_method = res.resampling_method
        row.harmonized_values = band_stack.harmonized_values
        row.data_status = data_status
        row.quality_status = res.quality.status.value
        row.scene_cloud_cover_pct = scene.cloud_cover_pct
        row.parcel_cloud_shadow_ratio = res.quality.cloud_and_shadow_ratio
        row.valid_pixel_ratio = res.quality.valid_pixel_ratio
        row.total_pixels = res.quality.total_pixels
        row.valid_pixels = res.quality.valid_pixels
        row.invalid_pixels = res.quality.invalid_pixels
        row.mean_val = res.quality.mean
        row.median_val = res.quality.median
        row.std_val = res.quality.std
        row.min_val = res.quality.min_val
        row.max_val = res.quality.max_val
        row.p10_val = res.quality.p10
        row.p90_val = res.quality.p90
        row.change_detection_eligible = res.quality.change_detection_eligible
        row.geometry_hash = res.parcel_geometry_hash
        row.mask_policy = res.mask_policy
        row.preview_storage_key = None
        row.provenance_json = prov_dict
        saved_rows.append(row)

    db.commit()
    for row in saved_rows:
        db.refresh(row)

    return {
        "status": "OK",
        "scene_id": scene.scene_id,
        "scene_status": "PROCESSED",
        "cache_hit": False,
        "observations": [serialize_observation(r) for r in saved_rows],
        "message": (
            f"Processed Sentinel-2 L2A scene '{scene.scene_id}' across {len(saved_rows)} spectral index(es)."
        ),
    }
