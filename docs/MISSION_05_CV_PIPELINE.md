# TerraLux AI — Mission 0.5: Computer Vision Leaf Diagnosis Pipeline

Status: **Honest CV preprocessing & pluggable ONNX inference architecture implemented; trained model artifact pending dataset verification.**

## 1. Audit Summary (Before Mission 0.5)

| Component | Prior State | Reality |
|---|---|---|
| `app/leaf_diagnosis.py` | Claimed "DINOv2 / MobileNetV3 / TFLite" | **Simulated**: returned hardcoded `potato_late_blight` with `0.87`/`0.88` regardless of image pixels |
| `app/main.py` (`POST /parcels/{id}/diagnose`) | Had `except Exception` fallback | **Simulated**: returned fake `Mildiou 0.87` + fake NASA POWER/SoilGrids explanation |
| `app/context_fusion.py` | Blended fake image confidence with hardcoded weather/soil defaults (`88.5%`, `26.5 °C`, `pH 5.8`) | **Mixed**: fabricated missing observations and French text |
| `frontend/src/components/LeafDiagnoseModal.jsx` | Displayed `"Frozen DINOv2"` and `"Confirmed Final Diagnosis"` | **Misleading UI labels** |
| `data/` | Contains `knowledge_base.json`, `plants_ecocrop.csv`, NASA POWER JSON, SoilGrids JSON | **No labeled leaf-disease image dataset and no trained model weights** |

## 2. Implemented Pipeline (Genuine & Zero-Fabrication)

Implemented in `app/leaf_diagnosis.py`, `app/context_fusion.py`, `app/main.py`, `app/schemas.py`, and `frontend/src/components/LeafDiagnoseModal.jsx`:

1. **Secure Upload & Sanitization** (Mission 0.3 preserved): 10 MB cap, Pillow decode verification, EXIF stripping, pixel-bomb limit.
2. **Real Image Preprocessing & Quality Screening** (`Pillow` + `NumPy`, lightweight for 512 MB RAM environments):
   - EXIF-transposed RGB normalization & thumbnail scaling (max 512 px).
   - Resolution check (`LEAF_MIN_DIMENSION_PX = 128`).
   - Focus/blur metric: discrete 3×3 Laplacian variance (`LEAF_MIN_BLUR_SCORE = 40.0`).
   - Exposure check: mean ITU-R BT.601 luminance & dark/bright clipping ratios.
   - Foliage screening: Excess Green (`ExG = 2G - R - B`) + HSV green/yellow/brown pixel masks.
   - Color-tissue ratios (`healthy_green_pct`, `yellow_chlorosis_pct`, `brown_necrosis_pct`) explicitly labeled `visual_heuristic_only_not_diagnosis`.
3. **Pluggable Real Model Backend** (`OnnxLeafModelBackend`):
   - Activated strictly when `LEAF_MODEL_PATH`, `LEAF_MODEL_MANIFEST_PATH`, and `onnxruntime` are present.
   - Applies real resize, normalization, ONNX Runtime CPU inference, softmax calibration, and confidence gating:
     - `>= 0.70` (`LEAF_MODEL_CONFIRMED_CONFIDENCE`): `status = "predicted"` (field verification still advised)
     - `0.45 .. 0.69`: `status = "uncertain"`
     - `< 0.45` (`LEAF_MODEL_MIN_CONFIDENCE`): `status = "insufficient_evidence"`
4. **Honest Non-Prediction States**:
   - `no_image`, `poor_quality`, `unsupported_subject`, `model_unavailable`, `insufficient_evidence`.
   - `image_confidence`, `contextual_confidence`, `climate_plausibility`, and `soil_plausibility` are `None` (never fabricated).
   - Simulated `except` fallback in `POST /parcels/{id}/diagnose` removed (returns HTTP 500 on unexpected error).

## 3. Dataset & Training Requirements (Next Concrete Step)

No unverified labels or synthetic images may be used to train or claim a validated model.

Recommended public datasets to evaluate (verify licenses before commercial use):
- **PlantVillage** (CC0 / public domain variants) — laboratory images, strong baseline but **domain gap vs. real field photos**.
- **PlantDoc** (CC BY 4.0) — real-world field images covering blight, rust, mosaic, and healthy leaves.
- **Crop-specific field datasets** for Madagascar/Luxembourg priority crops (rice blast, cassava mosaic CMD, potato late/early blight, wheat Septoria/yellow rust) collected with agronomist verification (ASTA / DRAE).

Required training & evaluation protocol before setting `LEAF_MODEL_PATH`:
1. Deduplicate near-identical images to prevent train/validation/test leakage.
2. Stratified split by **field/source plot** (not random leaf patches): 70% train / 15% val / 15% test.
3. Fine-tune a compact vision backbone suitable for CPU ONNX deployment (e.g., **MobileNetV3-Small** or **EfficientNet-Lite0**, INT8/FP32 `< 25 MB` for Render 512 MB RAM).
4. Evaluate per-class **precision, recall, macro F1-score, and confusion matrix** on held-out **field** test images (not just lab images).
5. Export to ONNX + write manifest JSON:

```json
{
  "model_name": "terralux-leaf-mobilenetv3",
  "model_version": "1.0.0",
  "architecture": "MobileNetV3-Small",
  "input_size": [224, 224],
  "input_layout": "NCHW",
  "normalization": { "mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225] },
  "dataset_provenance": "Document exact sources and split dates",
  "license": "Document dataset and weights license",
  "eval_metrics": { "macro_f1": 0.0, "test_samples": 0, "notes": "Populate after held-out evaluation" },
  "classes": [
    { "id": "potato_late_blight", "label": "Late blight (Phytophthora infestans)" },
    { "id": "healthy_leaf", "label": "Healthy leaf" }
  ]
}
```

6. Install `onnxruntime` (CPU, ~15 MB wheel) and set `LEAF_MODEL_PATH` + `LEAF_MODEL_MANIFEST_PATH` in deployment secrets/env.
