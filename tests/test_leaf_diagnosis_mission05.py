"""
Mission 0.5 tests — Honest computer-vision leaf diagnosis pipeline.
Verifies:
- Real Pillow/NumPy quality & foliage screening (sharpness, resolution, exposure, foliage ratio)
- Zero fabricated predictions when no trained model is deployed
- Pluggable model backend confidence gating (predicted / uncertain / insufficient_evidence)
- Removal of simulated except fallback in POST /parcels/{id}/diagnose
- Auth (401), ownership (403), invalid uploads, and honest frontend labels
"""
import io
import pathlib
from typing import Any, Dict, List

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from app.db import SessionLocal
from app.leaf_diagnosis import LeafModelBackend, OnnxLeafModelBackend, diagnose_image_bytes
from app.main import app
from app.models import Parcel

client = TestClient(app)
ROOT = pathlib.Path(__file__).resolve().parents[1]


def _encode_jpeg(arr: np.ndarray, quality: int = 92) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr.astype(np.uint8), mode="RGB").save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def _make_sharp_leaf_image(size: int = 256) -> bytes:
    """Synthesizes a textured green leaf-like RGB test pattern with strong edges (high Laplacian variance)."""
    y, x = np.mgrid[0:size, 0:size]
    veins = ((np.sin(x * 0.25) > 0.6) | (np.sin(y * 0.25) > 0.6)).astype(np.float32)
    checker = (((x // 4) + (y // 4)) % 2).astype(np.float32)
    arr = np.zeros((size, size, 3), dtype=np.float32)
    arr[:, :, 0] = 35 + 25 * checker + 20 * veins
    arr[:, :, 1] = 115 + 55 * checker + 35 * veins
    arr[:, :, 2] = 30 + 20 * checker + 10 * veins
    return _encode_jpeg(np.clip(arr, 0, 255))


def _make_blurry_green_image(size: int = 256) -> bytes:
    """Flat uniform green image (Laplacian variance near 0 -> blurry/poor quality)."""
    arr = np.zeros((size, size, 3), dtype=np.uint8)
    arr[:, :, 0] = 40
    arr[:, :, 1] = 140
    arr[:, :, 2] = 40
    return _encode_jpeg(arr)


def _make_non_leaf_sharp_image(size: int = 256) -> bytes:
    """High-contrast blue/white pattern (sharp & well-exposed, zero foliage)."""
    y, x = np.mgrid[0:size, 0:size]
    checker = (((x // 8) + (y // 8)) % 2).astype(np.uint8)
    arr = np.zeros((size, size, 3), dtype=np.uint8)
    arr[:, :, 0] = 20 + 200 * checker
    arr[:, :, 1] = 40 + 180 * checker
    arr[:, :, 2] = 210
    return _encode_jpeg(arr)


def _make_dark_image(size: int = 256) -> bytes:
    arr = np.full((size, size, 3), 8, dtype=np.uint8)
    return _encode_jpeg(arr)


def _make_tiny_image(size: int = 64) -> bytes:
    return _make_sharp_leaf_image(size=size)


class _StubModelBackend(LeafModelBackend):
    def __init__(self, preds: List[Dict[str, Any]]):
        self._preds = preds

    def info(self) -> Dict[str, Any]:
        return {
            "status": "loaded",
            "name": "stub-cv-classifier",
            "version": "0.5.0-test",
            "architecture": "test-stub",
            "backend": "stub",
            "pipeline_version": "cv-pipeline-0.5.0",
            "validated_classes": [{"id": p["id"], "label": p["label"]} for p in self._preds],
        }

    def predict(self, rgb_image: Image.Image) -> List[Dict[str, Any]]:
        return self._preds


def _create_parcel(user_id: str) -> str:
    db = SessionLocal()
    try:
        p = Parcel(
            user_id=user_id,
            name="Mission 0.5 CV Parcel",
            latitude=-12.2794,
            longitude=49.2914,
            country="MDG",
            region="Diana",
        )
        db.add(p)
        db.commit()
        db.refresh(p)
        return p.id
    finally:
        db.close()


def test_sharp_leaf_without_deployed_model_returns_honest_model_unavailable(user_a):
    user_a_id, headers_a = user_a
    pid = _create_parcel(user_a_id)
    leaf_bytes = _make_sharp_leaf_image()

    resp = client.post(
        f"/parcels/{pid}/diagnose",
        files={"file": ("leaf.jpg", leaf_bytes, "image/jpeg")},
        headers=headers_a,
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "model_unavailable"
    assert data["image_confidence"] is None
    assert data["contextual_confidence"] is None
    assert data["climate_plausibility"] is None
    assert data["soil_plausibility"] is None
    assert data["top_3_image"] == []
    assert "no validated disease classification model" in data["final_diagnosis"].lower()
    assert data["image_quality"]["foliage_detected"] is True
    assert data["symptom_indicators"]["type"] == "visual_heuristic_only_not_diagnosis"
    assert data["model_info"]["status"] == "not_deployed"
    assert len(data["next_steps"]) >= 1
    assert len(data["limitations"]) >= 1


def test_poor_quality_images_rejected_honestly():
    blurry = diagnose_image_bytes(_make_blurry_green_image())
    assert blurry["status"] == "poor_quality"
    assert blurry["confidence"] is None
    assert "blurry" in blurry["warning"].lower()

    dark = diagnose_image_bytes(_make_dark_image())
    assert dark["status"] == "poor_quality"
    assert dark["confidence"] is None

    tiny = diagnose_image_bytes(_make_tiny_image())
    assert tiny["status"] == "poor_quality"
    assert "resolution too low" in tiny["warning"].lower()


def test_non_leaf_image_flagged_as_unsupported_subject():
    res = diagnose_image_bytes(_make_non_leaf_sharp_image())
    assert res["status"] == "unsupported_subject"
    assert res["confidence"] is None
    assert res["image_quality"]["foliage_detected"] is False


def test_no_image_returns_no_image_status():
    res = diagnose_image_bytes(None)
    assert res["status"] == "no_image"
    assert res["confidence"] is None
    assert res["top_3"] == []


def test_model_backend_confidence_gating():
    leaf_bytes = _make_sharp_leaf_image()

    high_backend = _StubModelBackend([
        {"id": "rice_blast", "label": "Rice blast (Magnaporthe oryzae)", "confidence": 0.84},
        {"id": "healthy_leaf", "label": "Healthy leaf", "confidence": 0.16},
    ])
    res_high = diagnose_image_bytes(leaf_bytes, backend_override=high_backend)
    assert res_high["status"] == "predicted"
    assert res_high["confidence"] == 0.84
    assert res_high["disease_id"] == "rice_blast"
    assert res_high["warning"] is None
    assert len(res_high["top_3"]) == 2

    mid_backend = _StubModelBackend([
        {"id": "potato_early_blight", "label": "Early blight", "confidence": 0.56},
        {"id": "healthy_leaf", "label": "Healthy leaf", "confidence": 0.44},
    ])
    res_mid = diagnose_image_bytes(leaf_bytes, backend_override=mid_backend)
    assert res_mid["status"] == "uncertain"
    assert "uncertain" in res_mid["label"].lower()
    assert res_mid["warning"] is not None

    low_backend = _StubModelBackend([
        {"id": "wheat_yellow_rust", "label": "Wheat yellow rust", "confidence": 0.34},
        {"id": "healthy_leaf", "label": "Healthy leaf", "confidence": 0.33},
        {"id": "rice_blast", "label": "Rice blast", "confidence": 0.33},
    ])
    res_low = diagnose_image_bytes(leaf_bytes, backend_override=low_backend)
    assert res_low["status"] == "insufficient_evidence"
    assert res_low["disease_id"] is None
    assert "below the minimum threshold" in res_low["warning"].lower()


def test_missing_onnx_artifact_reports_load_error_without_fake_fallback():
    backend = OnnxLeafModelBackend("/nonexistent/model.onnx", "/nonexistent/manifest.json")
    assert backend.is_ready is False
    info = backend.info()
    assert info["status"] == "load_error"
    res = diagnose_image_bytes(_make_sharp_leaf_image(), backend_override=backend)
    assert res["status"] == "model_unavailable"
    assert res["confidence"] is None


def test_diagnose_endpoint_does_not_return_fake_fallback_on_internal_error(monkeypatch, user_a):
    user_a_id, headers_a = user_a
    pid = _create_parcel(user_a_id)

    def boom(_bytes):
        raise RuntimeError("Simulated inference crash")

    monkeypatch.setattr("app.leaf_diagnosis.diagnose_image_bytes", boom)
    resp = client.post(
        f"/parcels/{pid}/diagnose",
        files={"file": ("leaf.jpg", _make_sharp_leaf_image(), "image/jpeg")},
        headers=headers_a,
    )
    assert resp.status_code == 500
    assert "internal error" in resp.json()["detail"].lower()


def test_diagnose_endpoint_enforces_auth_ownership_and_format_validation(user_a, user_b):
    user_a_id, headers_a = user_a
    _, headers_b = user_b
    pid = _create_parcel(user_a_id)

    assert client.post(f"/parcels/{pid}/diagnose").status_code == 401
    assert client.post(f"/parcels/{pid}/diagnose", headers=headers_b).status_code == 403

    bad_resp = client.post(
        f"/parcels/{pid}/diagnose",
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
        headers=headers_a,
    )
    assert bad_resp.status_code in (400, 415)


def test_frontend_modal_has_no_false_dinov2_or_confirmed_diagnosis_claims():
    src = (ROOT / "frontend" / "src" / "components" / "LeafDiagnoseModal.jsx").read_text(encoding="utf-8")
    assert "DINOv2" not in src
    assert "Confirmed Final Diagnosis" not in src
    assert "Frozen DINOv2" not in src
