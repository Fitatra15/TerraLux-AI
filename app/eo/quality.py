"""
TerraLux AI — Sentinel-2 SCL Cloud Masking & Quality Control Engine (Mission 1.1-B)

Explicitly handles all 12 Sentinel-2 L2A Scene Classification Layer (SCL) classes (0-11),
distinguishes cloud/shadow pixels from general invalid pixels, and computes transparent
descriptive statistics and operational quality statuses.

Initial default thresholds (configurable, NOT universal agronomic health standards):
- >= 60% valid pixels: VALID (eligible for temporal change detection)
- 20% to < 60% valid pixels: LOW_COVERAGE (descriptive stats only; suppress change alerts)
- < 20% valid pixels or 0 parcel pixels: UNAVAILABLE (statistics suppressed as None)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np

from app.eo.indices import SpectralInputError, resample_array

SCL_MASK_VERSION = "s2-scl-qc-v1.1.0"


class QualityStatus(str, Enum):
    VALID = "VALID"
    LOW_COVERAGE = "LOW_COVERAGE"
    INVALID_INPUT = "INVALID_INPUT"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True)
class SclClassInfo:
    code: int
    name: str
    default_valid: bool
    is_cloud_or_shadow: bool
    treatment_note: str


SCL_CLASSES: Dict[int, SclClassInfo] = {
    0: SclClassInfo(0, "NO_DATA", False, False, "Excluded: missing satellite observation."),
    1: SclClassInfo(1, "SATURATED_OR_DEFECTIVE", False, False, "Excluded: saturated or defective detector pixel."),
    2: SclClassInfo(2, "DARK_AREA_PIXELS", False, False, "Excluded by default: topographic shadows or very dark surfaces."),
    3: SclClassInfo(3, "CLOUD_SHADOWS", False, True, "Excluded: cloud shadow biases reflectance and vegetation indices."),
    4: SclClassInfo(4, "VEGETATION", True, False, "Kept: classified vegetation surface."),
    5: SclClassInfo(5, "BARE_SOILS", True, False, "Kept: bare soil (needed for fallow/emergence monitoring)."),
    6: SclClassInfo(6, "WATER", False, False, "Excluded for terrestrial canopy indices (NDVI/NDMI/EVI); KEPT for open-water detection (NDWI) and configurable via QualityPolicy."),
    7: SclClassInfo(7, "UNCLASSIFIED", False, False, "Excluded by default (ambiguous class; opt-in via QualityPolicy)."),
    8: SclClassInfo(8, "CLOUD_MEDIUM_PROBABILITY", False, True, "Excluded: medium-probability cloud contamination."),
    9: SclClassInfo(9, "CLOUD_HIGH_PROBABILITY", False, True, "Excluded: high-probability cloud contamination."),
    10: SclClassInfo(10, "THIN_CIRRUS", False, True, "Excluded: thin cirrus distorts red/NIR/blue reflectance."),
    11: SclClassInfo(11, "SNOW_ICE", False, False, "Excluded by default (configurable for winter monitoring in Luxembourg)."),
}

CLOUD_AND_SHADOW_SCL_CODES: Tuple[int, ...] = tuple(
    code for code, info in SCL_CLASSES.items() if info.is_cloud_or_shadow
)


@dataclass(frozen=True)
class QualityPolicy:
    """
    Configurable pixel-validity policy and operational coverage thresholds.
    Thresholds are operational defaults, NOT universal proof of agronomic health.
    """

    valid_scl_classes: Tuple[int, ...] = (4, 5)
    policy_name: str = "terrestrial_canopy_default"
    min_valid_ratio_for_stats: float = 0.20
    min_valid_ratio_for_change_detection: float = 0.60
    allow_scl_resample: bool = True

    def __post_init__(self) -> None:
        invalid_codes = [c for c in self.valid_scl_classes if c not in SCL_CLASSES]
        if invalid_codes:
            raise SpectralInputError(f"Unknown SCL class codes in QualityPolicy: {invalid_codes}.")
        if not (0.0 <= self.min_valid_ratio_for_stats <= 1.0):
            raise SpectralInputError("min_valid_ratio_for_stats must be within [0.0, 1.0].")
        if not (0.0 <= self.min_valid_ratio_for_change_detection <= 1.0):
            raise SpectralInputError("min_valid_ratio_for_change_detection must be within [0.0, 1.0].")
        if self.min_valid_ratio_for_stats > self.min_valid_ratio_for_change_detection:
            raise SpectralInputError(
                "min_valid_ratio_for_stats cannot exceed min_valid_ratio_for_change_detection."
            )


# Explicit index-specific default SCL policies (Mission 1.1-C scientific validation):
# - NDVI, NDMI, EVI measure terrestrial vegetation/canopy -> exclude open water (SCL 6)
#   by default so ponds/flooded margins do not artificially skew canopy averages.
#   (Users analyzing flooded rice paddies may explicitly pass QualityPolicy(valid_scl_classes=(4, 5, 6)).)
# - NDWI (McFeeters) detects open surface water -> MUST keep WATER (SCL 6).
INDEX_SCL_POLICIES: Dict[str, QualityPolicy] = {
    "NDVI": QualityPolicy(valid_scl_classes=(4, 5), policy_name="terrestrial_canopy_ndvi"),
    "NDMI": QualityPolicy(valid_scl_classes=(4, 5), policy_name="terrestrial_canopy_ndmi"),
    "EVI": QualityPolicy(valid_scl_classes=(4, 5), policy_name="terrestrial_canopy_evi"),
    "NDWI": QualityPolicy(valid_scl_classes=(4, 5, 6), policy_name="surface_water_ndwi"),
}


def default_quality_policy_for_index(index_name: str) -> QualityPolicy:
    """Returns the scientifically appropriate default SCL masking policy for ``index_name``."""
    key = (index_name or "").strip().upper()
    return INDEX_SCL_POLICIES.get(key, QualityPolicy())


@dataclass(frozen=True)
class SclMaskResult:
    valid_mask: np.ndarray  # True where pixel passes SCL validity policy
    cloud_or_shadow_mask: np.ndarray  # True for SCL 3, 8, 9, 10
    unknown_scl_mask: np.ndarray  # True for codes outside 0..11 or non-finite values
    scl_resampled: bool
    class_counts: Dict[str, int]


@dataclass(frozen=True)
class QualitySummary:
    status: QualityStatus
    total_pixels: int
    valid_pixels: int
    invalid_pixels: int
    valid_pixel_ratio: float
    invalid_pixel_ratio: float
    cloud_and_shadow_pixels: int
    cloud_and_shadow_ratio: float
    non_cloud_invalid_pixels: int
    change_detection_eligible: bool
    mean: Optional[float]
    median: Optional[float]
    std: Optional[float]
    min_val: Optional[float]
    max_val: Optional[float]
    p10: Optional[float]
    p90: Optional[float]
    scl_class_counts: Dict[str, int] = field(default_factory=dict)
    status_reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return {
            "status": self.status.value,
            "total_pixels": self.total_pixels,
            "valid_pixels": self.valid_pixels,
            "invalid_pixels": self.invalid_pixels,
            "valid_pixel_ratio": self.valid_pixel_ratio,
            "invalid_pixel_ratio": self.invalid_pixel_ratio,
            "cloud_and_shadow_pixels": self.cloud_and_shadow_pixels,
            "cloud_and_shadow_ratio": self.cloud_and_shadow_ratio,
            "non_cloud_invalid_pixels": self.non_cloud_invalid_pixels,
            "change_detection_eligible": self.change_detection_eligible,
            "stats": {
                "mean": self.mean,
                "median": self.median,
                "std": self.std,
                "min": self.min_val,
                "max": self.max_val,
                "p10": self.p10,
                "p90": self.p90,
            },
            "scl_class_counts": dict(self.scl_class_counts),
            "status_reasons": list(self.status_reasons),
        }


def build_scl_mask(
    scl_array: np.ndarray,
    target_shape: Tuple[int, int],
    *,
    policy: Optional[QualityPolicy] = None,
    parcel_mask: Optional[np.ndarray] = None,
) -> SclMaskResult:
    """
    Evaluates a Sentinel-2 L2A SCL raster against a configurable QualityPolicy.

    - Discrete SCL arrays are ALWAYS resampled using ``nearest_neighbor`` when their
      shape differs from ``target_shape`` (never bilinear interpolation).
    - Non-integer or out-of-domain (<0 or >11) values are treated as invalid/unknown.
    """
    pol = policy or QualityPolicy()
    if scl_array is None:
        raise SpectralInputError("SCL array is required for cloud/quality masking.")
    arr = np.asarray(scl_array)
    if arr.ndim != 2 or arr.size == 0:
        raise SpectralInputError(f"SCL array must be a non-empty 2D array; received shape {arr.shape}.")
    if not np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_:
        raise SpectralInputError(f"SCL array must contain numeric class codes; received dtype {arr.dtype}.")

    resampled = False
    if arr.shape != target_shape:
        if not pol.allow_scl_resample:
            raise SpectralInputError(
                f"SCL shape {arr.shape} does not match target shape {target_shape} and resampling is disabled."
            )
        arr = resample_array(arr, target_shape, method="nearest_neighbor")
        resampled = True

    arr_f = arr.astype(np.float64, copy=False)
    is_finite_int = np.isfinite(arr_f) & (np.floor(arr_f) == arr_f)
    int_codes = np.where(is_finite_int, arr_f, -1).astype(np.int32)
    unknown_mask = ~is_finite_int | (int_codes < 0) | (int_codes > 11)

    valid_mask = np.isin(int_codes, pol.valid_scl_classes) & ~unknown_mask
    cloud_shadow_mask = np.isin(int_codes, CLOUD_AND_SHADOW_SCL_CODES) & ~unknown_mask

    # Count SCL classes within parcel mask (if supplied) or whole raster
    if parcel_mask is not None:
        if parcel_mask.shape != target_shape:
            raise SpectralInputError(
                f"parcel_mask shape {parcel_mask.shape} does not match target shape {target_shape}."
            )
        scope_codes = int_codes[parcel_mask]
        scope_unknown = int(np.count_nonzero(unknown_mask & parcel_mask))
    else:
        scope_codes = int_codes.ravel()
        scope_unknown = int(np.count_nonzero(unknown_mask))

    class_counts: Dict[str, int] = {}
    for code, info in SCL_CLASSES.items():
        cnt = int(np.count_nonzero(scope_codes == code))
        if cnt > 0:
            class_counts[f"{code}_{info.name}"] = cnt
    if scope_unknown > 0:
        class_counts["UNKNOWN_INVALID"] = scope_unknown

    return SclMaskResult(
        valid_mask=valid_mask,
        cloud_or_shadow_mask=cloud_shadow_mask,
        unknown_scl_mask=unknown_mask,
        scl_resampled=resampled,
        class_counts=class_counts,
    )


def summarize_index_quality(
    index_values: np.ndarray,
    *,
    parcel_mask: Optional[np.ndarray] = None,
    scl_result: Optional[SclMaskResult] = None,
    policy: Optional[QualityPolicy] = None,
) -> QualitySummary:
    """
    Aggregates valid/invalid/cloud pixel counts, coverage ratios, descriptive statistics,
    and operational QualityStatus strictly within the parcel mask (or entire raster).
    """
    pol = policy or QualityPolicy()
    if index_values.ndim != 2 or index_values.size == 0:
        return QualitySummary(
            status=QualityStatus.INVALID_INPUT,
            total_pixels=0,
            valid_pixels=0,
            invalid_pixels=0,
            valid_pixel_ratio=0.0,
            invalid_pixel_ratio=0.0,
            cloud_and_shadow_pixels=0,
            cloud_and_shadow_ratio=0.0,
            non_cloud_invalid_pixels=0,
            change_detection_eligible=False,
            mean=None,
            median=None,
            std=None,
            min_val=None,
            max_val=None,
            p10=None,
            p90=None,
            status_reasons=["Index array must be a non-empty 2D array."],
        )

    if parcel_mask is not None:
        if parcel_mask.shape != index_values.shape:
            return QualitySummary(
                status=QualityStatus.INVALID_INPUT,
                total_pixels=0,
                valid_pixels=0,
                invalid_pixels=0,
                valid_pixel_ratio=0.0,
                invalid_pixel_ratio=0.0,
                cloud_and_shadow_pixels=0,
                cloud_and_shadow_ratio=0.0,
                non_cloud_invalid_pixels=0,
                change_detection_eligible=False,
                mean=None,
                median=None,
                std=None,
                min_val=None,
                max_val=None,
                p10=None,
                p90=None,
                status_reasons=[
                    f"Parcel mask shape {parcel_mask.shape} does not match index shape {index_values.shape}."
                ],
            )
        scope = parcel_mask.astype(bool, copy=False)
    else:
        scope = np.ones(index_values.shape, dtype=bool)

    total_px = int(np.count_nonzero(scope))
    if total_px == 0:
        return QualitySummary(
            status=QualityStatus.UNAVAILABLE,
            total_pixels=0,
            valid_pixels=0,
            invalid_pixels=0,
            valid_pixel_ratio=0.0,
            invalid_pixel_ratio=0.0,
            cloud_and_shadow_pixels=0,
            cloud_and_shadow_ratio=0.0,
            non_cloud_invalid_pixels=0,
            change_detection_eligible=False,
            mean=None,
            median=None,
            std=None,
            min_val=None,
            max_val=None,
            p10=None,
            p90=None,
            scl_class_counts=dict(scl_result.class_counts) if scl_result else {},
            status_reasons=["No raster pixels fall inside the parcel boundary mask."],
        )

    finite_index = np.isfinite(index_values)
    if scl_result is not None:
        valid_mask = scope & finite_index & scl_result.valid_mask
        cloud_shadow_px = int(np.count_nonzero(scope & scl_result.cloud_or_shadow_mask))
        scl_counts = dict(scl_result.class_counts)
    else:
        valid_mask = scope & finite_index
        cloud_shadow_px = 0
        scl_counts = {}

    valid_px = int(np.count_nonzero(valid_mask))
    invalid_px = total_px - valid_px
    # Invalid pixels NOT attributed to cloud/shadow (e.g., no data, saturated, dark, bad reflectance, zero denom)
    non_cloud_invalid_px = max(0, invalid_px - cloud_shadow_px)

    valid_ratio = round(valid_px / total_px, 4)
    invalid_ratio = round(invalid_px / total_px, 4)
    cloud_shadow_ratio = round(cloud_shadow_px / total_px, 4)

    reasons: List[str] = []
    if valid_ratio >= pol.min_valid_ratio_for_change_detection:
        status = QualityStatus.VALID
        eligible = True
        reasons.append(
            f"Valid pixel ratio ({valid_ratio:.2%}) meets the operational threshold "
            f"({pol.min_valid_ratio_for_change_detection:.0%}) for descriptive statistics and change detection."
        )
    elif valid_ratio >= pol.min_valid_ratio_for_stats:
        status = QualityStatus.LOW_COVERAGE
        eligible = False
        reasons.append(
            f"Valid pixel ratio ({valid_ratio:.2%}) is sufficient for descriptive statistics "
            f"(>= {pol.min_valid_ratio_for_stats:.0%}) but below the change-detection threshold "
            f"({pol.min_valid_ratio_for_change_detection:.0%})."
        )
    else:
        status = QualityStatus.UNAVAILABLE
        eligible = False
        reasons.append(
            f"Valid pixel ratio ({valid_ratio:.2%}) is below the minimum descriptive threshold "
            f"({pol.min_valid_ratio_for_stats:.0%}); statistics suppressed."
        )

    if cloud_shadow_px > 0:
        reasons.append(
            f"Cloud and shadow pixels represent {cloud_shadow_ratio:.2%} of parcel area "
            f"({cloud_shadow_px}/{total_px}); non-cloud invalid pixels: {non_cloud_invalid_px}."
        )
    if scl_result is None:
        reasons.append("No SCL mask provided; cloud and shadow ratios could not be separated.")

    if status in (QualityStatus.VALID, QualityStatus.LOW_COVERAGE) and valid_px > 0:
        vals = index_values[valid_mask].astype(np.float64)
        mean_v = round(float(np.mean(vals)), 4)
        median_v = round(float(np.median(vals)), 4)
        std_v = round(float(np.std(vals, ddof=0)), 4)
        min_v = round(float(np.min(vals)), 4)
        max_v = round(float(np.max(vals)), 4)
        p10_v = round(float(np.percentile(vals, 10)), 4)
        p90_v = round(float(np.percentile(vals, 90)), 4)
    else:
        mean_v = median_v = std_v = min_v = max_v = p10_v = p90_v = None

    return QualitySummary(
        status=status,
        total_pixels=total_px,
        valid_pixels=valid_px,
        invalid_pixels=invalid_px,
        valid_pixel_ratio=valid_ratio,
        invalid_pixel_ratio=invalid_ratio,
        cloud_and_shadow_pixels=cloud_shadow_px,
        cloud_and_shadow_ratio=cloud_shadow_ratio,
        non_cloud_invalid_pixels=non_cloud_invalid_px,
        change_detection_eligible=eligible,
        mean=mean_v,
        median=median_v,
        std=std_v,
        min_val=min_v,
        max_val=max_v,
        p10=p10_v,
        p90=p90_v,
        scl_class_counts=scl_counts,
        status_reasons=reasons,
    )


def describe_scl_policy(policy: Optional[QualityPolicy] = None) -> Dict[str, object]:
    """Returns a documented dictionary describing every Sentinel-2 SCL class treatment."""
    pol = policy or QualityPolicy()
    return {
        "version": SCL_MASK_VERSION,
        "policy_name": pol.policy_name,
        "valid_scl_classes": list(pol.valid_scl_classes),
        "index_default_policies": {
            idx: {
                "policy_name": p.policy_name,
                "valid_scl_classes": list(p.valid_scl_classes),
            }
            for idx, p in INDEX_SCL_POLICIES.items()
        },
        "cloud_and_shadow_classes": list(CLOUD_AND_SHADOW_SCL_CODES),
        "min_valid_ratio_for_stats": pol.min_valid_ratio_for_stats,
        "min_valid_ratio_for_change_detection": pol.min_valid_ratio_for_change_detection,
        "threshold_note": (
            "Operational default thresholds only; not universal agronomic or crop-health standards."
        ),
        "classes": [
            {
                "code": info.code,
                "name": info.name,
                "valid_under_default_canopy_policy": info.code in pol.valid_scl_classes,
                "valid_under_ndwi_water_policy": info.code in INDEX_SCL_POLICIES["NDWI"].valid_scl_classes,
                "is_cloud_or_shadow": info.is_cloud_or_shadow,
                "treatment_note": info.treatment_note,
            }
            for info in SCL_CLASSES.values()
        ],
    }
