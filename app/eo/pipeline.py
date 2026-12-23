"""
TerraLux AI — Spectral Analysis Pipeline & Provenance Envelope (Mission 1.1-B)

Combines:
- Mission 1.1-A validated GeoJSON parcel geometry & spatial masking (``app/eo/masking.py``)
- Vectorized spectral index formulas & numerical safety (``app/eo/indices.py``)
- Sentinel-2 SCL cloud/shadow masking & quality thresholds (``app/eo/quality.py``)
- Unified ``ProvenanceRecord`` envelope (``app/provenance.py``)

Honesty guarantee:
- Until a real Sentinel-2 connector (Mission 1.1-C) feeds verified L2A products, results
  default to ``is_simulated=True`` which strictly emits ``DataStatus.SIMULATED``.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import numpy as np

from app.eo.indices import (
    DEFAULT_DENOMINATOR_EPS,
    DEFAULT_MAX_REFLECTANCE,
    DEFAULT_MIN_REFLECTANCE,
    ENGINE_VERSION,
    ResamplingMethod,
    SpectralInputError,
    compute_spectral_index,
)
from app.eo.masking import (
    MaskPolicy,
    ParcelMaskResult,
    RasterGrid,
    apply_parcel_mask,
    rasterize_parcel_geometry,
)
from app.eo.quality import (
    SCL_MASK_VERSION,
    QualityPolicy,
    QualitySummary,
    build_scl_mask,
    default_quality_policy_for_index,
    summarize_index_quality,
)
from app.provenance import DataStatus, ProvenanceRecord, build_provenance


@dataclass(frozen=True)
class SpectralIndexResult:
    index_name: str
    formula: str
    engine_version: str
    input_bands: List[str]
    band_native_resolutions_m: Dict[str, int]
    sensor: Optional[str]
    acquired_at: Optional[str]
    processed_at: str
    spatial_resolution_m: int
    resampling_method: str
    cloud_mask_method: str
    scl_policy_name: str
    valid_scl_classes: List[int]
    parcel_geometry_hash: Optional[str]
    mask_policy: Optional[str]
    masked_values: np.ndarray  # float32 (H, W) with exterior & invalid pixels set to NaN
    invalid_pixel_counts: Dict[str, int]
    unusual_value_count: int
    quality: QualitySummary
    uncertainty: str
    limitations: List[str]
    provenance: ProvenanceRecord

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index_name": self.index_name,
            "formula": self.formula,
            "engine_version": self.engine_version,
            "input_bands": list(self.input_bands),
            "band_native_resolutions_m": dict(self.band_native_resolutions_m),
            "sensor": self.sensor,
            "acquired_at": self.acquired_at,
            "processed_at": self.processed_at,
            "spatial_resolution_m": self.spatial_resolution_m,
            "resampling_method": self.resampling_method,
            "cloud_mask_method": self.cloud_mask_method,
            "scl_policy_name": self.scl_policy_name,
            "valid_scl_classes": list(self.valid_scl_classes),
            "parcel_geometry_hash": self.parcel_geometry_hash,
            "mask_policy": self.mask_policy,
            "invalid_pixel_counts": dict(self.invalid_pixel_counts),
            "unusual_value_count": self.unusual_value_count,
            "quality": self.quality.to_dict(),
            "uncertainty": self.uncertainty,
            "limitations": list(self.limitations),
            "provenance": self.provenance.model_dump(),
        }


def compute_parcel_spectral_index(
    index_name: str,
    bands: Dict[str, np.ndarray],
    *,
    scl: Optional[np.ndarray] = None,
    parcel_geojson: Optional[Dict[str, Any]] = None,
    grid: Optional[RasterGrid] = None,
    mask_policy: MaskPolicy = "pixel_center",
    quality_policy: Optional[QualityPolicy] = None,
    allow_resample_b11: bool = False,
    b11_resampling: ResamplingMethod = "nearest_neighbor",
    external_resampling_note: Optional[str] = None,
    eps: float = DEFAULT_DENOMINATOR_EPS,
    min_reflectance: float = DEFAULT_MIN_REFLECTANCE,
    max_reflectance: float = DEFAULT_MAX_REFLECTANCE,
    sensor: Optional[str] = None,
    acquired_at: Optional[str] = None,
    source_label: Optional[str] = None,
    is_simulated: bool = True,
) -> SpectralIndexResult:
    """
    Executes the full reproducible spectral-index & scientific-quality pipeline.

    - When ``is_simulated=True`` (default in Mission 1.1-B), provenance status is strictly
      ``DataStatus.SIMULATED`` — never ``REAL``.
    - If ``quality_policy`` is omitted, applies ``default_quality_policy_for_index(index_name)``
      so water (SCL 6) is excluded from canopy indices (NDVI/NDMI/EVI) and preserved for NDWI.
    - If ``parcel_geojson`` is provided, ``grid`` is required and pixels outside the parcel
      (including interior holes) are strictly masked out as ``NaN``.
    """
    if parcel_geojson is not None and grid is None:
        raise SpectralInputError("RasterGrid is required when parcel_geojson is supplied.")

    processed_at = datetime.now(timezone.utc).isoformat()
    q_policy = quality_policy or default_quality_policy_for_index(index_name)

    comp = compute_spectral_index(
        index_name,
        bands,
        eps=eps,
        min_reflectance=min_reflectance,
        max_reflectance=max_reflectance,
        allow_resample_b11=allow_resample_b11,
        b11_resampling=b11_resampling,
    )

    parcel_mask_res: Optional[ParcelMaskResult] = None
    parcel_bool_mask: Optional[np.ndarray] = None
    if parcel_geojson is not None and grid is not None:
        if grid.shape != comp.values.shape:
            raise SpectralInputError(
                f"RasterGrid shape {grid.shape} does not match computed index shape {comp.values.shape}."
            )
        parcel_mask_res = rasterize_parcel_geometry(
            parcel_geojson, grid, policy=mask_policy
        )
        parcel_bool_mask = parcel_mask_res.mask

    scl_res = None
    cloud_mask_method = "none"
    if scl is not None:
        scl_res = build_scl_mask(
            scl,
            comp.values.shape,
            policy=q_policy,
            parcel_mask=parcel_bool_mask,
        )
        suffix = " (nearest_neighbor resampled)" if scl_res.scl_resampled else ""
        cloud_mask_method = f"{SCL_MASK_VERSION}{suffix}"

    masked_vals = comp.values.copy()
    if parcel_bool_mask is not None:
        masked_vals = apply_parcel_mask(masked_vals, parcel_bool_mask)
    if scl_res is not None:
        masked_vals[~scl_res.valid_mask] = np.nan

    quality = summarize_index_quality(
        comp.values,
        parcel_mask=parcel_bool_mask,
        scl_result=scl_res,
        policy=q_policy,
    )

    effective_resampling = (
        external_resampling_note
        if (external_resampling_note and comp.spec.uses_resampled_band and comp.resampling_method == "none")
        else comp.resampling_method
    )

    limitations = list(comp.spec.limitations)
    limitations.append(comp.reflectance_scale_note)
    if effective_resampling != "none":
        limitations.append(
            f"B11 retains 20 m native resolution even when aligned via '{effective_resampling}'; "
            "resampling does NOT add native spatial information."
        )
    if comp.unusual_value_count > 0:
        limitations.append(
            f"{comp.unusual_value_count} numerically valid {comp.spec.name} pixel(s) fell outside "
            f"the typical range {list(comp.spec.typical_range)} and were preserved for review."
        )
    if parcel_mask_res is None:
        limitations.append(
            "No parcel polygon mask applied; statistics represent the entire input raster grid."
        )
    else:
        limitations.append(
            f"Parcel masking used '{mask_policy}' rasterization policy on EPSG:4326 grid."
        )
    if is_simulated:
        limitations.append(
            "SYNTHETIC/REFERENCE INPUT: real Sentinel-2 satellite acquisition is not yet connected (Mission 1.1-C)."
        )

    uncertainty = (
        f"Quality status={quality.status.value}, valid_pixel_ratio={quality.valid_pixel_ratio:.2%}, "
        f"cloud_and_shadow_ratio={quality.cloud_and_shadow_ratio:.2%}. "
        "Spectral indices are optical proxies, not direct agronomic measurements or yield guarantees."
    )

    if is_simulated:
        prov_status = DataStatus.SIMULATED
    elif quality.status.value in ("UNAVAILABLE", "INVALID_INPUT"):
        prov_status = DataStatus.UNAVAILABLE
    else:
        prov_status = DataStatus.REAL

    src = source_label or (
        "Synthetic/reference test array (Mission 1.1-B offline engine)"
        if is_simulated
        else (sensor or "Sentinel-2 L2A")
    )

    provenance = build_provenance(
        source=src,
        status=prov_status,
        acquired_at=acquired_at,
        method=f"{comp.spec.name} = {comp.spec.formula} [{ENGINE_VERSION}]",
        resolution=(
            f"{comp.spec.native_resolution_m} m native"
            + (f" (B11 aligned via {effective_resampling})" if effective_resampling != "none" else "")
        ),
        geographic_coverage=(
            f"Parcel geometry hash {parcel_mask_res.geometry_hash[:12]}..."
            if parcel_mask_res
            else "Unmasked raster array"
        ),
        uncertainty=uncertainty,
        limitations=limitations,
        model_or_method_version=ENGINE_VERSION,
        reproducibility={
            "index_name": comp.spec.name,
            "formula": comp.spec.formula,
            "input_bands": list(comp.spec.required_bands),
            "band_native_resolutions_m": dict(comp.band_native_resolutions_m),
            "sensor": sensor,
            "acquired_at": acquired_at,
            "processed_at": processed_at,
            "resampling_method": effective_resampling,
            "cloud_mask_method": cloud_mask_method,
            "scl_policy_name": q_policy.policy_name,
            "valid_scl_classes": list(q_policy.valid_scl_classes),
            "unusual_value_count": comp.unusual_value_count,
            "parcel_geometry_hash": parcel_mask_res.geometry_hash if parcel_mask_res else None,
            "mask_policy": mask_policy if parcel_mask_res else None,
            "valid_pixel_ratio": quality.valid_pixel_ratio,
            "quality_status": quality.status.value,
            "min_valid_ratio_for_stats": q_policy.min_valid_ratio_for_stats,
            "min_valid_ratio_for_change_detection": q_policy.min_valid_ratio_for_change_detection,
            "eps": eps,
        },
    )

    return SpectralIndexResult(
        index_name=comp.spec.name,
        formula=comp.spec.formula,
        engine_version=ENGINE_VERSION,
        input_bands=list(comp.spec.required_bands),
        band_native_resolutions_m=dict(comp.band_native_resolutions_m),
        sensor=sensor,
        acquired_at=acquired_at,
        processed_at=processed_at,
        spatial_resolution_m=comp.spec.native_resolution_m,
        resampling_method=effective_resampling,
        cloud_mask_method=cloud_mask_method,
        scl_policy_name=q_policy.policy_name,
        valid_scl_classes=list(q_policy.valid_scl_classes),
        parcel_geometry_hash=parcel_mask_res.geometry_hash if parcel_mask_res else None,
        mask_policy=mask_policy if parcel_mask_res else None,
        masked_values=masked_vals,
        invalid_pixel_counts=comp.invalid_pixel_counts,
        unusual_value_count=comp.unusual_value_count,
        quality=quality,
        uncertainty=uncertainty,
        limitations=limitations,
        provenance=provenance,
    )
