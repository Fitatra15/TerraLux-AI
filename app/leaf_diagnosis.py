"""
TerraLux AI — Leaf Computer Vision Pipeline (Mission 0.5)

Honest architecture:
1. Real image preprocessing & quality screening (Pillow + NumPy):
   - Format/decode verification and RGB normalization
   - Resolution check
   - Discrete Laplacian variance sharpness/blur scoring
   - Luminance exposure check (under/over-exposure)
   - Excess Green (ExG) and HSV-based foliage coverage & color-tissue heuristics
     (explicitly tagged as visual heuristics, NOT a disease diagnosis)
2. Pluggable ML inference backend (`OnnxLeafModelBackend`):
   - Loads a real trained ONNX model + JSON metadata manifest when configured via
     `LEAF_MODEL_PATH` and `LEAF_MODEL_MANIFEST_PATH` (requires `onnxruntime`).
   - Computes real softmax probabilities and Top-3 classes with explicit confidence gating:
       * >= LEAF_MODEL_CONFIRMED_CONFIDENCE (default 0.70) -> status="predicted"
       * >= LEAF_MODEL_MIN_CONFIDENCE (default 0.45)       -> status="uncertain"
       * <  LEAF_MODEL_MIN_CONFIDENCE                      -> status="insufficient_evidence"
3. Zero simulated predictions:
   - If no validated model artifact is deployed, returns status="model_unavailable",
     confidence=None, top_3=[], and clear next steps. Never fabricates a diagnosis.
"""
from __future__ import annotations

import io
import json
import logging
import os
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageOps

from app.config import settings

logger = logging.getLogger("terralux.leaf_diagnosis")

PIPELINE_VERSION = "cv-pipeline-0.5.0"

# Catalog of target disease classes (reference metadata only; NOT active predictions
# unless listed in a deployed model's validated manifest JSON).
DISEASE_CLASSES: List[Dict[str, str]] = [
    {
        "id": "potato_late_blight",
        "label": "Late blight (Phytophthora infestans)",
        "plant_family": "Solanaceae",
        "description": "Dark brown to water-soaked leaf lesions, sometimes with white sporulation underneath.",
    },
    {
        "id": "potato_early_blight",
        "label": "Early blight (Alternaria solani)",
        "plant_family": "Solanaceae",
        "description": "Circular necrotic spots with concentric ring patterns.",
    },
    {
        "id": "rice_blast",
        "label": "Rice blast (Magnaporthe oryzae)",
        "plant_family": "Poaceae",
        "description": "Diamond-shaped foliar lesions with grayish centers and brown borders.",
    },
    {
        "id": "cassava_mosaic",
        "label": "Cassava mosaic disease (CMD)",
        "plant_family": "Euphorbiaceae",
        "description": "Yellow-green mosaic discoloration, curling, and distortion of leaf blades.",
    },
    {
        "id": "wheat_yellow_rust",
        "label": "Wheat yellow rust (Puccinia striiformis)",
        "plant_family": "Poaceae",
        "description": "Yellow-orange pustules aligned in stripes along leaf veins.",
    },
    {
        "id": "healthy_leaf",
        "label": "Healthy leaf (no visible symptom)",
        "plant_family": "Multiple",
        "description": "Vigorous green leaf tissue with no apparent lesion.",
    },
]


def _rgb_to_hsv_np(rgb: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Converts normalized float RGB array [0, 1] (H, W, 3) to HSV (H in [0, 360), S, V in [0, 1])."""
    r = rgb[:, :, 0]
    g = rgb[:, :, 1]
    b = rgb[:, :, 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin

    h = np.zeros_like(cmax)
    nonzero = delta > 1e-6

    r_mask = nonzero & (cmax == r)
    g_mask = nonzero & (cmax == g)
    b_mask = nonzero & (cmax == b)

    h[r_mask] = (60.0 * ((g[r_mask] - b[r_mask]) / delta[r_mask]) + 360.0) % 360.0
    h[g_mask] = 60.0 * ((b[g_mask] - r[g_mask]) / delta[g_mask]) + 120.0
    h[b_mask] = 60.0 * ((r[b_mask] - g[b_mask]) / delta[b_mask]) + 240.0

    s = np.where(cmax > 1e-6, delta / np.maximum(cmax, 1e-6), 0.0)
    v = cmax
    return h, s, v


def _laplacian_variance(gray: np.ndarray) -> float:
    """Computes discrete 3x3 Laplacian variance as a sharpness/focus metric."""
    if gray.shape[0] < 3 or gray.shape[1] < 3:
        return 0.0
    center = gray[1:-1, 1:-1]
    lap = (
        gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
        - 4.0 * center
    )
    return float(np.var(lap))


def analyze_image_quality(image: Image.Image) -> Dict[str, Any]:
    """
    Runs real Pillow + NumPy image preprocessing and quality screening:
    - Resolution & aspect ratio
    - Sharpness / blur (Laplacian variance)
    - Brightness & exposure clipping
    - Foliage/vegetation pixel ratios & color-tissue heuristics (NOT disease labels)
    """
    orig_width, orig_height = image.size
    rgb_img = ImageOps.exif_transpose(image).convert("RGB")
    format_name = image.format or "UNKNOWN"

    # Resize copy for consistent, fast analysis across arbitrary camera resolutions
    analysis_img = rgb_img.copy()
    analysis_img.thumbnail((512, 512), Image.Resampling.BILINEAR)
    arr = np.asarray(analysis_img, dtype=np.float32) / 255.0

    # Grayscale luminance (ITU-R BT.601)
    gray_255 = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]) * 255.0
    blur_score = _laplacian_variance(gray_255)
    mean_brightness = float(np.mean(gray_255))
    dark_ratio = float(np.mean(gray_255 < 25.0))
    bright_ratio = float(np.mean(gray_255 > 240.0))

    # Color indices for botanical foliage & tissue-stress heuristics
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    exg = 2.0 * g - r - b  # Excess Green index
    h, s, v = _rgb_to_hsv_np(arr)

    green_mask = ((h >= 65.0) & (h <= 165.0) & (s >= 0.18) & (v >= 0.12)) | (exg > 0.10)
    yellow_mask = (h >= 36.0) & (h < 65.0) & (s >= 0.22) & (v >= 0.20)
    brown_mask = (h >= 10.0) & (h < 36.0) & (s >= 0.25) & (v >= 0.10) & (v <= 0.68)

    vegetation_ratio = float(np.mean(green_mask))
    chlorosis_ratio = float(np.mean(yellow_mask))
    necrosis_ratio = float(np.mean(brown_mask))
    foliage_total_ratio = float(np.mean(green_mask | yellow_mask | brown_mask))

    # Normalize tissue breakdown within detected plant-hue pixels
    if foliage_total_ratio > 0.01:
        healthy_green_pct = round((vegetation_ratio / foliage_total_ratio) * 100.0, 1)
        chlorosis_pct = round((chlorosis_ratio / foliage_total_ratio) * 100.0, 1)
        necrosis_pct = round((necrosis_ratio / foliage_total_ratio) * 100.0, 1)
    else:
        healthy_green_pct = 0.0
        chlorosis_pct = 0.0
        necrosis_pct = 0.0

    quality_issues: List[str] = []
    min_dim = min(orig_width, orig_height)
    if min_dim < settings.LEAF_MIN_DIMENSION_PX:
        quality_issues.append(
            f"Resolution too low ({orig_width}x{orig_height} px; minimum {settings.LEAF_MIN_DIMENSION_PX} px on shortest side)."
        )
    if blur_score < settings.LEAF_MIN_BLUR_SCORE:
        quality_issues.append(
            f"Image appears blurry (sharpness score {blur_score:.1f} < threshold {settings.LEAF_MIN_BLUR_SCORE:.1f})."
        )
    if mean_brightness < 35.0 or dark_ratio > 0.65:
        quality_issues.append("Image is severely underexposed (too dark).")
    elif mean_brightness > 235.0 or bright_ratio > 0.65:
        quality_issues.append("Image is severely overexposed (washed out).")

    foliage_detected = (vegetation_ratio >= 0.08) or (foliage_total_ratio >= 0.18)

    return {
        "image_quality": {
            "width": int(orig_width),
            "height": int(orig_height),
            "format": format_name,
            "sharpness_laplacian_var": round(blur_score, 2),
            "mean_brightness": round(mean_brightness, 1),
            "dark_pixel_ratio": round(dark_ratio, 3),
            "bright_pixel_ratio": round(bright_ratio, 3),
            "vegetation_ratio": round(vegetation_ratio, 3),
            "foliage_total_ratio": round(foliage_total_ratio, 3),
            "foliage_detected": bool(foliage_detected),
            "issues": quality_issues,
        },
        "symptom_indicators": {
            "type": "visual_heuristic_only_not_diagnosis",
            "healthy_green_pct": healthy_green_pct,
            "yellow_chlorosis_pct": chlorosis_pct,
            "brown_necrosis_pct": necrosis_pct,
            "note": (
                "Pixel color ratios measure green, yellow, and brown hues within candidate foliage only. "
                "They cannot identify specific pathogens or nutrient deficiencies."
            ),
        },
        "rgb_image": rgb_img,
    }


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits)
    exp = np.exp(shifted)
    return exp / np.sum(exp)


class LeafModelBackend(ABC):
    """Abstract interface for a genuine trained leaf-disease classifier."""

    @abstractmethod
    def info(self) -> Dict[str, Any]:
        """Returns model traceability metadata."""

    @abstractmethod
    def predict(self, rgb_image: Image.Image) -> List[Dict[str, Any]]:
        """Returns ranked predictions: [{'id': str, 'label': str, 'confidence': float}, ...]."""


class OnnxLeafModelBackend(LeafModelBackend):
    """
    Real ONNX Runtime inference backend.
    Loads only when both a valid ONNX model file and JSON manifest exist and
    `onnxruntime` is installed. Never falls back to fabricated scores.
    """

    def __init__(self, model_path: str, manifest_path: str):
        self.model_path = model_path
        self.manifest_path = manifest_path
        self._session = None
        self._input_name: Optional[str] = None
        self._manifest: Dict[str, Any] = {}
        self._load_error: Optional[str] = None
        self._load()

    def _load(self) -> None:
        if not os.path.isfile(self.model_path):
            self._load_error = f"Model file not found: {os.path.basename(self.model_path)}"
            return
        if not os.path.isfile(self.manifest_path):
            self._load_error = f"Model manifest not found: {os.path.basename(self.manifest_path)}"
            return
        try:
            with open(self.manifest_path, "r", encoding="utf-8") as f:
                manifest = json.load(f)
            classes = manifest.get("classes")
            if not isinstance(classes, list) or len(classes) < 2:
                self._load_error = "Model manifest must define at least 2 validated classes."
                return
            import onnxruntime as ort  # Optional lightweight dependency

            self._session = ort.InferenceSession(self.model_path, providers=["CPUExecutionProvider"])
            self._input_name = self._session.get_inputs()[0].name
            self._manifest = manifest
        except ImportError:
            self._load_error = "onnxruntime is not installed in this environment."
        except Exception as exc:
            logger.error("Failed to load ONNX leaf model: %s", exc)
            self._load_error = f"Model load error: {exc}"

    @property
    def is_ready(self) -> bool:
        return self._session is not None and self._input_name is not None

    def info(self) -> Dict[str, Any]:
        if not self.is_ready:
            return {
                "status": "load_error",
                "name": None,
                "version": None,
                "architecture": None,
                "backend": "onnxruntime",
                "pipeline_version": PIPELINE_VERSION,
                "validated_classes": [],
                "error": self._load_error,
            }
        return {
            "status": "loaded",
            "name": self._manifest.get("model_name", "unnamed-onnx-model"),
            "version": self._manifest.get("model_version", "unknown"),
            "architecture": self._manifest.get("architecture", "onnx"),
            "backend": "onnxruntime",
            "pipeline_version": PIPELINE_VERSION,
            "dataset_provenance": self._manifest.get("dataset_provenance"),
            "license": self._manifest.get("license"),
            "eval_metrics": self._manifest.get("eval_metrics"),
            "validated_classes": self._manifest.get("classes", []),
        }

    def predict(self, rgb_image: Image.Image) -> List[Dict[str, Any]]:
        if not self.is_ready:
            raise RuntimeError(self._load_error or "ONNX model backend is not ready.")

        input_size = self._manifest.get("input_size", [224, 224])
        h, w = int(input_size[0]), int(input_size[1])
        resized = rgb_image.resize((w, h), Image.Resampling.BILINEAR)
        arr = np.asarray(resized, dtype=np.float32) / 255.0

        norm = self._manifest.get("normalization", {})
        mean = np.array(norm.get("mean", [0.485, 0.456, 0.406]), dtype=np.float32)
        std = np.array(norm.get("std", [0.229, 0.224, 0.225]), dtype=np.float32)
        arr = (arr - mean) / std

        layout = self._manifest.get("input_layout", "NCHW").upper()
        tensor = np.transpose(arr, (2, 0, 1))[None, ...] if layout == "NCHW" else arr[None, ...]

        outputs = self._session.run(None, {self._input_name: tensor.astype(np.float32)})
        raw_scores = np.squeeze(np.asarray(outputs[0], dtype=np.float32))
        if raw_scores.ndim != 1:
            raise ValueError(f"Unexpected model output shape: {raw_scores.shape}")

        # Apply softmax if outputs are logits (not already normalized probabilities)
        if np.any(raw_scores < 0.0) or not np.isclose(np.sum(raw_scores), 1.0, atol=1e-2):
            probs = _softmax(raw_scores)
        else:
            probs = raw_scores / np.sum(raw_scores)

        classes = self._manifest["classes"]
        if len(probs) != len(classes):
            raise ValueError(f"Model output size ({len(probs)}) does not match manifest classes ({len(classes)}).")

        ranked_idx = np.argsort(probs)[::-1]
        predictions = []
        for idx in ranked_idx:
            cls_entry = classes[int(idx)]
            if isinstance(cls_entry, dict):
                cls_id = str(cls_entry.get("id", f"class_{idx}"))
                cls_label = str(cls_entry.get("label", cls_id))
            else:
                cls_id = str(cls_entry)
                cls_label = str(cls_entry)
            predictions.append({
                "id": cls_id,
                "label": cls_label,
                "confidence": round(float(probs[int(idx)]), 4),
            })
        return predictions


_CACHED_BACKEND: Optional[LeafModelBackend] = None
_CACHED_PATHS: Tuple[Optional[str], Optional[str]] = (None, None)


def get_model_backend() -> Optional[LeafModelBackend]:
    """Returns a configured real model backend, or None when no model artifact is configured."""
    global _CACHED_BACKEND, _CACHED_PATHS
    model_path = settings.LEAF_MODEL_PATH
    manifest_path = settings.LEAF_MODEL_MANIFEST_PATH
    if not model_path or not manifest_path:
        return None
    if _CACHED_PATHS == (model_path, manifest_path) and _CACHED_BACKEND is not None:
        return _CACHED_BACKEND
    backend = OnnxLeafModelBackend(model_path, manifest_path)
    _CACHED_BACKEND = backend
    _CACHED_PATHS = (model_path, manifest_path)
    return backend


def get_model_status() -> Dict[str, Any]:
    """Returns honest model deployment metadata without claiming an unintegrated architecture."""
    backend = get_model_backend()
    if backend is None:
        return {
            "status": "not_deployed",
            "name": None,
            "version": None,
            "architecture": None,
            "backend": "none",
            "pipeline_version": PIPELINE_VERSION,
            "validated_classes": [],
            "note": (
                "No validated plant-disease classification model is currently deployed. "
                "Real image quality screening and foliage heuristics are active; "
                "configure LEAF_MODEL_PATH and LEAF_MODEL_MANIFEST_PATH to enable ONNX inference."
            ),
        }
    return backend.info()


def diagnose_image_bytes(
    image_bytes: Optional[bytes] = None,
    backend_override: Optional[LeafModelBackend] = None,
) -> Dict[str, Any]:
    """
    Runs the honest Mission 0.5 leaf diagnosis pipeline:
    1. Rejects missing image bytes (status='no_image').
    2. Decodes & runs real quality/sharpness/exposure/foliage screening.
    3. Rejects poor-quality images (status='poor_quality').
    4. Rejects non-leaf/low-foliage subjects (status='unsupported_subject').
    5. Runs real ONNX model inference ONLY if a validated backend is loaded.
    6. Never fabricates diagnoses or confidence scores.
    """
    model_info = backend_override.info() if backend_override is not None else get_model_status()

    if not image_bytes:
        return {
            "status": "no_image",
            "disease_id": None,
            "label": "No leaf image provided",
            "confidence": None,
            "top_3": [],
            "warning": "Upload a clear, well-lit leaf photograph to run image quality screening and disease analysis.",
            "model_info": model_info,
            "image_quality": None,
            "symptom_indicators": None,
            "limitations": [
                "No photograph was submitted; visual analysis cannot be performed.",
                "Automated disease classification requires both a valid leaf photo and a deployed trained model.",
            ],
            "next_steps": [
                "Take a sharp, daylight photo of a single leaf filling most of the frame.",
                "Upload the JPEG, PNG, or WEBP photo through the leaf diagnosis dialog.",
            ],
        }

    try:
        img = Image.open(io.BytesIO(image_bytes))
        img.load()
        qa = analyze_image_quality(img)
    except Exception as exc:
        logger.warning("Failed to decode image for leaf diagnosis: %s", exc)
        return {
            "status": "poor_quality",
            "disease_id": None,
            "label": "Invalid or unreadable image",
            "confidence": None,
            "top_3": [],
            "warning": "The uploaded file could not be decoded as a valid image.",
            "model_info": model_info,
            "image_quality": None,
            "symptom_indicators": None,
            "limitations": ["Image decoding failed before quality screening or inference."],
            "next_steps": ["Upload a valid JPEG, PNG, or WEBP photograph."],
        }

    image_quality = qa["image_quality"]
    symptom_indicators = qa["symptom_indicators"]
    rgb_image = qa["rgb_image"]

    # Step 1: Reject blurry, tiny, or severely under/overexposed images
    if image_quality["issues"]:
        return {
            "status": "poor_quality",
            "disease_id": None,
            "label": "Image quality too low for reliable analysis",
            "confidence": None,
            "top_3": [],
            "warning": " ".join(image_quality["issues"]),
            "model_info": model_info,
            "image_quality": image_quality,
            "symptom_indicators": symptom_indicators,
            "limitations": [
                "Poor focus, extreme lighting, or low resolution prevents reliable leaf inspection.",
            ],
            "next_steps": [
                "Retake the photo in indirect natural daylight.",
                "Hold the camera steady 15–30 cm from the leaf and ensure sharp focus.",
            ],
        }

    # Step 2: Reject non-foliage / unsupported subjects
    if not image_quality["foliage_detected"]:
        return {
            "status": "unsupported_subject",
            "disease_id": None,
            "label": "No plant foliage detected in image",
            "confidence": None,
            "top_3": [],
            "warning": (
                f"Only {image_quality['foliage_total_ratio'] * 100:.1f}% of pixels matched candidate foliage hues. "
                "The subject does not appear to be a close-up leaf photo."
            ),
            "model_info": model_info,
            "image_quality": image_quality,
            "symptom_indicators": symptom_indicators,
            "limitations": [
                "Foliage screening uses color indices (Excess Green / HSV) and may miss severely necrotic leaves.",
            ],
            "next_steps": [
                "Frame a single plant leaf closely against a simple background.",
                "Avoid screenshots, soil-only photos, or distant field landscapes in the leaf diagnosis tool.",
            ],
        }

    # Step 3: Run genuine ML inference only if a validated model backend is loaded
    backend = backend_override if backend_override is not None else get_model_backend()
    if backend is None or model_info.get("status") != "loaded":
        return {
            "status": "model_unavailable",
            "disease_id": None,
            "label": "Inconclusive — no validated disease classification model deployed",
            "confidence": None,
            "top_3": [],
            "warning": (
                "Image quality and foliage checks passed, but no trained plant-disease vision model is "
                "currently deployed on this server. TerraLux AI will not invent a disease diagnosis."
            ),
            "model_info": model_info,
            "image_quality": image_quality,
            "symptom_indicators": symptom_indicators,
            "limitations": [
                "Automated pathogen classification is disabled until a validated model artifact is deployed.",
                "Color-tissue ratios (green/yellow/brown %) are visual heuristics only, not a medical/phytosanitary diagnosis.",
                "See docs/MISSION_05_CV_PIPELINE.md for dataset, validation, and ONNX deployment requirements.",
            ],
            "next_steps": [
                "Save this photo in the parcel gallery for field tracking.",
                "Check the parcel's rule-based weather disease watch for environmental risk factors.",
                "Consult an ASTA (Luxembourg) or DRAE (Madagascar) technician for field confirmation.",
            ],
        }

    # Real inference path
    predictions = backend.predict(rgb_image)
    if not predictions:
        return {
            "status": "insufficient_evidence",
            "disease_id": None,
            "label": "Inconclusive — model returned no predictions",
            "confidence": None,
            "top_3": [],
            "warning": "The vision model returned an empty prediction list.",
            "model_info": model_info,
            "image_quality": image_quality,
            "symptom_indicators": symptom_indicators,
            "limitations": ["Empty inference output."],
            "next_steps": ["Consult an agronomic advisor and verify model deployment logs."],
        }

    top = predictions[0]
    top_conf = float(top["confidence"])
    top_3 = [{"label": p["label"], "confidence": p["confidence"]} for p in predictions[:3]]

    if top_conf >= settings.LEAF_MODEL_CONFIRMED_CONFIDENCE:
        status = "predicted"
        warning = None
        label = top["label"]
        disease_id = top["id"]
        next_steps = [
            "Confirm symptoms visually across multiple leaves in the same plot.",
            "Consult an ASTA (Luxembourg) or DRAE (Madagascar) advisor before any treatment.",
        ]
    elif top_conf >= settings.LEAF_MODEL_MIN_CONFIDENCE:
        status = "uncertain"
        warning = (
            f"Moderate/low model confidence ({top_conf * 100:.0f}%). "
            "Treat this result as a preliminary hypothesis only, not a confirmed diagnosis."
        )
        label = f"Uncertain: {top['label']}"
        disease_id = top["id"]
        next_steps = [
            "Upload an additional close-up photo showing both leaf surfaces in natural light.",
            "Seek confirmation from an agronomic technician before acting.",
        ]
    else:
        status = "insufficient_evidence"
        warning = (
            f"Model confidence ({top_conf * 100:.0f}%) is below the minimum threshold "
            f"({settings.LEAF_MODEL_MIN_CONFIDENCE * 100:.0f}%). Refusing to assert a diagnosis."
        )
        label = "Inconclusive — insufficient visual evidence"
        disease_id = None
        next_steps = [
            "Verify that the plant species is covered by the model's validated classes.",
            "Consult an ASTA (Luxembourg) or DRAE (Madagascar) technician with the photo.",
        ]

    return {
        "status": status,
        "disease_id": disease_id,
        "label": label,
        "confidence": round(top_conf, 4),
        "top_3": top_3,
        "warning": warning,
        "model_info": model_info,
        "image_quality": image_quality,
        "symptom_indicators": symptom_indicators,
        "limitations": [
            "Predictions apply strictly to the model's validated class list; unsupported species may yield low confidence or errors.",
            "This tool supports field scouting only and is not a certified phytosanitary diagnosis.",
        ],
        "next_steps": next_steps,
    }
