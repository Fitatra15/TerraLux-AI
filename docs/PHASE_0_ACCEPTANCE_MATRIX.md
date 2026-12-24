# TerraLux AI — Phase 0 Formal Acceptance Matrix

> **Classifications:**
> - `PASS` — verified through executed tests or live production evidence.
> - `PARTIAL` — implementation exists, validation incomplete.
> - `BLOCKED` — requires external resource, provisioning, dataset license, or governance decision.
> - `FAIL` — verified requirement not satisfied.

## Mission 0.4 — Infrastructure, Persistence & Reconciliation

| ID | Criterion | Code Impl. | Local Test | Integration | Prod Valid. | Scientific | Status | Evidence |
|---|---|---|---|---|---|---|---|---|
| 0.4.1 | Git worktree reconciliation (`origin/main` + Missions 0.2–0.4) | Done | Done | Done | Done | N/A | `PASS` | Committed `8a91e9d`, pushed fast-forward to `origin/main`, live on Render. |
| 0.4.2 | Original repo & `terralux.db` preserved untouched | Done | Done | Done | N/A | N/A | `PASS` | `d:\Terralux-IA\terralux.db` SHA-256 unchanged (`66C151CB...5EC18D8`). |
| 0.4.3 | Alembic baseline `0001 → 0002` preserves 27 tables, 275 parcels, 7 FK orphans | Done | Done | Done (copy) | Pending | N/A | `PASS` | Temp-copy verification: 27 → 28 tables, 4 `parcel_photos` cols added, `integrity_check = ok`. |
| 0.4.4 | `0003_parcel_user_id_not_null.py` safely held pending owner policy | Done | Done | N/A | N/A | N/A | `PASS` | Located in `migrations/pending/` with `user_id IS NULL` guard. |
| 0.4.5 | `StorageBackend` abstraction (`local` + S3 interface) | Done | Done | Partial | Local only | N/A | `PARTIAL` | `LocalStorageBackend` tested; no live S3/MinIO bucket verified. |
| 0.4.6 | Live PostgreSQL production database validated | Scripts ready | DDL offline | Dry-run | **None** | N/A | `BLOCKED` | Requires provisioned PostgreSQL URL/credentials. |
| 0.4.7 | Durable cloud object storage & automated backup/restore | Done (local script) | Done | None | **None** | N/A | `BLOCKED` | `scripts/backup_sqlite.py` covered by `tests/test_backup_sqlite.py` (byte-identical copy, SHA-256 manifest, tamper detection); `scripts/backup_postgres.sh` syntax-checked. Cloud S3/MinIO durability, scheduled Postgres backups and restore drills remain BLOCKED on provisioning; Render free disk stays ephemeral. |
| 0.4.8 | Rotation of previously exposed Groq API key preview | N/A | N/A | N/A | Pending | N/A | `BLOCKED` | Requires Render dashboard operator action. |

## Mission 0.5 — Real Computer Vision Leaf Diagnosis

| ID | Criterion | Code Impl. | Local Test | Integration | Prod Valid. | Scientific | Status | Evidence |
|---|---|---|---|---|---|---|---|---|
| 0.5.1 | Remove simulated fallback & false `DINOv2` / `Confirmed` claims | Done | Done | Done | Done | Done | `PASS` | `test_leaf_diagnosis_mission05.py`; live JS bundle verified (`HAS_FROZEN_DINOV2=False`). |
| 0.5.2 | Real image preprocessing & quality screening (blur/exposure/foliage) | Done | Done | Done | Done | Done | `PASS` | Pillow + NumPy Laplacian/ExG/HSV screening tested in `test_leaf_diagnosis_mission05.py`. |
| 0.5.3 | Pluggable `OnnxLeafModelBackend` + confidence gating | Done | Done | Stub test | Pending | Pending | `PASS` | Tested with stub & missing artifact (`model_unavailable`, `uncertain`, `insufficient_evidence`). |
| 0.5.4 | Reproducible dataset auditor & anti-leakage splitter | Done | Done | Synthetic | N/A | N/A | `PASS` | `scripts/audit_leaf_dataset.py` + `test_leaf_dataset_audit.py`. |
| 0.5.5 | Reproducible training/metrics/ONNX export CLI | Done | Metrics unit | Pending GPU | N/A | Pending | `PARTIAL` | `scripts/train_leaf_model.py` ready; `torch`/`onnx`/`onnxruntime` absent locally. |
| 0.5.6 | Commercial-safe field dataset verified & audited (incl. rice) | Partial | None | None | N/A | Pending | `BLOCKED` | PlantDoc CC BY 4.0 verified (no rice/cassava/wheat); Mendeley rice license check timed out / blank field. |
| 0.5.7 | Trained, held-out evaluated ONNX model (`< 25 MB`) deployed | None | None | None | None | None | `BLOCKED` | Depends on 0.5.6 + GPU training environment. |

## Mission 0.6 — Provenance & Scientific Traceability

| ID | Criterion | Code Impl. | Local Test | Integration | Prod Valid. | Scientific | Status | Evidence |
|---|---|---|---|---|---|---|---|---|
| 0.6.1 | Canonical `DataStatus` (`REAL`/`ESTIMATED`/`SIMULATED`/`UNAVAILABLE`) + `ProvenanceRecord` | Done | Done | Done | Done | Done | `PASS` | `app/provenance.py` + `test_provenance_foundation.py`. |
| 0.6.2 | Authenticated `GET /api/system/provenance` (zero secret leaks) | Done | Done | Done | Done (`401`) | Done | `PASS` | `test_provenance_api.py`; live Render returns `HTTP 401` anonymous. |
| 0.6.3 | Provenance on `/weather/current`, `/weather/reference`, `/diseases`, `/reforestation/plan`, `/passport/{id}`, `/rupture/simulate` | Done | Done | Done | Bundle live | Done | `PASS` | Verified by `tests/test_provenance_api.py`; live Render serves `index-Cz4BfZwW.js`. |
| 0.6.4 | Provenance on `/soil`, `/recommendation`, `/economics`, `/restoration/plan` | Done | Done | Done | Pending push | Done | `PASS` | Implemented & tested in this consolidation; honest fallback labels added to `soil_intelligence.py` and `dynamic_engine.py`. |
| 0.6.5 | Accessible English-only `ProvenanceBadge.jsx` integrated into UI | Done | Contract test | Vite build | Bundle live | Done | `PASS` | Integrated in `ParcelDetail.jsx`, `ReforestationPlanScreen.jsx`, `ResiliencePassportScreen.jsx`, `PastEventsScreen.jsx`. |
| 0.6.6 | Automated DOM/RTL rendering tests for frontend components | Done | Done | CI green | N/A | N/A | `PARTIAL` | Vitest 2 + React Testing Library/jsdom are configured; 2 test files and 4 tests cover `ProvenanceBadge` and English-only locale resources. Broad component/E2E coverage remains future work. |
| 0.6.7 | Automated dependency vulnerability scan (`pip-audit`/`bandit`) | Done | N/A | CI blocking | N/A | N/A | `PARTIAL` | `.github/workflows/ci.yml` fails on blocking advisories and runs Bandit at medium+; run `51532421250` succeeded. Documented runtime exceptions remain: Pillow/dnspython on Python 3.10, python-jose with no upstream fix, and unused ecdsa signing material. |

## Critical Blockers Before Unconditional Production / Full Phase 1

1. **Managed PostgreSQL + S3-compatible storage** (Mission 0.4): blocks production-grade persistence for all Phase 1 time-series, polygons, and satellite rasters.
2. **Legacy 275-parcel governance** (Mission 0.4): blocks enforcing `parcels.user_id NOT NULL` (`0003`).
3. **Licensed rice/field dataset + GPU training** (Mission 0.5): blocks real automated disease diagnosis (does **not** block Phase 1.1, 1.3, 1.4, or 1.5).

## Final 2026-12-24 Stabilization Evidence

- Backend: `193 passed, 2 skipped, 3 warnings`; frontend Vitest: `2 files, 4 tests passed`; production Vite build succeeded.
- Security gates: Bandit over `app` and `scripts` exits 0; dependency policy exits 0 with only documented Python 3.10 runtime / no-upstream-fix exceptions.
- GitHub Actions run `51532421250` succeeded for backend pytest, dependency policy, Bandit, frontend Vitest, and frontend production build.
- Render public checks: `/api/health` returns 200 with the deployed Git revision; `/` returns 200; anonymous `/api/eo/status` returns 401; `/openapi.json` returns 200 in English.
- External blockers remain unchanged: managed PostgreSQL/PostGIS, S3-compatible storage and backup drills, licensed training data plus GPU resources for ONNX training, CDSE authenticated pixel acquisition, and LLM/search/market provider credentials provisioned in the Render dashboard.
