"""
TerraLux AI — Earth Observation Spectral Index & Numerical Safety Engine (Mission 1.1-B)

Implements scientifically documented, vectorized NumPy spectral index formulas for
Sentinel-2 Level-2A surface reflectance products:
- NDVI (Normalized Difference Vegetation Index):      (B08 - B04) / (B08 + B04)
- NDMI (Normalized Difference Moisture Index, Gao):   (B08 - B11) / (B08 + B11)
- NDWI (Normalized Difference Water Index, McFeeters):(B03 - B08) / (B03 + B08)
- EVI  (Enhanced Vegetation Index):                   2.5 * (B08 - B04) / (B08 + 6*B04 - 7.5*B02 + 1)

Strict rules:
- Native Sentinel-2 resolutions are tracked explicitly (B02/B03/B04/B08 = 10 m, B11 = 20 m).
- Resampling B11 from 20 m to 10 m never claims to add native spatial detail.
- Invalid, non-finite, out-of-range, or zero-denominator pixels remain NaN — never replaced
  with fabricated vegetation values.
- No external satellite API calls or downloads occur in this module.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Literal, Optional, Tuple

import numpy as np

ENGINE_VERSION = "eo-indices-v1.1.0"
DEFAULT_DENOMINATOR_EPS = 1e-6
MAX_RASTER_PIXELS = 4_000_000  # 2000 x 2000 (~16 MB float32 per band; safe on 512 MB RAM)
DEFAULT_MIN_REFLECTANCE = 0.0
DEFAULT_MAX_REFLECTANCE = 1.0

ResamplingMethod = Literal["none", "nearest_neighbor", "bilinear"]


class SpectralInputError(ValueError):
    """Raised when input bands, shapes, or parameters violate engine contracts."""


@dataclass(frozen=True)
class BandSpec:
    name: str
    common_name: str
    central_wavelength_nm: float
    native_resolution_m: int
    description: str


BAND_SPECS: Dict[str, BandSpec] = {
    "B02": BandSpec("B02", "Blue", 492.4, 10, "Sentinel-2 L2A Blue surface reflectance (10 m native)."),
    "B03": BandSpec("B03", "Green", 559.8, 10, "Sentinel-2 L2A Green surface reflectance (10 m native)."),
    "B04": BandSpec("B04", "Red", 664.6, 10, "Sentinel-2 L2A Red surface reflectance (10 m native)."),
    "B08": BandSpec("B08", "NIR", 832.8, 10, "Sentinel-2 L2A Broad Near-Infrared surface reflectance (10 m native)."),
    "B11": BandSpec("B11", "SWIR1", 1613.7, 20, "Sentinel-2 L2A Short-Wave Infrared 1 surface reflectance (20 m native)."),
    "SCL": BandSpec("SCL", "Scene Classification", 0.0, 20, "Sentinel-2 L2A discrete Scene Classification Layer (classes 0-11, 20 m native)."),
}


@dataclass(frozen=True)
class IndexSpec:
    name: str
    full_name: str
    formula: str
    required_bands: Tuple[str, ...]
    native_resolution_m: int
    output_range: Optional[Tuple[float, float]]  # Hard mathematical bounds (None if unbounded, e.g. EVI)
    typical_range: Tuple[float, float]  # Scientifically typical operational range for flagging unusual values
    citation: str
    limitations: Tuple[str, ...]
    uses_resampled_band: bool = False


INDEX_SPECS: Dict[str, IndexSpec] = {
    "NDVI": IndexSpec(
        name="NDVI",
        full_name="Normalized Difference Vegetation Index",
        formula="(B08 - B04) / (B08 + B04)",
        required_bands=("B08", "B04"),
        native_resolution_m=10,
        output_range=(-1.0, 1.0),
        typical_range=(-1.0, 1.0),
        citation="Rouse et al. (1974)",
        limitations=(
            "Saturates in dense multi-layer tropical canopies (e.g., shaded vanilla/cocoa in Diana).",
            "Sensitive to bare soil background brightness at low vegetation cover.",
            "Requires surface reflectance (L2A) scaled to [0, 1]; atmospheric haze biases values downward.",
            "NDVI alone does not prove crop health, species, or yield.",
        ),
        uses_resampled_band=False,
    ),
    "NDMI": IndexSpec(
        name="NDMI",
        full_name="Normalized Difference Moisture Index (Gao)",
        formula="(B08 - B11) / (B08 + B11)",
        required_bands=("B08", "B11"),
        native_resolution_m=20,
        output_range=(-1.0, 1.0),
        typical_range=(-1.0, 1.0),
        citation="Gao (1996) — often confused with McFeeters NDWI; labeled NDMI here for precision.",
        limitations=(
            "B11 has 20 m native resolution while B08 has 10 m; combining them on a 10 m grid via resampling does NOT create additional native 20 m SWIR spatial detail.",
            "Small parcels (< 0.2 ha) contain fewer than 5 native 20 m B11 pixels; mixed edge pixels strongly affect reliability.",
            "Measures canopy/vegetation water content proxy, not direct soil volumetric moisture.",
            "Sensitive to exposed soil wetness after recent rainfall.",
        ),
        uses_resampled_band=True,
    ),
    "NDWI": IndexSpec(
        name="NDWI",
        full_name="Normalized Difference Water Index (McFeeters)",
        formula="(B03 - B08) / (B03 + B08)",
        required_bands=("B03", "B08"),
        native_resolution_m=10,
        output_range=(-1.0, 1.0),
        typical_range=(-1.0, 1.0),
        citation="McFeeters (1996) — open surface water detection (distinct from Gao NDMI).",
        limitations=(
            "Designed to delineate open surface water bodies; not a canopy moisture index (use NDMI for vegetation water content).",
            "Built-up surfaces and wet dark soils can produce false positives.",
            "Cloud shadows strongly confound surface-water thresholding.",
        ),
        uses_resampled_band=False,
    ),
    "EVI": IndexSpec(
        name="EVI",
        full_name="Enhanced Vegetation Index",
        formula="2.5 * (B08 - B04) / (B08 + 6 * B04 - 7.5 * B02 + 1)",
        required_bands=("B08", "B04", "B02"),
        native_resolution_m=10,
        output_range=None,  # Not mathematically bounded to [-1, 1] — preserve finite valid values
        typical_range=(-1.0, 1.0),
        citation="Huete et al. (2002) — requires surface reflectance scaled strictly to [0, 1].",
        limitations=(
            "Uses fixed soil/atmosphere adjustment constants (L=1, C1=6, C2=7.5, G=2.5) strictly valid only for surface reflectance scaled to [0, 1].",
            "Unlike normalized-difference indices, EVI is NOT mathematically bounded to [-1, 1]: finite values outside [-1, 1] are preserved and flagged as unusual for scientific inspection (not converted to NaN).",
            "Sensitive to residual blue-band aerosol contamination and thin cirrus; near-zero denominators (|den| <= eps) and non-finite results remain strictly NaN.",
        ),
        uses_resampled_band=False,
    ),
}


@dataclass(frozen=True)
class IndexComputation:
    spec: IndexSpec
    values: np.ndarray  # float32 array; invalid pixels strictly NaN
    valid_reflectance_mask: np.ndarray  # bool mask: all required bands finite & in reflectance range
    zero_denominator_mask: np.ndarray  # bool mask: abs(denom) <= eps
    out_of_range_mask: np.ndarray  # bool mask: finite result outside hard mathematical bounds (always False for EVI)
    unusual_value_mask: np.ndarray  # bool mask: finite kept value outside typical_range (e.g., EVI outside [-1, 1])
    band_native_resolutions_m: Dict[str, int]
    resampling_method: ResamplingMethod
    reflectance_scale_note: str
    invalid_pixel_counts: Dict[str, int]
    unusual_value_count: int


def normalize_reflectance(
    raw_array: np.ndarray,
    *,
    quantification_value: float = 10000.0,
    boa_add_offset: float = 0.0,
) -> np.ndarray:
    """
    Converts integer Sentinel-2 L2A Digital Numbers (DN) to unitless surface reflectance
    using: ``reflectance = (DN + boa_add_offset) / quantification_value``.

    Note: Sentinel-2 Processing Baseline 04.00+ (since 2022-01-25) applies
    ``boa_add_offset = -1000`` and ``quantification_value = 10000``.
    """
    if quantification_value <= 0:
        raise SpectralInputError("quantification_value must be strictly positive.")
    arr = np.asarray(raw_array, dtype=np.float32)
    return (arr + np.float32(boa_add_offset)) / np.float32(quantification_value)


def _validate_2d_array(arr: Any, name: str) -> np.ndarray:
    if arr is None:
        raise SpectralInputError(f"Missing required band '{name}'.")
    out = np.asarray(arr)
    if out.ndim != 2:
        raise SpectralInputError(
            f"Band '{name}' must be a 2D array; received shape {out.shape} ({out.ndim}D)."
        )
    if out.size == 0:
        raise SpectralInputError(f"Band '{name}' is empty (shape {out.shape}).")
    if out.size > MAX_RASTER_PIXELS:
        raise SpectralInputError(
            f"Band '{name}' has {out.size} pixels, exceeding MAX_RASTER_PIXELS ({MAX_RASTER_PIXELS})."
        )
    return out


def resample_array(
    arr: np.ndarray,
    target_shape: Tuple[int, int],
    method: ResamplingMethod = "nearest_neighbor",
) -> np.ndarray:
    """
    Lightweight pure-NumPy 2D resampling (e.g., Sentinel-2 20 m B11/SCL -> 10 m grid).

    - ``nearest_neighbor`` preserves exact discrete classes (required for SCL) and
      original reflectance values without fabricating intermediate values.
    - ``bilinear`` performs linear interpolation for continuous reflectance bands only
      (never allowed for discrete SCL).
    - Neither method creates additional native spatial resolution.
    """
    src = _validate_2d_array(arr, "resample_input")
    if len(target_shape) != 2 or target_shape[0] <= 0 or target_shape[1] <= 0:
        raise SpectralInputError(f"Invalid target_shape {target_shape}.")
    th, tw = target_shape
    if th * tw > MAX_RASTER_PIXELS:
        raise SpectralInputError(
            f"Target raster shape {target_shape} exceeds MAX_RASTER_PIXELS ({MAX_RASTER_PIXELS})."
        )
    if src.shape == target_shape:
        return src.copy()

    sh, sw = src.shape
    if method == "nearest_neighbor":
        row_idx = np.clip(
            np.floor((np.arange(th) + 0.5) * sh / th).astype(np.int64),
            0,
            sh - 1,
        )
        col_idx = np.clip(
            np.floor((np.arange(tw) + 0.5) * sw / tw).astype(np.int64),
            0,
            sw - 1,
        )
        return src[np.ix_(row_idx, col_idx)].copy()

    if method == "bilinear":
        src_f = src.astype(np.float32, copy=False)
        y = np.clip((np.arange(th) + 0.5) * sh / th - 0.5, 0.0, sh - 1.0)
        x = np.clip((np.arange(tw) + 0.5) * sw / tw - 0.5, 0.0, sw - 1.0)
        y0 = np.floor(y).astype(np.int64)
        x0 = np.floor(x).astype(np.int64)
        y1 = np.minimum(y0 + 1, sh - 1)
        x1 = np.minimum(x0 + 1, sw - 1)
        wy = (y - y0)[:, None].astype(np.float32)
        wx = (x - x0)[None, :].astype(np.float32)

        v00 = src_f[np.ix_(y0, x0)]
        v01 = src_f[np.ix_(y0, x1)]
        v10 = src_f[np.ix_(y1, x0)]
        v11 = src_f[np.ix_(y1, x1)]

        # Propagate NaN/inf honestly: if any contributing neighbor is non-finite, output NaN
        out = (
            v00 * (1.0 - wy) * (1.0 - wx)
            + v01 * (1.0 - wy) * wx
            + v10 * wy * (1.0 - wx)
            + v11 * wy * wx
        )
        return out.astype(np.float32, copy=False)

    raise SpectralInputError(
        f"Unsupported resampling method '{method}'. Expected 'nearest_neighbor' or 'bilinear'."
    )


def _prepare_band_map(
    bands: Dict[str, np.ndarray],
    spec: IndexSpec,
    *,
    allow_resample_b11: bool,
    b11_resampling: ResamplingMethod,
    min_reflectance: float,
    max_reflectance: float,
) -> Tuple[Dict[str, np.ndarray], ResamplingMethod, Tuple[int, int]]:
    missing = [b for b in spec.required_bands if b not in bands or bands[b] is None]
    if missing:
        raise SpectralInputError(
            f"Index '{spec.name}' requires bands {list(spec.required_bands)}; missing {missing}."
        )

    validated: Dict[str, np.ndarray] = {}
    for bname in spec.required_bands:
        arr = _validate_2d_array(bands[bname], bname)
        if not np.issubdtype(arr.dtype, np.number) or arr.dtype == np.bool_:
            raise SpectralInputError(f"Band '{bname}' must contain numeric values; received dtype {arr.dtype}.")
        validated[bname] = arr.astype(np.float32, copy=False)

    # Determine target shape: 10 m reference band shape if present, else first band
    ref_band = "B08" if "B08" in validated else spec.required_bands[0]
    target_shape = validated[ref_band].shape
    applied_resampling: ResamplingMethod = "none"

    for bname in spec.required_bands:
        if validated[bname].shape != target_shape:
            if bname == "B11" and allow_resample_b11:
                if b11_resampling not in ("nearest_neighbor", "bilinear"):
                    raise SpectralInputError(
                        f"Invalid B11 resampling method '{b11_resampling}'."
                    )
                validated[bname] = resample_array(
                    validated[bname], target_shape, method=b11_resampling
                )
                applied_resampling = b11_resampling
            else:
                raise SpectralInputError(
                    f"Shape mismatch for index '{spec.name}': band '{bname}' has shape "
                    f"{validated[bname].shape}, expected {target_shape}."
                )

    if min_reflectance >= max_reflectance:
        raise SpectralInputError("min_reflectance must be strictly less than max_reflectance.")

    return validated, applied_resampling, target_shape


def compute_spectral_index(
    index_name: str,
    bands: Dict[str, np.ndarray],
    *,
    eps: float = DEFAULT_DENOMINATOR_EPS,
    min_reflectance: float = DEFAULT_MIN_REFLECTANCE,
    max_reflectance: float = DEFAULT_MAX_REFLECTANCE,
    allow_resample_b11: bool = False,
    b11_resampling: ResamplingMethod = "nearest_neighbor",
) -> IndexComputation:
    """
    Computes a single Sentinel-2 spectral index with full vectorized numerical validation.

    Invalid pixels (non-finite, out-of-range reflectance, zero/near-zero denominator, or
    index output outside the canonical theoretical range) are strictly set to ``np.nan``.
    """
    key = (index_name or "").strip().upper()
    if key not in INDEX_SPECS:
        raise SpectralInputError(
            f"Unsupported index '{index_name}'. Supported indices: {', '.join(INDEX_SPECS.keys())}."
        )
    if eps <= 0 or not np.isfinite(eps):
        raise SpectralInputError("Denominator epsilon must be a positive finite number.")

    spec = INDEX_SPECS[key]
    prepared, resampling_used, target_shape = _prepare_band_map(
        bands,
        spec,
        allow_resample_b11=allow_resample_b11,
        b11_resampling=b11_resampling,
        min_reflectance=min_reflectance,
        max_reflectance=max_reflectance,
    )

    valid_refl = np.ones(target_shape, dtype=bool)
    non_finite_mask = np.zeros(target_shape, dtype=bool)
    out_of_refl_bounds_mask = np.zeros(target_shape, dtype=bool)

    for bname in spec.required_bands:
        b = prepared[bname]
        fin = np.isfinite(b)
        non_finite_mask |= ~fin
        in_rng = fin & (b >= min_reflectance) & (b <= max_reflectance)
        out_of_refl_bounds_mask |= fin & ~in_rng
        valid_refl &= in_rng

    with np.errstate(divide="ignore", invalid="ignore"):
        if key == "NDVI":
            b08, b04 = prepared["B08"], prepared["B04"]
            num = b08 - b04
            den = b08 + b04
        elif key == "NDMI":
            b08, b11 = prepared["B08"], prepared["B11"]
            num = b08 - b11
            den = b08 + b11
        elif key == "NDWI":
            b03, b08 = prepared["B03"], prepared["B08"]
            num = b03 - b08
            den = b03 + b08
        elif key == "EVI":
            b08, b04, b02 = prepared["B08"], prepared["B04"], prepared["B02"]
            num = np.float32(2.5) * (b08 - b04)
            den = b08 + np.float32(6.0) * b04 - np.float32(7.5) * b02 + np.float32(1.0)
        else:  # pragma: no cover
            raise SpectralInputError(f"Unhandled index '{key}'.")

        zero_denom = valid_refl & (~np.isfinite(den) | (np.abs(den) <= eps))
        computable = valid_refl & ~zero_denom
        raw_out = np.full(target_shape, np.nan, dtype=np.float32)
        raw_out[computable] = (num[computable] / den[computable]).astype(np.float32)

    non_finite_result = computable & ~np.isfinite(raw_out)
    raw_out[non_finite_result] = np.nan

    # Hard bounds apply strictly to normalized-difference indices (NDVI/NDMI/NDWI).
    # For EVI (output_range=None), finite values outside typical_range [-1, 1] are KEPT
    # and flagged in unusual_value_mask rather than silently discarded as NaN.
    if spec.output_range is not None:
        low, high = spec.output_range
        out_of_range = computable & ~non_finite_result & ((raw_out < low) | (raw_out > high))
        raw_out[out_of_range] = np.nan
    else:
        out_of_range = np.zeros(target_shape, dtype=bool)

    typ_low, typ_high = spec.typical_range
    unusual_value_mask = (
        computable
        & np.isfinite(raw_out)
        & ((raw_out < typ_low) | (raw_out > typ_high))
    )

    band_native_res = {b: BAND_SPECS[b].native_resolution_m for b in spec.required_bands}

    return IndexComputation(
        spec=spec,
        values=raw_out,
        valid_reflectance_mask=valid_refl,
        zero_denominator_mask=zero_denom,
        out_of_range_mask=out_of_range,
        unusual_value_mask=unusual_value_mask,
        band_native_resolutions_m=band_native_res,
        resampling_method=resampling_used,
        reflectance_scale_note=(
            f"Assumes unitless surface reflectance scaled to [{min_reflectance}, {max_reflectance}] "
            "(e.g., Sentinel-2 L2A DN / 10000 after applying BOA_ADD_OFFSET if applicable)."
        ),
        invalid_pixel_counts={
            "non_finite_input": int(np.count_nonzero(non_finite_mask)),
            "out_of_reflectance_range": int(np.count_nonzero(out_of_refl_bounds_mask)),
            "zero_or_near_zero_denominator": int(np.count_nonzero(zero_denom)),
            "non_finite_result": int(np.count_nonzero(non_finite_result)),
            "index_out_of_range": int(np.count_nonzero(out_of_range)),
        },
        unusual_value_count=int(np.count_nonzero(unusual_value_mask)),
    )


def list_supported_indices() -> List[Dict[str, object]]:
    """Returns serializable metadata for all implemented spectral indices."""
    return [
        {
            "name": s.name,
            "full_name": s.full_name,
            "formula": s.formula,
            "required_bands": list(s.required_bands),
            "band_native_resolutions_m": {b: BAND_SPECS[b].native_resolution_m for b in s.required_bands},
            "native_resolution_m": s.native_resolution_m,
            "output_range": list(s.output_range) if s.output_range is not None else None,
            "typical_range": list(s.typical_range),
            "uses_resampled_band": s.uses_resampled_band,
            "citation": s.citation,
            "limitations": list(s.limitations),
            "engine_version": ENGINE_VERSION,
        }
        for s in INDEX_SPECS.values()
    ]
