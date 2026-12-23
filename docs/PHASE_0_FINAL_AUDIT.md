# TerraLux AI — Phase 0 Final Consolidation Audit

> **Audit date:** 2026-12-23
> **Verified baseline:** `54912b2` (branch `mission-0.5/real-cv-diagnosis` / `origin/main`) + Phase 0 consolidation increment
> **Protected original repo:** `d:\Terralux-IA` (`main` `9f69b0c`), `terralux.db` SHA-256 `66C151CBF2390DE5206F01E5370529750E3FFF02CE55333EF7A2F917D5EC18D8` (untouched)

## 1. Executive Summary

Phase 0 transformed TerraLux-AI from an unprotected hackathon prototype with simulated diagnostics and multilingual remnants into an **authenticated, multi-tenant isolated, English-only, upload-hardened, and provenance-aware platform** deployed on Render. However, **three external/data blockers remain**:
1. **Production database & durable storage (Mission 0.4):** Render free tier runs ephemeral SQLite and local disk; live PostgreSQL and S3/MinIO have not yet been provisioned or tested end-to-end.
2. **Trained computer-vision model (Mission 0.5):** Real image QA and pluggable ONNX inference exist, but no licensed field dataset has been audited locally and no trained model artifact is deployed (`status: "model_unavailable"`).
3. **Legacy data governance (Mission 0.4):** 275 ownerless historical parcels and 7 broken FK orphans remain preserved in `d:\Terralux-IA\terralux.db`; migration `0003_parcel_user_id_not_null.py` is intentionally held in `migrations/pending/`.

## 2. Infrastructure & Persistence Audit (Mission 0.4)

| Area | Current State | Evidence / Finding |
|---|---|---|
| Database backend | SQLite on local & Render free tier | PostgreSQL DDL offline generation passes; **live PostgreSQL server connection NOT validated** (local PG services require unprovided password; Docker stopped). |
| Alembic migrations | `0001_initial_baseline` → `0002_parcel_photo_metadata` | Verified on isolated temp copy of `terralux.db` (27 → 28 tables, 4 `parcel_photos` columns added, `integrity_check = ok`, 275 parcels intact). |
| Pending NOT NULL migration | `migrations/pending/0003_parcel_user_id_not_null.py` | Correctly excluded from `migrations/versions/`; contains `user_id IS NULL` safety guard. |
| FK anomalies | 7 broken FK rows preserved | `1` `crop_history`, `6` `recommendations` detected by `scripts/migrate_sqlite_to_postgres.py --dry-run`. |
| Object storage | `LocalStorageBackend` active; S3 interface ready | Render free plan uses `STORAGE_BACKEND=local` (ephemeral disk). No S3/MinIO bucket provisioned yet. |
| Backups & recovery | Verified manual snapshots for Mission 0.4 | SHA-256 verified backups in scratch storage; **automated production backups/restore drills NOT configured**. |
| `render.yaml` | `plan: free`, `region: frankfurt`, `JWT_SECRET: generateValue: true` | Explicitly documents ephemeral SQLite/disk limitations; production requires managed PostgreSQL + S3. |

### Infrastructure Transition Plan (External Provisioning Required)
1. Provision managed PostgreSQL (EU region) and S3-compatible bucket (MinIO / R2 / AWS S3 EU).
2. Run `scripts/migrate_sqlite_to_postgres.py` (baseline + quarantine report) against staging PostgreSQL first.
3. Verify Alembic `upgrade head` (`0002_parcel_photo_metadata`) on PostgreSQL and run full API smoke tests.
4. Switch Render `DATABASE_URL` and `STORAGE_BACKEND=s3` env vars and configure automated daily DB backups + restore test.
5. Decide ownership/archival policy for the 275 historical parcels before activating `0003_parcel_user_id_not_null.py`.

## 3. Computer Vision Audit (Mission 0.5)

- **Upload & sanitization:** Mission 0.3 protections active (10 MB chunked limit, Pillow verification, 25 MP pixel-bomb cap, EXIF stripping, server-generated filenames).
- **Real preprocessing & QA:** Pillow + NumPy (`analyze_image_quality`): EXIF-transposed RGB normalization, resolution check (`>= 128 px`), Laplacian variance blur check (`>= 40.0`), brightness/exposure check, ExG/HSV foliage screening. Color-tissue percentages explicitly labeled `visual_heuristic_only_not_diagnosis`.
- **Dataset & licensing audit:**
  - `pratikkayal/PlantDoc-Dataset`: **CC BY 4.0 confirmed** (GitHub API + `LICENSE.txt`; 28 `train/` classes, 27 `test/` classes; potato/tomato/corn only — **no rice, cassava, or wheat**).
  - Rice datasets on Mendeley (`dwtn3c6w6p`, `n8jpkpfz5p`, `z4hx2v3ywc`): `dwtn3c6w6p` API metadata returned empty license field; other two timed out. Manual license verification required before download.
  - `PlantVillage` (`CC BY-NC-SA 4.0`) and `Kaggle Cassava` (competition rules): excluded from commercial training without written permission.
- **Tooling ready:** `scripts/audit_leaf_dataset.py` (SHA-256 duplicates, aHash near-duplicates, cross-class conflict check, leakage-free cluster split) and `scripts/train_leaf_model.py` (MobileNetV3-Small, exact NumPy metrics, ONNX export `<= 25 MB`).
- **Missing for activation:** Cleaned field dataset, GPU training run (`torch`/`torchvision`/`onnx`/`onnxruntime` absent locally), held-out field confusion matrix/macro-F1 report, and `LEAF_MODEL_PATH` + `LEAF_MODEL_MANIFEST_PATH` deployment.

## 4. Scientific & Data Integrity Register

| Module | Data Reality | Hardcoded / Fallback Disclosure | Action Taken / Status |
|---|---|---|---|
| `weather_service.py` (`/weather/current`, `/reference`) | Live Open-Meteo (16 d cap) & NASA POWER (12 m, D-4) | Returns empty degraded payload when upstream fails | Marked `REAL` when `live`, `UNAVAILABLE` when degraded/missing. |
| `soil_intelligence.py` (`/parcels/{id}/soil`) | Stored SoilGrids v2.0 (250 m model) or **hardcoded regional defaults** (`21.4/14.2/1.6/5.8` MDG; `28.2/22.8/2.4/6.6` LUX) | Regional defaults used silently when `SoilProfile` missing | **Fixed in this consolidation:** provenance now discloses `has_db_profile: false` and explicit fallback source (`ESTIMATED`). |
| `engine.py` (`/parcels/{id}/recommendation`) | Weighted rule engine over FAO ECOCROP + NASA POWER + SoilGrids/defaults | Demo backtest Top-1 20.8%, Top-3 91.7% (n=24) | Marked `ESTIMATED` with `component_sources` listed; never `REAL`. *(Minor debt: `main.py` passes `engine_version="rules-v1"` while model default is `rules-v2`.)* |
| `weather_service.py` (`/parcels/{id}/diseases`) | Rule-based weather watch (14 d) | Not a pathogen test | Marked `ESTIMATED` (or `UNAVAILABLE` if weather missing). |
| `leaf_diagnosis.py` (`/parcels/{id}/diagnose`) | Real image QA + pluggable ONNX | No trained model deployed | Simulated fallback removed; honestly returns `model_unavailable`. |
| `economics.py` (`/parcels/{id}/economics`) | Static 2025–2026 catalog, fixed `EUR_TO_MGA = 5000.0`, ±15% band | Docstring line 25 previously said `"certifiés"`; line 262 has `db.query(Parcel).first()` fallback (mitigated by route `require_parcel_owner`) | Comment cleaned; marked `ESTIMATED` (`prices_are_internal_estimate: true`). Direct function fallback logged in risk register. |
| `dynamic_engine.py` (`/restoration/plan`) | Optional Tavily API or **static fallback snippets** | Previously labeled fallback as `"tavily_live_web_intelligence"`! | **Fixed in this consolidation:** relabeled `"internal_static_reference_fallback"` with honest `ESTIMATED` provenance + UI badge update. |
| `restoration_service.py` (`/reforestation/plan`) | Static multi-use catalog + 12% wooded area mean CO₂ | Not field-measured or certified carbon | Marked `ESTIMATED` with explicit non-certified limitation. |
| `passport_generator.py` (`/passport/{id}`) | 4-pillar internal score + SHA-256 document hash | Seal proves integrity only, not legal/bank certification | Marked `ESTIMATED` across API, PDF, and UI. |
| `rupture_twin.py` (`/rupture/simulate`) | Spatial scenario model (15 km radius) | Hypothetical shock propagation | Marked `SIMULATED` (never `REAL`). |
| `PastEventsScreen.jsx` chart | Static `dataVegetation` array | Previously described as NASA POWER/IBTrACS NDVI | Relabeled `"Illustrative"` with `SIMULATED` `ProvenanceBadge`. |

## 5. Technical Architecture & Debt Audit

- **Strengths:** Clean FastAPI + Pydantic v2 + SQLAlchemy + Alembic separation; centralized `auth.py` ownership guards; `storage.py` abstraction; `provenance.py` canonical envelope; modular React + Vite SPA.
- **Concrete technical debt (no speculative rewrite):**
  - `app/main.py` (~1,650 lines) concentrates most route handlers — split into domain routers incrementally during Phase 1 (`routers/parcels.py`, `routers/weather.py`, etc.).
  - `app/economics.py:262-263` keeps an internal `db.query(Parcel).first()` fallback inside `calculate_expected_yield` (route is protected, internal callers must pass validated parcel IDs).
  - `RecommendationResponse` in `app/main.py` returns `engine_version="rules-v1"` while `models.py`/`passport_generator.py` use `rules-v2` — align once backtest benchmark is re-run.
  - Background job queue absent (heavy satellite/ML tasks in Phase 1 will need async workers).
  - Frontend lacks a unit/DOM test runner (Vitest + RTL recommended in Phase 1).
  - Observability: structured JSON logging, metrics, and error tracking (e.g., Sentry) not yet configured.

## 6. Security & Reliability Audit

- **Authentication & IDOR:** Mandatory JWT on private routes; `require_parcel_owner` and `require_chat_session_owner` enforced across parcels, photos, diagnostics, weather (scoped), diseases, reforestation, passport, rupture, and provenance (`test_security_auth_idor.py` 9/9, `test_mission_022_isolation.py` 6/6).
- **Uploads & downloads:** Size/pixel limits, Pillow decode, EXIF strip, `safe_path_within`, `nosniff`, `AuthenticatedImage.jsx`.
- **Secrets & CORS:** No hardcoded prod JWT defaults; wildcard `*` + credentials rejected. **Action required:** rotate previously exposed Groq API key preview in Render dashboard.
- **Dependency vulnerability scan:** `pip-audit`, `safety`, and `bandit` are **not installed** in this environment — dependency CVE scanning remains pending CI setup.
- **Remaining non-critical French remnants:** Docstrings/comments, bilingual input routing keywords (intentional), and seeded event text strings (`app/main.py:617–652`). All inspected user-facing UI pages, error details, and PDFs are English-only.

## 7. Multi-Agent & Phase 1 Readiness Notes

The existing `app/provenance.py` (`ProvenanceRecord`), `app/storage.py` (`StorageBackend`), `app/leaf_diagnosis.py` (`LeafModelBackend`), and `LLMAudit` table already establish clean contracts that specialized Phase 1 agents (Earth Observation, Soil/Agronomy, Climate, Market, RAG, Vision, Digital Twin, Environmental) can exchange safely without premature refactoring.
