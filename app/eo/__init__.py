"""
TerraLux AI — Earth Observation Spectral & Quality Package (Mission 1.1-B)

Provides pure-NumPy/Shapely spectral index computation, Sentinel-2 SCL cloud masking,
and parcel-level GeoJSON rasterization. External satellite API acquisition is NOT
implemented in this module (planned for Mission 1.1-C).
"""
from app.eo.indices import (
    BAND_SPECS,
    DEFAULT_DENOMINATOR_EPS,
    DEFAULT_MAX_REFLECTANCE,
    DEFAULT_MIN_REFLECTANCE,
    ENGINE_VERSION,
    INDEX_SPECS,
    MAX_RASTER_PIXELS,
    BandSpec,
    IndexComputation,
    IndexSpec,
    SpectralInputError,
    compute_spectral_index,
    list_supported_indices,
    normalize_reflectance,
    resample_array,
)
from app.eo.masking import (
    ParcelMaskResult,
    RasterGrid,
    apply_parcel_mask,
    rasterize_parcel_geometry,
)
from app.eo.pipeline import SpectralIndexResult, compute_parcel_spectral_index
from app.eo.quality import (
    CLOUD_AND_SHADOW_SCL_CODES,
    INDEX_SCL_POLICIES,
    SCL_CLASSES,
    SCL_MASK_VERSION,
    QualityPolicy,
    QualityStatus,
    QualitySummary,
    SclClassInfo,
    SclMaskResult,
    build_scl_mask,
    default_quality_policy_for_index,
    describe_scl_policy,
    summarize_index_quality,
)

__all__ = [
    "BAND_SPECS",
    "CLOUD_AND_SHADOW_SCL_CODES",
    "DEFAULT_DENOMINATOR_EPS",
    "DEFAULT_MAX_REFLECTANCE",
    "DEFAULT_MIN_REFLECTANCE",
    "ENGINE_VERSION",
    "INDEX_SCL_POLICIES",
    "INDEX_SPECS",
    "MAX_RASTER_PIXELS",
    "SCL_CLASSES",
    "SCL_MASK_VERSION",
    "BandSpec",
    "IndexComputation",
    "IndexSpec",
    "ParcelMaskResult",
    "QualityPolicy",
    "QualityStatus",
    "QualitySummary",
    "RasterGrid",
    "SclClassInfo",
    "SclMaskResult",
    "SpectralIndexResult",
    "SpectralInputError",
    "apply_parcel_mask",
    "build_scl_mask",
    "compute_parcel_spectral_index",
    "compute_spectral_index",
    "default_quality_policy_for_index",
    "describe_scl_policy",
    "list_supported_indices",
    "normalize_reflectance",
    "rasterize_parcel_geometry",
    "resample_array",
    "summarize_index_quality",
]
