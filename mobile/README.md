# Mobile Edge CV — Planning Note (not implemented)

> **Status: planning only.** No TFLite artifact, no React Native project, and no edge inference code exists in this repository. The numbers previously listed here (file size, latency, class count) were unverified goals and have been removed. On-device work can only begin after a trained and evaluated ONNX/TFLite model exists (Mission 0.5).

## Goal

Run a leaf-diagnosis model offline on a phone, with optional later synchronization to the backend when connectivity returns.

## Prerequisites (all currently open)

1. Curated and license-audited plant-disease dataset (see `scripts/audit_leaf_dataset.py`).
2. Trailed model with held-out macro-F1 and confusion matrix (`scripts/train_leaf_model.py`).
3. Validated ONNX artifact ≤25 Mo served by the backend `OnnxLeafModelBackend`.
4. Only after step 3: convert to int8 TFLite and benchmark on real devices (latency and size must be measured, not assumed).

## Candidate integration (future, not started)

React Native options to evaluate when the model exists: `react-native-fast-tflite` or `@tensorflow/tfjs-react-native`.

## Synchronization contract

- Mobile inference must carry the same honesty states as the backend: `no_image`, `poor_quality`, `model_unavailable`, `uncertain`, `insufficient_evidence`.
- A low-confidence mobile result must never be promoted to a diagnosis offline; the server endpoint `POST /parcels/{id}/diagnose` remains authoritative when reachable.
- No synthetic class list or accuracy number may be published before the field dataset is trained on.
