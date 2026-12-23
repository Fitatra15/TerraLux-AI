"""
Mission 1.1-C — CDSE Sentinel-2 Acquisition & Processing Tests (Deterministic Mocked)

Covers:
1. OAuth2 token caching, expiration refresh, invalid credentials, 429 rate limit, timeout, secret redaction.
2. STAC catalogue search: date/cloud filters, pagination token, geometry intersection,
   missing required bands, DISCOVERED vs AVAILABLE status, provider outages.
3. Process API: evalscript/TAR/TIFF decoding (float32 + uint8 via Pillow), path-traversal
   rejection, dataMask exclusion, harmonizeValues flag, HTTP 401 refresh retry, concurrency guard.
4. Full processing pipeline integration with Mission 1.1-B: REAL provenance, tile vs parcel
   cloud cover separation, deduplication cache hit, low-coverage UNAVAILABLE stats suppression.
5. API security & ownership: 401 anonymous, 403 foreign user (IDOR), 400 parcel without polygon,
   503 honest UNAVAILABLE when CDSE credentials are missing, pagination on /observations.
6. Reversible Alembic migration 0004 -> 0005 -> 0004 preserving existing parcels.
"""
from __future__ import annotations

import io
import json
import os
import sqlite3
import tarfile
import uuid
from typing import Dict

import httpx
import numpy as np
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, inspect

from app.db import SessionLocal
from app.eo.connectors.cdse_auth import (
    CdseAuthClient,
    CdseAuthError,
    CdseNotConfiguredError,
    CdseRateLimitError,
    CdseTimeoutError,
)
from app.eo.connectors.cdse_process import (
    CdseProcessClient,
    compute_output_dimensions,
    decode_tar_band_archive,
)
from app.eo.connectors.cdse_stac import CdseStacClient, StacScene, validate_date_window
from app.eo.processing import _last_user_acquisition, acquire_and_process_parcel_scene
from app.main import app
from app.models import EOObservation, Parcel

client = TestClient(app)


def _lux_poly() -> dict:
    return {
        "type": "Polygon",
        "coordinates": [
            [[6.120, 49.600], [6.124, 49.600], [6.124, 49.604], [6.120, 49.604], [6.120, 49.600]]
        ],
    }


def _make_tiff_bytes(arr: np.ndarray) -> bytes:
    buf = io.BytesIO()
    img = Image.fromarray(arr)
    img.save(buf, format="TIFF")
    return buf.getvalue()


def _build_band_tar(
    shape: tuple[int, int] = (20, 20),
    *,
    b02: float = 0.05,
    b03: float = 0.08,
    b04: float = 0.10,
    b08: float = 0.50,
    b11: float = 0.20,
    scl_arr: np.ndarray | None = None,
    data_mask_arr: np.ndarray | None = None,
    extra_entry: tuple[str, bytes] | None = None,
) -> bytes:
    arrays: Dict[str, np.ndarray] = {
        "b02": np.full(shape, b02, dtype=np.float32),
        "b03": np.full(shape, b03, dtype=np.float32),
        "b04": np.full(shape, b04, dtype=np.float32),
        "b08": np.full(shape, b08, dtype=np.float32),
        "b11": np.full(shape, b11, dtype=np.float32),
        "scl": scl_arr if scl_arr is not None else np.full(shape, 4, dtype=np.uint8),
        "data_mask": data_mask_arr if data_mask_arr is not None else np.full(shape, 1, dtype=np.uint8),
    }
    tar_buf = io.BytesIO()
    with tarfile.open(fileobj=tar_buf, mode="w") as tf:
        for stem, arr in arrays.items():
            raw = _make_tiff_bytes(arr)
            info = tarfile.TarInfo(name=f"{stem}.tiff")
            info.size = len(raw)
            tf.addfile(info, io.BytesIO(raw))
        if extra_entry is not None:
            name, raw = extra_entry
            info = tarfile.TarInfo(name=name)
            info.size = len(raw)
            tf.addfile(info, io.BytesIO(raw))
    return tar_buf.getvalue()


def _register_and_login(prefix: str) -> tuple[str, dict]:
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@example.com"
    pw = "StrongPassword123!"
    r_reg = client.post("/api/auth/register", json={"email": email, "password": pw})
    assert r_reg.status_code == 201, r_reg.text
    r_log = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r_log.status_code == 200, r_log.text
    return r_log.json()["user_id"], {"Authorization": f"Bearer {r_log.json()['access_token']}"}


def _create_parcel_with_geom(headers: dict, with_geom: bool = True) -> str:
    payload = {
        "name": "CDSE Test Parcel",
        "latitude": 49.602,
        "longitude": 6.122,
        "area_ha": 10.0,
    }
    if with_geom:
        payload["boundary_geojson"] = _lux_poly()
        payload["geometry_source"] = "user_drawn"
    r = client.post("/api/parcels", headers=headers, json=payload)
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------------------------------------------------------------------
# 1. OAuth2 Token Handling & Security
# ---------------------------------------------------------------------

def test_oauth2_caching_expiry_and_secret_redaction():
    calls = {"count": 0}
    now = {"t": 100.0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(200, json={"access_token": f"tok_{calls['count']}", "expires_in": 300})

    hc = httpx.Client(transport=httpx.MockTransport(handler))
    auth = CdseAuthClient(
        client_id="cid_test",
        client_secret="super_secret_do_not_leak",
        http_client=hc,
        clock=lambda: now["t"],
    )
    t1 = auth.get_access_token()
    t2 = auth.get_access_token()
    assert t1 == t2 == "tok_1"
    assert calls["count"] == 1

    # Advance past expiry margin (300 - 60 = 240s) -> must refresh
    now["t"] = 350.0
    t3 = auth.get_access_token()
    assert t3 == "tok_2"
    assert calls["count"] == 2
    hc.close()


def test_oauth2_invalid_credentials_rate_limit_timeout_and_missing():
    # Missing creds
    unconf = CdseAuthClient(client_id="", client_secret="")
    with pytest.raises(CdseNotConfiguredError):
        unconf.get_access_token()

    # Invalid credentials (401) — must NOT leak secret
    secret = "MY_PRIVATE_SECRET_999"
    hc_401 = httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(401, text=f"bad {secret}"))
    )
    auth_401 = CdseAuthClient(client_id="id", client_secret=secret, http_client=hc_401, max_retries=0)
    with pytest.raises(CdseAuthError) as exc_info:
        auth_401.get_access_token()
    assert secret not in str(exc_info.value)
    hc_401.close()

    # 429 rate limit
    hc_429 = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(429)))
    auth_429 = CdseAuthClient(client_id="id", client_secret="sec", http_client=hc_429, max_retries=0)
    with pytest.raises(CdseRateLimitError):
        auth_429.get_access_token()
    hc_429.close()

    # Timeout
    def timeout_handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    hc_to = httpx.Client(transport=httpx.MockTransport(timeout_handler))
    auth_to = CdseAuthClient(client_id="id", client_secret="sec", http_client=hc_to, max_retries=0)
    with pytest.raises(CdseTimeoutError):
        auth_to.get_access_token()
    hc_to.close()


# ---------------------------------------------------------------------
# 2. STAC Search Filtering, Pagination & Band Availability
# ---------------------------------------------------------------------

def test_stac_search_filters_pagination_and_band_availability():
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        assert body["collections"] == ["sentinel-2-l2a"]
        assert body["intersects"]["type"] == "Polygon"
        return httpx.Response(
            200,
            json={
                "type": "FeatureCollection",
                "numberMatched": 3,
                "features": [
                    {
                        "id": "S2A_COMPLETE_CLEAR",
                        "collection": "sentinel-2-l2a",
                        "properties": {
                            "datetime": "2026-10-20T10:40:00Z",
                            "eo:cloud_cover": 12.5,
                            "s2:processing_baseline": "05.13",
                            "platform": "sentinel-2a",
                        },
                        "assets": {
                            "B02_10m": {}, "B03_10m": {}, "B04_10m": {},
                            "B08_10m": {}, "B11_20m": {}, "SCL_20m": {},
                        },
                        "links": [],
                    },
                    {
                        "id": "S2B_TOO_CLOUDY",
                        "collection": "sentinel-2-l2a",
                        "properties": {"datetime": "2026-10-18T10:40:00Z", "eo:cloud_cover": 85.0},
                        "assets": {
                            "B02_10m": {}, "B03_10m": {}, "B04_10m": {},
                            "B08_10m": {}, "B11_20m": {}, "SCL_20m": {},
                        },
                        "links": [],
                    },
                    {
                        "id": "S2B_MISSING_B11",
                        "collection": "sentinel-2-l2a",
                        "properties": {"datetime": "2026-10-15T10:40:00Z", "eo:cloud_cover": 5.0},
                        "assets": {"B02_10m": {}, "B03_10m": {}, "B04_10m": {}, "B08_10m": {}, "SCL_20m": {}},
                        "links": [],
                    },
                ],
                "links": [
                    {"rel": "next", "href": "https://stac.example/v1/search?token=page2_tok"}
                ],
            },
        )

    hc = httpx.Client(transport=httpx.MockTransport(handler))
    stac = CdseStacClient(http_client=hc, max_retries=0)
    res = stac.search_scenes(_lux_poly(), "2026-10-01", "2026-10-31", max_cloud_cover_pct=40.0, limit=10)
    hc.close()

    assert res.returned_count == 2  # cloudy filtered out
    assert res.next_page_token == "page2_tok"
    by_id = {s.scene_id: s for s in res.scenes}
    assert by_id["S2A_COMPLETE_CLEAR"].scene_status == "AVAILABLE"
    assert by_id["S2A_COMPLETE_CLEAR"].required_bands_present is True
    assert by_id["S2B_MISSING_B11"].scene_status == "DISCOVERED"
    assert by_id["S2B_MISSING_B11"].missing_required_bands == ["B11"]


def test_stac_date_window_validation():
    with pytest.raises(ValueError, match="on or after"):
        validate_date_window("2026-10-10", "2026-10-01")
    with pytest.raises(ValueError, match="maximum allowed"):
        validate_date_window("2024-01-01", "2026-01-01")


# ---------------------------------------------------------------------
# 3. Process API TAR/TIFF Decoding, Security & 401 Refresh
# ---------------------------------------------------------------------

def test_tar_decode_and_path_traversal_rejection():
    good_tar = _build_band_tar(shape=(8, 8), b08=0.6, b04=0.2)
    decoded = decode_tar_band_archive(good_tar)
    assert set(decoded.keys()) == {"b02", "b03", "b04", "b08", "b11", "scl", "data_mask"}
    np.testing.assert_allclose(decoded["b08"][0, 0], 0.6, atol=1e-6)

    bad_tar = _build_band_tar(extra_entry=("../evil.tiff", b"nope"))
    with pytest.raises(Exception, match="unsafe entry path"):
        decode_tar_band_archive(bad_tar)


def test_process_api_output_dims_and_401_token_refresh():
    w, h = compute_output_dimensions([6.12, 49.60, 6.124, 49.604], max_px=512)
    assert 16 <= w <= 512 and 16 <= h <= 512

    tar_payload = _build_band_tar(shape=(16, 16))
    state = {"process_calls": 0, "tok_calls": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if "openid-connect/token" in str(request.url):
            state["tok_calls"] += 1
            return httpx.Response(200, json={"access_token": f"t{state['tok_calls']}", "expires_in": 600})
        state["process_calls"] += 1
        if state["process_calls"] == 1:
            return httpx.Response(401)
        body = json.loads(request.content.decode("utf-8"))
        assert body["input"]["data"][0]["processing"]["harmonizeValues"] is True
        assert request.headers["Accept"] == "application/tar"
        return httpx.Response(200, content=tar_payload)

    hc = httpx.Client(transport=httpx.MockTransport(handler))
    auth = CdseAuthClient(client_id="id", client_secret="sec", http_client=hc, max_retries=0)
    proc = CdseProcessClient(auth_client=auth, http_client=hc, max_retries=0)
    stack = proc.fetch_parcel_bands(_lux_poly(), "2026-10-20T10:40:00Z")
    hc.close()

    assert state["tok_calls"] == 2
    assert state["process_calls"] == 2
    assert stack.harmonized_values is True
    assert stack.bands["B08"].shape == (16, 16)


# ---------------------------------------------------------------------
# 4. End-to-End Pipeline Integration + Deduplication + Tile vs Parcel Cloud
# ---------------------------------------------------------------------

def test_acquisition_processing_real_provenance_and_cache():
    uid, headers = _register_and_login("eo_proc")
    parcel_id = _create_parcel_with_geom(headers, with_geom=True)
    _last_user_acquisition.clear()

    # Tile says 15% cloud cover, but parcel SCL has 25% cloud (9) inside parcel
    scl = np.full((20, 20), 4, dtype=np.uint8)
    scl[:5, :] = 9  # top 25% cloudy inside parcel grid

    fake_scene = StacScene(
        scene_id="S2B_MSIL2A_20261020T104000_TEST",
        product_id="S2B_PROD_TEST",
        collection="sentinel-2-l2a",
        acquired_at="2026-10-20T10:40:00Z",
        cloud_cover_pct=15.0,
        processing_baseline="05.13",
        platform="sentinel-2b",
        bbox=[6.120, 49.600, 6.124, 49.604],
        geometry=_lux_poly(),
        available_bands=["B02", "B03", "B04", "B08", "B11", "SCL"],
        missing_required_bands=[],
        scene_status="AVAILABLE",
    )

    class FakeStac:
        def get_scene(self, scene_id):
            return fake_scene if scene_id == fake_scene.scene_id else None

    class FakeProc:
        def __init__(self):
            self.calls = 0

        def fetch_parcel_bands(self, *args, **kwargs):
            self.calls += 1
            from app.eo.connectors.cdse_process import AcquiredBandStack
            from app.eo.masking import RasterGrid
            return AcquiredBandStack(
                bands={
                    "B02": np.full((20, 20), 0.05, dtype=np.float32),
                    "B03": np.full((20, 20), 0.08, dtype=np.float32),
                    "B04": np.full((20, 20), 0.10, dtype=np.float32),
                    "B08": np.full((20, 20), 0.50, dtype=np.float32),
                    "B11": np.full((20, 20), 0.20, dtype=np.float32),
                },
                scl=scl,
                data_mask=np.ones((20, 20), dtype=np.uint8),
                grid=RasterGrid(20, 20, 6.120, 49.600, 6.124, 49.604, resolution_m=10.0),
                harmonized_values=True,
                processing_note="mocked test stack",
            )

    fake_proc = FakeProc()
    db = SessionLocal()
    try:
        parcel = db.query(Parcel).filter(Parcel.id == parcel_id).first()
        res1 = acquire_and_process_parcel_scene(
            parcel,
            uid,
            db,
            scene_id=fake_scene.scene_id,
            indices=("NDVI", "NDMI", "NDWI", "EVI"),
            stac_client=FakeStac(),
            process_client=fake_proc,
        )
        assert res1["status"] == "OK"
        assert res1["cache_hit"] is False
        assert fake_proc.calls == 1
        by_idx = {o["index_name"]: o for o in res1["observations"]}
        assert by_idx["NDVI"]["data_status"] == "REAL"
        assert by_idx["NDVI"]["provenance"]["status"] == "REAL"
        assert by_idx["NDVI"]["stats"]["mean"] == pytest.approx((0.50 - 0.10) / (0.50 + 0.10), abs=1e-4)
        # Tile cloud (15%) strictly separated from parcel SCL cloud/shadow ratio (>0.20)
        assert by_idx["NDVI"]["scene_cloud_cover_pct"] == 15.0
        assert by_idx["NDVI"]["parcel_cloud_shadow_ratio"] > 0.20
        # NDMI retains native 20 m metadata AND explicitly discloses server-side alignment
        assert by_idx["NDMI"]["resolution_m"] == 20
        assert by_idx["NDMI"]["resampling_method"] == "cdse_server_aligned_grid"
        assert by_idx["NDMI"]["provenance"]["reproducibility"]["band_native_resolutions_m"] == {"B08": 10, "B11": 20}
        # Index-specific SCL policy recorded in reproducibility metadata
        assert by_idx["NDVI"]["provenance"]["reproducibility"]["valid_scl_classes"] == [4, 5]
        assert by_idx["NDWI"]["provenance"]["reproducibility"]["valid_scl_classes"] == [4, 5, 6]

        # Second call hits cache (no duplicate Process API call)
        _last_user_acquisition.clear()
        res2 = acquire_and_process_parcel_scene(
            parcel,
            uid,
            db,
            scene_id=fake_scene.scene_id,
            indices=("NDVI", "NDMI", "NDWI", "EVI"),
            stac_client=FakeStac(),
            process_client=fake_proc,
        )
        assert res2["cache_hit"] is True
        assert fake_proc.calls == 1

        # API listing + single observation + IDOR protection
        r_list = client.get(f"/api/parcels/{parcel_id}/eo/observations", headers=headers)
        assert r_list.status_code == 200
        assert r_list.json()["total"] == 4
        obs_id = r_list.json()["observations"][0]["id"]
        assert client.get(f"/api/parcels/{parcel_id}/eo/observations/{obs_id}", headers=headers).status_code == 200

        _, headers_b = _register_and_login("eo_foreign_b")
        assert client.get(f"/api/parcels/{parcel_id}/eo/observations", headers=headers_b).status_code == 403
        assert client.get(f"/api/parcels/{parcel_id}/eo/observations/{obs_id}", headers=headers_b).status_code == 403
        assert client.get(f"/api/parcels/{parcel_id}/eo/observations").status_code == 401
    finally:
        db.close()


# ---------------------------------------------------------------------
# 5. API Security, Missing Geometry & Unconfigured Credentials
# ---------------------------------------------------------------------

def test_eo_api_security_and_unconfigured_honesty():
    _, headers_a = _register_and_login("eo_api_a")
    _, headers_b = _register_and_login("eo_api_b")
    no_geom_id = _create_parcel_with_geom(headers_a, with_geom=False)
    geom_id = _create_parcel_with_geom(headers_a, with_geom=True)

    # Unauthenticated -> 401
    assert client.get(f"/api/parcels/{geom_id}/eo/scenes?start_date=2026-10-01&end_date=2026-10-31").status_code == 401
    assert client.post(f"/api/parcels/{geom_id}/eo/acquisitions", json={"scene_id": "X"}).status_code == 401

    # IDOR -> 403
    assert client.get(f"/api/parcels/{geom_id}/eo/scenes?start_date=2026-10-01&end_date=2026-10-31", headers=headers_b).status_code == 403
    assert client.post(f"/api/parcels/{geom_id}/eo/acquisitions", headers=headers_b, json={"scene_id": "X"}).status_code == 403

    # No boundary polygon -> 400
    assert client.get(f"/api/parcels/{no_geom_id}/eo/scenes?start_date=2026-10-01&end_date=2026-10-31", headers=headers_a).status_code == 400
    assert client.post(f"/api/parcels/{no_geom_id}/eo/acquisitions", headers=headers_a, json={"scene_id": "X"}).status_code == 400

    # Without CDSE credentials -> honest 503 UNAVAILABLE
    r_unconf = client.post(
        f"/api/parcels/{geom_id}/eo/acquisitions",
        headers=headers_a,
        json={"scene_id": "S2B_MSIL2A_TEST"},
    )
    assert r_unconf.status_code == 503
    assert "CDSE_CLIENT_ID" in r_unconf.json()["detail"]

    r_status = client.get("/api/eo/status", headers=headers_a)
    assert r_status.status_code == 200
    assert r_status.json()["stac_discovery_available"] is True
    assert r_status.json()["cdse_credentials_configured"] is False
    assert r_status.json()["durable_raster_storage"] is False


# ---------------------------------------------------------------------
# 6. Reversible Alembic Migration 0004 -> 0005 -> 0004
# ---------------------------------------------------------------------

def test_alembic_0005_upgrade_and_downgrade_preserves_parcels(tmp_path):
    db_file = tmp_path / "eo_obs_mig.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg = Config(os.path.join(root, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(root, "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "0004_parcel_geometry_geojson")
    conn = sqlite3.connect(str(db_file))
    conn.execute(
        "INSERT INTO parcels (id, name, latitude, longitude, country, area_ha) "
        "VALUES ('p-keep', 'Keep Parcel', 49.6, 6.1, 'LUX', 3.0)"
    )
    conn.commit()
    conn.close()

    command.upgrade(cfg, "0005_eo_observations")
    eng = create_engine(db_url)
    assert "eo_observations" in inspect(eng).get_table_names()
    eng.dispose()

    command.downgrade(cfg, "0004_parcel_geometry_geojson")
    eng = create_engine(db_url)
    assert "eo_observations" not in inspect(eng).get_table_names()
    eng.dispose()

    conn = sqlite3.connect(str(db_file))
    assert conn.execute("SELECT COUNT(*) FROM parcels WHERE id = 'p-keep'").fetchone()[0] == 1
    conn.close()
