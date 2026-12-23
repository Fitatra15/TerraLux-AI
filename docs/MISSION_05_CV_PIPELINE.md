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

Recommended public datasets evaluated (verified against primary repositories, December 2026):

| Dataset | Verified License | Commercial Use | Image Domain & Actual Verified Coverage |
|---|---|---|---|
| **PlantDoc** (`pratikkayal/PlantDoc-Dataset`) | **CC BY 4.0** *(confirmed via GitHub API & `LICENSE.txt`)* | Allowed with attribution | Real-world field images (~955 MB repo). **Actual GitHub folder audit: 28 `train/` classes, 27 `test/` classes** incl. **Potato Early/Late Blight, Corn Gray Leaf Spot/Blight/Rust, Tomato Early/Late Blight/Septoria/Mosaic/Yellow Virus**. **Does NOT contain rice, cassava, or wheat.** |
| **Rice Leaf Disease — Multi-Class (Mendeley Data)** (`10.17632/n8jpkpfz5p.1`) | **CC BY 4.0** *(verify dataset card before download)* | Allowed with attribution | Listed as 6,758 images across 9 diseases (incl. Leaf Blast, Neck Blast, Brown Spot, Bacterial Leaf Blight) + Healthy |
| **Rice Leaf Disease — Field Mobile (Mendeley Data)** (`10.17632/z4hx2v3ywc.2`) | **CC BY 4.0** *(verify dataset card before download)* | Allowed with attribution | Field-captured mobile camera photos (Rice Blast, Brown Spot) |
| **PlantVillage** (official release) | **CC BY-NC-SA 4.0** | **Non-commercial only** *(beware mislabeled Kaggle mirrors)* | Controlled laboratory images; baseline benchmarking only, strong domain gap vs. real field photos |
| **Cassava Leaf Disease (Kaggle / Makerere AI Lab & NaCRRI)** | **Kaggle Competition Rules** | **Non-commercial / research only** *(verify host permission)* | Real-world field images for CMD / cassava diseases |

**Recommended Mission 0.5 training choice**: Combine **PlantDoc (CC BY 4.0)** for potato/tomato/corn field classes with a verified **CC BY 4.0** Mendeley rice dataset (e.g., `10.17632/n8jpkpfz5p.1` or `10.17632/z4hx2v3ywc.2`) for Madagascar rice blast. Reserve PlantVillage (**CC BY-NC-SA 4.0**) and Kaggle Cassava (**competition rules**) strictly for non-commercial benchmarking unless written commercial permission is granted. Add agronomist-verified Luxembourg/Madagascar photos (ASTA / DRAE) for wheat/cassava production claims.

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
