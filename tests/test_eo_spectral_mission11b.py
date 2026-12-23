"""
Mission 1.1-B — Spectral Indices & Scientific Quality Engine Tests

Verifies analytically calculated reference values (NOT self-generated outputs) for:
- NDVI, NDMI (Gao), NDWI (McFeeters), EVI
- Zero & near-zero denominators, NaN, infinity, negative & >1 reflectance
- Missing bands, shape mismatches, non-2D/empty/oversized arrays
- Reflectance DN normalization including Sentinel-2 PB 04.00+ BOA_ADD_OFFSET
- Explicit 20 m -> 10 m resampling policy (nearest_neighbor vs bilinear; SCL strictly nearest)
- All 12 Sentinel-2 L2A SCL classes (0..11) + configurable QualityPolicy
- Separation of cloud/shadow ratio from general invalid-pixel ratio
- Operational thresholds (20% descriptive stats, 60% change detection)
- Exact parcel-level rasterization: Polygon, interior hole, MultiPolygon, pixel_center vs all_touched
- Deterministic outputs, canonical ProvenanceRecord (SIMULATED default), and GET /api/eo/status (401/200)
"""
from __future__ import annotations

import uuid
import warnings

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.eo import (
    CLOUD_AND_SHADOW_SCL_CODES,
    ENGINE_VERSION,
    MAX_RASTER_PIXELS,
    SCL_CLASSES,
    QualityPolicy,
    QualityStatus,
    RasterGrid,
    SpectralInputError,
    build_scl_mask,
    compute_parcel_spectral_index,
    compute_spectral_index,
    describe_scl_policy,
    normalize_reflectance,
    rasterize_parcel_geometry,
    resample_array,
    summarize_index_quality,
)
from app.main import app
from app.provenance import DataStatus

client = TestClient(app)


def _auth_headers(prefix: str = "eo_user") -> dict:
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    pw = "StrongPassword123!"
    assert client.post("/api/auth/register", json={"email": email, "password": pw}).status_code == 201
    tok = client.post("/api/auth/login", json={"email": email, "password": pw}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


# ---------------------------------------------------------------------
# 1. Analytically Verified Index Formulas
# ---------------------------------------------------------------------

def test_ndvi_known_analytical_values():
    """
    Dense vegetation: B08=0.50, B04=0.05 -> (0.45)/(0.55) = 0.8181818...
    Bare soil:        B08=0.25, B04=0.20 -> (0.05)/(0.45) = 0.1111111...
    Water:            B08=0.02, B04=0.06 -> (-0.04)/(0.08) = -0.5000
    Equal bands:      B08=0.30, B04=0.30 -> 0.0
    """
    b08 = np.array([[0.50, 0.25], [0.02, 0.30]], dtype=np.float32)
    b04 = np.array([[0.05, 0.20], [0.06, 0.30]], dtype=np.float32)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        res = compute_spectral_index("NDVI", {"B08": b08, "B04": b04})
    assert len(caught) == 0
    expected = np.array([[9.0 / 11.0, 1.0 / 9.0], [-0.5, 0.0]], dtype=np.float32)
    np.testing.assert_allclose(res.values, expected, rtol=1e-6, atol=1e-6)
    assert res.spec.native_resolution_m == 10
    assert res.resampling_method == "none"


def test_ndmi_gao_known_analytical_values_and_resampling():
    """
    Gao NDMI = (B08 - B11) / (B08 + B11)
    Case 1: B08=0.40, B11=0.10 -> 0.30 / 0.50 = 0.60 (moist canopy)
    Case 2: B08=0.20, B11=0.30 -> -0.10 / 0.50 = -0.20 (dry/bare)
    """
    b08 = np.array([[0.40, 0.20]], dtype=np.float32)
    b11 = np.array([[0.10, 0.30]], dtype=np.float32)
    res = compute_spectral_index("NDMI", {"B08": b08, "B11": b11})
    np.testing.assert_allclose(res.values, [[0.60, -0.20]], rtol=1e-6, atol=1e-6)
    assert res.spec.native_resolution_m == 20

    # Shape mismatch rejected unless explicitly allowed
    b08_10m = np.full((4, 4), 0.40, dtype=np.float32)
    b11_20m = np.array([[0.10, 0.20], [0.30, 0.40]], dtype=np.float32)
    with pytest.raises(SpectralInputError, match="Shape mismatch"):
        compute_spectral_index("NDMI", {"B08": b08_10m, "B11": b11_20m})

    # Explicitly allowed nearest_neighbor resampling preserves native values
    res_rs = compute_spectral_index(
        "NDMI",
        {"B08": b08_10m, "B11": b11_20m},
        allow_resample_b11=True,
        b11_resampling="nearest_neighbor",
    )
    assert res_rs.resampling_method == "nearest_neighbor"
    assert res_rs.band_native_resolutions_m == {"B08": 10, "B11": 20}
    assert res_rs.spec.native_resolution_m == 20
    assert res_rs.values.shape == (4, 4)
    # Top-left quadrant uses B11=0.10 -> (0.4-0.1)/0.5 = 0.6
    # Bottom-right quadrant uses B11=0.40 -> (0.4-0.4)/0.8 = 0.0
    np.testing.assert_allclose(res_rs.values[0, 0], 0.6, atol=1e-6)
    np.testing.assert_allclose(res_rs.values[3, 3], 0.0, atol=1e-6)


def test_ndwi_mcfeeters_known_analytical_values():
    """
    McFeeters NDWI = (B03 - B08) / (B03 + B08)
    Open water: B03=0.12, B08=0.04 -> 0.08 / 0.16 = +0.50
    Vegetation: B03=0.08, B08=0.42 -> -0.34 / 0.50 = -0.68
    """
    b03 = np.array([[0.12, 0.08]], dtype=np.float32)
    b08 = np.array([[0.04, 0.42]], dtype=np.float32)
    res = compute_spectral_index("NDWI", {"B03": b03, "B08": b08})
    np.testing.assert_allclose(res.values, [[0.50, -0.68]], rtol=1e-6, atol=1e-6)
    assert res.spec.native_resolution_m == 10


def test_evi_known_analytical_values_and_unusual_value_preservation():
    """
    EVI = 2.5 * (B08 - B04) / (B08 + 6*B04 - 7.5*B02 + 1)
    Case 1 (typical): B08=0.40, B04=0.10, B02=0.05
      num = 2.5 * 0.30 = 0.75
      den = 0.40 + 0.60 - 0.375 + 1.0 = 1.625
      EVI = 0.75 / 1.625 = 6 / 13 = 0.46153846...
    Case 2 (unusual > 1, mathematically valid!): B08=0.80, B04=0.04, B02=0.10
      num = 2.5 * 0.76 = 1.90
      den = 0.80 + 0.24 - 0.75 + 1.0 = 1.29
      EVI = 1.90 / 1.29 = 1.4728682... -> MUST be KEPT & flagged unusual (NOT NaN)!
    Case 3 (near-zero denominator): B08=0.0, B04=0.0, B02=1.0/7.5
      den = 0.0 -> MUST become NaN!
    """
    b08 = np.array([[0.40, 0.80, 0.0]], dtype=np.float32)
    b04 = np.array([[0.10, 0.04, 0.0]], dtype=np.float32)
    b02 = np.array([[0.05, 0.10, 1.0 / 7.5]], dtype=np.float32)
    res = compute_spectral_index("EVI", {"B08": b08, "B04": b04, "B02": b02})
    np.testing.assert_allclose(res.values[0, 0], 6.0 / 13.0, rtol=1e-6, atol=1e-6)
    np.testing.assert_allclose(res.values[0, 1], 1.90 / 1.29, rtol=1e-6, atol=1e-6)
    assert res.spec.output_range is None
    assert not res.unusual_value_mask[0, 0]
    assert bool(res.unusual_value_mask[0, 1]) is True
    assert res.unusual_value_count == 1
    assert np.isnan(res.values[0, 2])
    assert res.invalid_pixel_counts["zero_or_near_zero_denominator"] == 1
    assert res.invalid_pixel_counts["index_out_of_range"] == 0


def test_normalize_reflectance_sentinel2_pb04_offset():
    dn = np.array([[1000, 3500, 6000]], dtype=np.int16)
    refl = normalize_reflectance(dn, quantification_value=10000.0, boa_add_offset=-1000.0)
    np.testing.assert_allclose(refl, [[0.0, 0.25, 0.50]], atol=1e-6)


# ---------------------------------------------------------------------
# 2. Numerical Safety & Input Validation
# ---------------------------------------------------------------------

def test_zero_near_zero_nan_inf_negative_and_gt1_inputs():
    b08 = np.array([[0.0, 1e-7, np.nan, np.inf, -0.1, 1.2, 0.4]], dtype=np.float32)
    b04 = np.array([[0.0, 1e-7, 0.1, 0.1, 0.1, 0.1, 0.1]], dtype=np.float32)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        res = compute_spectral_index("NDVI", {"B08": b08, "B04": b04}, eps=1e-6)
    assert len(caught) == 0
    # First 6 pixels must strictly be NaN; only index 6 is valid (0.3/0.5 = 0.6)
    assert np.all(np.isnan(res.values[0, :6]))
    np.testing.assert_allclose(res.values[0, 6], 0.6, atol=1e-6)
    assert res.invalid_pixel_counts["zero_or_near_zero_denominator"] == 2
    assert res.invalid_pixel_counts["non_finite_input"] == 2
    assert res.invalid_pixel_counts["out_of_reflectance_range"] == 2


def test_missing_bands_empty_non2d_and_shape_mismatch():
    with pytest.raises(SpectralInputError, match="missing"):
        compute_spectral_index("NDVI", {"B08": np.ones((2, 2))})
    with pytest.raises(SpectralInputError, match="2D array"):
        compute_spectral_index("NDVI", {"B08": np.ones((4,)), "B04": np.ones((4,))})
    with pytest.raises(SpectralInputError, match="empty"):
        compute_spectral_index("NDVI", {"B08": np.empty((0, 2)), "B04": np.empty((0, 2))})
    with pytest.raises(SpectralInputError, match="Shape mismatch"):
        compute_spectral_index("NDVI", {"B08": np.ones((2, 2)), "B04": np.ones((2, 3))})
    with pytest.raises(SpectralInputError, match="Unsupported index"):
        compute_spectral_index("FAKE_INDEX", {})


def test_memory_guard_max_raster_pixels():
    huge_side = int(np.sqrt(MAX_RASTER_PIXELS)) + 10
    with pytest.raises(SpectralInputError, match="exceeds MAX_RASTER_PIXELS"):
        RasterGrid(height=huge_side, width=huge_side, min_lon=6.0, min_lat=49.0, max_lon=6.1, max_lat=49.1)


def test_resample_bilinear_propagates_nan():
    src = np.array([[0.2, np.nan], [0.4, 0.6]], dtype=np.float32)
    out = resample_array(src, (4, 4), method="bilinear")
    assert out.shape == (4, 4)
    assert np.isnan(out[0, 3])
    assert np.isfinite(out[3, 0])


# ---------------------------------------------------------------------
# 3. SCL Cloud Masking & Quality Thresholds
# ---------------------------------------------------------------------

def test_scl_all_12_classes_documented_and_classified():
    assert set(SCL_CLASSES.keys()) == set(range(12))
    assert set(CLOUD_AND_SHADOW_SCL_CODES) == {3, 8, 9, 10}
    policy_doc = describe_scl_policy()
    assert len(policy_doc["classes"]) == 12

    scl = np.arange(12, dtype=np.int16).reshape(3, 4)
    res = build_scl_mask(scl, (3, 4))
    # Default terrestrial canopy policy: 4 (VEGETATION), 5 (BARE_SOILS) — water (6) excluded
    assert int(np.count_nonzero(res.valid_mask)) == 2
    assert not res.valid_mask[1, 2]  # class 6 (WATER) excluded from canopy default
    assert int(np.count_nonzero(res.cloud_or_shadow_mask)) == 4

    # Surface water policy (NDWI) keeps WATER (6)
    from app.eo import default_quality_policy_for_index
    ndwi_pol = default_quality_policy_for_index("NDWI")
    assert 6 in ndwi_pol.valid_scl_classes
    res_ndwi = build_scl_mask(scl, (3, 4), policy=ndwi_pol)
    assert int(np.count_nonzero(res_ndwi.valid_mask)) == 3
    assert res_ndwi.valid_mask[1, 2]  # class 6 preserved for NDWI

    # NDVI / NDMI / EVI exclude WATER (6) by default
    for canopy_idx in ("NDVI", "NDMI", "EVI"):
        assert 6 not in default_quality_policy_for_index(canopy_idx).valid_scl_classes

    # Configurable override: e.g., flooded paddy rice analysis can opt into class 6, or winter LUX into 11
    custom_pol = QualityPolicy(valid_scl_classes=(4, 5, 7, 11))
    res_custom = build_scl_mask(scl, (3, 4), policy=custom_pol)
    assert int(np.count_nonzero(res_custom.valid_mask)) == 4
    assert not res_custom.valid_mask[1, 2]  # class 6 excluded
    assert res_custom.valid_mask[2, 3]  # class 11 included


def test_pipeline_water_excluded_for_ndvi_but_kept_for_ndwi():
    """Demonstrates index-specific default SCL policy end-to-end inside pipeline."""
    b03 = np.full((1, 4), 0.12, dtype=np.float32)
    b04 = np.full((1, 4), 0.10, dtype=np.float32)
    b08 = np.array([[0.50, 0.50, 0.50, 0.04]], dtype=np.float32)
    scl = np.array([[4, 4, 5, 6]], dtype=np.int16)  # 3 land/veg + 1 open water

    ndvi_res = compute_parcel_spectral_index("NDVI", {"B08": b08, "B04": b04}, scl=scl, is_simulated=True)
    ndwi_res = compute_parcel_spectral_index("NDWI", {"B03": b03, "B08": b08}, scl=scl, is_simulated=True)

    assert ndvi_res.valid_scl_classes == [4, 5]
    assert ndvi_res.quality.valid_pixels == 3
    assert np.isnan(ndvi_res.masked_values[0, 3])  # water pixel excluded from NDVI

    assert ndwi_res.valid_scl_classes == [4, 5, 6]
    assert ndwi_res.quality.valid_pixels == 4
    assert np.isfinite(ndwi_res.masked_values[0, 3])  # water pixel preserved for NDWI
    np.testing.assert_allclose(ndwi_res.masked_values[0, 3], (0.12 - 0.04) / (0.12 + 0.04), atol=1e-6)


def test_quality_thresholds_and_cloud_vs_invalid_separation():
    # 10 pixels total: 5 valid veg (4), 2 cloud high (9), 1 shadow (3), 1 saturated (1), 1 no_data (0)
    idx = np.full((1, 10), 0.50, dtype=np.float32)
    scl = np.array([[4, 4, 4, 4, 4, 9, 9, 3, 1, 0]], dtype=np.int16)
    scl_res = build_scl_mask(scl, (1, 10))
    summary = summarize_index_quality(idx, scl_result=scl_res)

    assert summary.total_pixels == 10
    assert summary.valid_pixels == 5
    assert summary.invalid_pixels == 5
    assert summary.valid_pixel_ratio == 0.5
    assert summary.cloud_and_shadow_pixels == 3  # SCL 9, 9, 3
    assert summary.cloud_and_shadow_ratio == 0.3
    assert summary.non_cloud_invalid_pixels == 2  # SCL 1, 0
    assert summary.status == QualityStatus.LOW_COVERAGE
    assert summary.change_detection_eligible is False
    assert summary.mean == 0.50

    # >= 60% valid -> VALID and change_detection_eligible=True
    scl_good = np.array([[4, 4, 4, 4, 4, 4, 9, 9, 1, 0]], dtype=np.int16)
    sum_good = summarize_index_quality(idx, scl_result=build_scl_mask(scl_good, (1, 10)))
    assert sum_good.status == QualityStatus.VALID
    assert sum_good.change_detection_eligible is True

    # < 20% valid -> UNAVAILABLE and stats MUST be None
    scl_bad = np.array([[4, 9, 9, 9, 9, 8, 8, 3, 1, 0]], dtype=np.int16)
    sum_bad = summarize_index_quality(idx, scl_result=build_scl_mask(scl_bad, (1, 10)))
    assert sum_bad.status == QualityStatus.UNAVAILABLE
    assert sum_bad.change_detection_eligible is False
    assert sum_bad.mean is None
    assert sum_bad.median is None


# ---------------------------------------------------------------------
# 4. Parcel Spatial Masking (Polygon, Hole, MultiPolygon)
# ---------------------------------------------------------------------

def test_parcel_masking_polygon_with_hole_and_exterior_exclusion():
    grid = RasterGrid(height=10, width=10, min_lon=6.0, min_lat=49.0, max_lon=6.01, max_lat=49.01)
    # Outer covers [6.002..6.008, 49.002..49.008] (6x6 = 36 pixels)
    # Hole covers  [6.004..6.006, 49.004..49.006] (2x2 = 4 pixels)
    poly_with_hole = {
        "type": "Polygon",
        "coordinates": [
            [[6.002, 49.002], [6.008, 49.002], [6.008, 49.008], [6.002, 49.008], [6.002, 49.002]],
            [[6.004, 49.004], [6.004, 49.006], [6.006, 49.006], [6.006, 49.004], [6.004, 49.004]],
        ],
    }
    pm = rasterize_parcel_geometry(poly_with_hole, grid, policy="pixel_center")
    assert pm.pixel_count == 32
    assert not pm.mask[0, 0]  # exterior excluded
    assert not pm.mask[5, 5]  # inside hole excluded
    assert pm.mask[3, 3]  # inside valid parcel ring

    # all_touched includes boundary-touching cells -> >= pixel_center
    pm_touch = rasterize_parcel_geometry(poly_with_hole, grid, policy="all_touched")
    assert pm_touch.pixel_count >= pm.pixel_count


def test_parcel_masking_multipolygon_and_full_pipeline_provenance():
    grid = RasterGrid(height=10, width=10, min_lon=49.0, min_lat=-13.01, max_lon=49.01, max_lat=-13.0)
    p1 = [[[49.001, -13.004], [49.004, -13.004], [49.004, -13.001], [49.001, -13.001], [49.001, -13.004]]]
    p2 = [[[49.006, -13.009], [49.009, -13.009], [49.009, -13.006], [49.006, -13.006], [49.006, -13.009]]]
    mp = {"type": "MultiPolygon", "coordinates": [p1, p2]}

    # Put deliberately extreme garbage reflectance OUTSIDE parcel to confirm exclusion
    b08 = np.full((10, 10), 0.99, dtype=np.float32)
    b04 = np.full((10, 10), 0.01, dtype=np.float32)
    scl = np.full((5, 5), 4, dtype=np.int16)  # 20 m native SCL resampled nearest_neighbor

    pm_check = rasterize_parcel_geometry(mp, grid, policy="pixel_center")
    b08[pm_check.mask] = 0.45
    b04[pm_check.mask] = 0.15

    r1 = compute_parcel_spectral_index(
        "NDVI",
        {"B08": b08, "B04": b04},
        scl=scl,
        parcel_geojson=mp,
        grid=grid,
        sensor="Synthetic Sentinel-2 Fixture",
        acquired_at="2026-12-01T07:00:00Z",
        is_simulated=True,
    )
    r2 = compute_parcel_spectral_index(
        "NDVI",
        {"B08": b08, "B04": b04},
        scl=scl,
        parcel_geojson=mp,
        grid=grid,
        sensor="Synthetic Sentinel-2 Fixture",
        acquired_at="2026-12-01T07:00:00Z",
        is_simulated=True,
    )

    # Exact deterministic result inside MultiPolygon: (0.45 - 0.15)/(0.45 + 0.15) = 0.50
    assert r1.quality.total_pixels == 18  # 3x3 + 3x3
    assert r1.quality.mean == 0.50
    assert r1.quality.median == 0.50
    assert r1.quality.std == 0.0
    assert r1.quality.status == QualityStatus.VALID
    assert np.isnan(r1.masked_values[0, 0])  # exterior masked out
    assert r1.provenance.status == DataStatus.SIMULATED
    assert r1.parcel_geometry_hash == r2.parcel_geometry_hash
    assert r1.quality.to_dict() == r2.quality.to_dict()
    assert r1.engine_version == ENGINE_VERSION
    assert "nearest_neighbor resampled" in r1.cloud_mask_method


# ---------------------------------------------------------------------
# 5. Authenticated Status Endpoint (No Secrets, Honest UNAVAILABLE)
# ---------------------------------------------------------------------

def test_eo_status_endpoint_auth_and_honesty():
    assert client.get("/api/eo/status").status_code == 401
    headers = _auth_headers("eo_status")
    res = client.get("/api/eo/status", headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["spectral_engine_ready"] is True
    assert body["satellite_acquisition_connected"] is False
    assert body["acquisition_status"] == "UNAVAILABLE"
    assert body["provenance"]["status"] == "UNAVAILABLE"
    assert {i["name"] for i in body["supported_indices"]} == {"NDVI", "NDMI", "NDWI", "EVI"}
    assert len(body["scl_policy"]["classes"]) == 12
    # Must never leak secret fields, tokens, or API keys
    keys_lower = {k.lower() for k in body.keys()}
    assert "client_secret" not in keys_lower
    assert "access_token" not in keys_lower
    assert "api_key" not in keys_lower
    raw = res.text.lower()
    assert "bearer " not in raw
    assert '"api_key"' not in raw
    assert '"client_secret"' not in raw
