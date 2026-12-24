# TerraLux AI — Master Roadmap

> **Strategic Vision:** TerraLux AI is an international agricultural, environmental, and scientific intelligence platform — not merely a farm app with a chatbot.
>
> **Guiding Loop:** `OBSERVE → UNDERSTAND → PREDICT → DECIDE → EVALUATE → LEARN`
>
> **Language Policy:** Strict English-only across UI, API errors, AI assistant, RAG, recommendations, alerts, reports, and user-facing documentation.
>
> **Scientific Honesty Policy:** Every output distinguishes `REAL`, `ESTIMATED`, `SIMULATED`, and `UNAVAILABLE` data.

---

## Phase 0 — Foundations

### 0.1 Technical & Scientific Audit
- **Status:** `COMPLETED`
- **Goal:** Identify critical P0 security, persistence, and scientific-honesty risks across the codebase.
- **Sub-missions:** Static audit of SQLite/Render, auth/IDOR, uploads, simulated leaf diagnosis, JWT/CORS, misleading labels, synthetic data, existing tests.
- **Dependencies:** None.
- **Technologies:** Static inspection, pytest audit.
- **Required Data:** Existing repository source code.
- **Acceptance Criteria:** P0 matrix documented with file/line references and remediation order.
- **Tests:** Audit only (no code modifications).
- **Risks & Limits:** Point-in-time snapshot; re-verified continuously during subsequent missions.

### 0.2 Authentication & JWT/CORS Hardening
- **Status:** `COMPLETED`
- **Goal:** Enforce mandatory JWT authentication on private routes and secure production JWT/CORS configuration.
- **Sub-missions:** Mandatory auth dependencies, `require_parcel_owner`, `require_chat_session_owner`, production JWT secret enforcement (≥ 32 chars, no defaults), CORS wildcard+credentials rejection.
- **Dependencies:** 0.1.
- **Technologies:** FastAPI, `bcrypt`, `python-jose`, Pydantic Settings.
- **Required Data:** User credentials (salted bcrypt hashes).
- **Acceptance Criteria:** HTTP 401 on anonymous access to private routes; weak/default production JWT rejected; wildcard CORS with credentials rejected.
- **Tests:** `tests/test_security_auth_idor.py` (9/9 passing).
- **Risks & Limits:** Live Render dashboard must retain a strong `JWT_SECRET` and `ENVIRONMENT=production`; previously exposed Groq preview key should be rotated.

### 0.2.2 Multi-Tenant Isolation & Authorization
- **Status:** `COMPLETED`
- **Goal:** Eliminate all cross-user data leaks and hardcoded frontend fallbacks.
- **Sub-missions:** Isolate `/restoration/plan`, `/rupture/*`, `dynamic_engine.py`, force `role="farmer"` on public registration, safe physical photo deletion on chat-initiated parcel deletion, remove hardcoded demo UUIDs/passports.
- **Dependencies:** 0.2.
- **Technologies:** FastAPI, SQLAlchemy, React.
- **Required Data:** Multi-user parcel fixtures.
- **Acceptance Criteria:** Zero cross-user access; privileged roles blocked on public signup; no fake AAA fallbacks on API errors.
- **Tests:** `tests/test_mission_022_isolation.py` (6/6 passing), `tests/test_weather_phase1.py` ownership test passing.
- **Risks & Limits:** Institutional/admin cross-parcel views require a separately implemented admin provisioning workflow.

### 0.3 Image Upload & Download Security
- **Status:** `COMPLETED`
- **Goal:** Harden all photo upload/download paths against malicious files, traversal, bombs, and EXIF leaks.
- **Sub-missions:** Chunked size limit (10 MB), Pillow signature/decode validation, pixel limit (25 MP), server-generated filenames, high-quality re-encoding with EXIF stripping, `safe_path_within` containment, authenticated React image fetching.
- **Dependencies:** 0.2.2.
- **Technologies:** Pillow, FastAPI, `AuthenticatedImage.jsx`.
- **Required Data:** Valid JPEG/PNG/WEBP test images and adversarial fixtures.
- **Acceptance Criteria:** Invalid/oversized/traversal/pixel-bomb uploads rejected; EXIF GPS stripped; downloads enforce owner auth and `nosniff`.
- **Tests:** `tests/test_upload_security.py` (10/10 passing).
- **Risks & Limits:** HEIC format unsupported; antivirus scanning recommended before large-scale public onboarding.

### 0.4 Infrastructure, Persistence & Reconciliation
- **Status:** `IN PROGRESS` *(local persistence, backup tooling, migration chain, readiness probe and security headers delivered; live PostgreSQL/PostGIS and durable S3/MinIO remain external blockers)*
- **Goal:** Establish reliable persistence, versioned Alembic migrations, `StorageBackend` abstraction, production readiness evidence, and reconciled Git baseline.
- **Sub-missions:** SHA-256 backups, Alembic baseline `0001 → 0002`, `0003` held in `pending/`, `LocalStorageBackend` + S3 interface, `scripts/migrate_sqlite_to_postgres.py`, Git worktree reconciliation, English-only cleanup, Render baseline deployment (`8a91e9d`); Mission 2 additions — `app/deployment.py` aggregation, authenticated `GET /api/system/deployment-readiness`, baseline security-headers middleware (HSTS enabled only in production), owner-isolated end-to-end workflow test, and strict `crop_swap` target validation.
- **Dependencies:** 0.2, 0.2.2, 0.3.
- **Technologies:** SQLAlchemy, Alembic, Docker, FastAPI middleware, Render, PostgreSQL (target), PostGIS (target), S3/MinIO (target).
- **Required Data:** Legacy `terralux.db` (275 ownerless parcels, 7 broken FK orphans preserved).
- **Acceptance Criteria:** Migration `0001 → 0007` succeeds on a clean temporary database; SQLite copy backups verify with SHA-256; readiness probe reports DB/storage/migration/build/external gates without secrets; live PostgreSQL target + durable S3 verified before production onboarding.
- **Tests:** `tests/test_mission_04_persistence.py`, `tests/test_backup_sqlite.py`, `tests/test_deployment_readiness.py`, `tests/test_mission2_workflow.py`; live PostgreSQL and S3 smoke tests remain blocked on provisioned credentials/buckets.
- **Risks & Limits:** Render free tier currently uses ephemeral SQLite and local disk; live PostgreSQL/PostGIS connectivity has not yet been tested; S3 bucket connectivity requires configuration; `0003` (`user_id NOT NULL`) stays pending until legacy parcel governance is approved.

### 0.5 Computer Vision Plant Disease Diagnosis
- **Status:** `IN PROGRESS` *(honest CV quality pipeline, pluggable ONNX backend, dataset auditor, training/export pipeline, and UI deployed at `99d7672`/`28b702c`; trained validated model artifact pending)*
- **Goal:** Replace simulated leaf diagnosis with a genuine, reproducible, scientifically validated computer vision pipeline.
- **Sub-missions:**
  - Audit existing simulated pipeline — `COMPLETED`.
  - Real Pillow/NumPy image QA (resolution, Laplacian blur, exposure, ExG/HSV foliage screening) — `COMPLETED`.
  - Pluggable `OnnxLeafModelBackend` with confidence gating & honest `model_unavailable` state — `COMPLETED`.
  - Remove simulated `except` fallback & false `"DINOv2"` / `"Confirmed Final Diagnosis"` UI claims — `COMPLETED`.
  - Dataset license audit (`PlantDoc` CC BY 4.0, `PlantVillage` CC BY-NC-SA 4.0, `Cassava` competition rules) — `COMPLETED`.
  - Dataset auditor & leakage-free splitter (`scripts/audit_leaf_dataset.py`) — `COMPLETED`.
  - Reproducible MobileNetV3-Small training/metrics/ONNX export CLI (`scripts/train_leaf_model.py`) — `COMPLETED`.
  - Acquire/clean commercial-safe field dataset, train, evaluate held-out field metrics (macro-F1, precision, recall, confusion matrix), export ONNX (`< 25 MB`), deploy with `onnxruntime` — `NOT STARTED`.
- **Dependencies:** 0.3, 0.4.
- **Technologies:** Pillow, NumPy, PyTorch/torchvision (training environment), ONNX + `onnxruntime` CPU (serving).
- **Required Data:** PlantDoc (CC BY 4.0) + verified CC BY 4.0 rice/crop field datasets + agronomist-verified Luxembourg/Madagascar photos.
- **Acceptance Criteria:** Zero fabricated predictions; leak-free split verified; held-out field macro-F1/precision/recall/confusion matrix documented in manifest; ONNX size `< 25 MB`; live authenticated inference verified.
- **Tests:** `tests/test_leaf_diagnosis_mission05.py`, `tests/test_context_fusion.py`, `tests/test_leaf_dataset_audit.py`.
- **Risks & Limits:** Domain gap between lab images (PlantVillage) and real field photos; Render 512 MB RAM budget requires compact quantized/small CNN (`MobileNetV3-Small`).

### 0.6 Data Provenance & Traceability
- **Status:** `COMPLETED (Code & Local Validation)` / `PARTIAL (DOM tests pending)` *(all core API routes and reusable English-only `ProvenanceBadge` integrated across Weather, Soil, Recommendations, Economics, Disease Watch, Reforestation, Dynamic Restoration, Passport, Rupture Simulation, and Illustrative Vegetation Chart)*
- **Goal:** Establish a single cross-cutting provenance and traceability contract across every data source, estimate, AI output, and simulation.
- **Sub-missions:**
  - Audit existing `source`, `data_mode`, `engine_version`, `data_sources`, `model_info` fields — `COMPLETED`.
  - Unified `DataStatus` (`REAL`/`ESTIMATED`/`SIMULATED`/`UNAVAILABLE`) + `ProvenanceRecord` + `build_module_provenance_catalog()` — `COMPLETED`.
  - Authenticated runtime endpoint `GET /api/system/provenance` + `provenance` metadata on `/api/weather/current`, `/api/weather/reference`, `/api/parcels/{id}/diseases`, `/api/reforestation/plan`, `/api/passport/{id}` (GET/POST), `/api/rupture/simulate`, `/api/parcels/{id}/soil`, `/api/parcels/{id}/recommendation`, `/api/parcels/{id}/economics`, and `/api/restoration/plan` — `COMPLETED`.
  - Honest fallback disclosures added to `soil_intelligence.py` (`has_db_profile: false`), `dynamic_engine.py` (`internal_static_reference_fallback`), and `ReforestationPlanScreen.jsx` — `COMPLETED`.
  - Reusable accessible English `ProvenanceBadge.jsx` integrated into `ParcelDetail.jsx`, `ReforestationPlanScreen.jsx`, `ResiliencePassportScreen.jsx`, and `PastEventsScreen.jsx` (illustrative curve honestly marked `SIMULATED`) — `COMPLETED`.
  - Automated DOM/RTL frontend test runner & dedicated rupture simulation UI — `NOT STARTED` (tracked in Phase 1 / Risk R-10).
- **Dependencies:** 0.4, 0.5.
- **Technologies:** Pydantic v2, FastAPI, React.
- **Required Data:** Existing module metadata & upstream API headers.
- **Acceptance Criteria:** Every domain maps cleanly to `DataStatus`; zero estimates/simulations labeled `REAL`; backward compatibility preserved.
- **Tests:** `tests/test_provenance_foundation.py`, `tests/test_provenance_api.py` (135 passed, 2 skipped overall; Vite build passing).
- **Risks & Limits:** Must avoid breaking existing API clients or duplicating existing DB columns.

---

## Phase 0 Final Consolidation & Decision

- **Audit:** `docs/PHASE_0_FINAL_AUDIT.md`
- **Acceptance Matrix:** `docs/PHASE_0_ACCEPTANCE_MATRIX.md`
- **Phase 1 Technical Blueprint:** `docs/PHASE_1_TECHNICAL_BLUEPRINT.md`
- **Risk & Dependency Register:** `docs/TERRALUX_RISK_REGISTER.md`
- **Phase 1 Readiness Decision:** **`READY WITH CONDITIONS`**
  - **May start immediately (Wave 1):** `1.3 Climate Intelligence`, `1.4 Market Intelligence` (online product-price API), `1.5 RAG & Research Intelligence`.
  - **Gated on external provisioning / training:** `1.1 Earth Observation` & `1.8 Environmental` require managed PostgreSQL/PostGIS + S3 (Mission 0.4); live disease classification in `1.2` requires licensed field dataset + GPU-trained ONNX model (Mission 0.5); `0003` NOT NULL migration waits for legacy 275-parcel governance.

---

## Phase 1 — Agricultural, Scientific & Environmental Intelligence (Strategic Objectives)

**Mission 1 execution state (modules 1.1–1.9):** backend and frontend implementations, tests and migrations committed; full backend suite green (`254 passed, 2 skipped`), Vitest `9 passed`, production Vite build green, Bandit medium+ clean, dependency policy with zero blocking advisories, and the Alembic chain upgraded to `0007_twin_scenarios` on a clean temporary database. External resources remain gated and explicitly labelled: CDSE credentials for live Sentinel-2 pixels, managed PostgreSQL/PostGIS + S3, ONNX/GPU vision weights, live market/FX keys, Tavily/web-search key, and a held-out field-pilot split. No simulated value is published as `REAL`.

> These modules define the target modular architecture. Do **not** begin all of them simultaneously; each starts only after Phase 0 prerequisites and explicit scoping.

| Module | Status | Goal | Key Dependencies | Planned Tech & Data |
|---|---|---|---|---|
| **1.1 Earth Observation Intelligence** | `IN PROGRESS — 1.1-A & 1.1-B COMPLETED; 1.1-C ACCEPTED WITH CONDITIONS; 1.1-D CODE PRESENT (AWAITING LIVE DATA); 1.1-E CODE+TESTS PRESENT (GATED ON REAL OBSERVATIONS); 1.1-F READINESS METADATA ONLY (BLOCKED ON 0.4)` | **1.1-A (`1ef6dbc`)**: GeoJSON parcel boundaries & WGS84 math (`0004`). **1.1-B (`7205fb8` → `eo-indices-v1.1.0` / `s2-scl-qc-v1.1.0`)**: Pure-NumPy/Shapely spectral engine (EVI unbounded with unusual-value flag, per-index SCL water policy, native 20 m B11 provenance). **1.1-C (`fb474b3` + final validation)**: CDSE public STAC v1 discovery (verified live) + OAuth2 Process API connector (`TAR/TIFF` via Pillow) + `eo_observations` (`0005`) + `EarthObservationPanel.jsx` (`docs/MISSION_11C_CDSE_SENTINEL2.md`). First pixel acquisition awaits `CDSE_CLIENT_ID`/`SECRET` in Render secrets. **1.1-D**: viewer panel code present; charts and previews require live 1.1-C observations and use zero simulated backfill. **1.1-E (`app/eo/change.py`, `tests/test_eo_change_mission11e.py`)**: scalar two-scene comparison with coverage/cloud gates; code and tests present, not live-verified until persisted REAL observations exist. **1.1-F (`app/eo/connectors/s1_radar.py`, `tests/test_eo_s1_mission11f.py`)**: honest readiness descriptor only, no SAR measurements; blocked on Mission 0.4 (PG/PostGIS + S3), SNAP RTC processor, CDSE credentials and field calibration data. | 0.4 (PG/PostGIS + S3), 0.6, CDSE OAuth2 secrets | NumPy, Shapely, Pillow, httpx, Copernicus CDSE STAC v1 & Process API, PostGIS (target) |
| **1.2 Agricultural Intelligence** | `COMPLETED (CODE + TESTS)` — `app/soilgrids_client.py` (retry/backoff/cache, REAL-on-parse vs UNAVAILABLE) and `app/agronomy_service.py` rules-v3 explainable components, rotation planner, component provenance and ONNX capability report. Field calibration and trained ONNX model remain external dependencies. | Contextual crop/rotation/amendment engine combining parcel geometry, soil, weather, observations, satellite indices, and history | 0.6, 1.1, 1.3 | Weighted agronomic models + explainable rules + field trials |
| **1.3 Climate Intelligence** | `COMPLETED (CODE + TESTS)` — cached NASA POWER daily fetcher, GDD series, FAO-56 Hargreaves ET0 bucket balance, z-score anomalies, rule alerts and mounted `ClimatePanel.jsx`. No remote observation => UNAVAILABLE, never fabricated. | Enhanced Open-Meteo & NASA POWER historical/seasonal anomaly tracking, frost/drought/cyclone alerts with clear horizon limits | 0.6 | Open-Meteo, NASA POWER, NOAA IBTrACS |
| **1.4 Market Intelligence** | `COMPLETED (CODE + TESTS)` — generic live price adapter with disk cache, FX adapter with documented ESTIMATED static fallback, economics `live_prices` flag and strict parcel lookup (no silent fallback). Live providers remain UNAVAILABLE without API credentials. | Verified regional commodity prices connected to existing online product-price API, input cost tracking, FX updates, volatility bands with source & timestamp | 0.6 | Existing online product-price API, official feeds (Statec/ASTA, INSTAT/DRAE, FAO GIEWS) |
| **1.5 RAG & Research Intelligence** | `COMPLETED (CODE + TESTS)` — hybrid BM25+TF-IDF retrieval, verified-citation answers, PII redaction and guardrails, English-only output, grounding eval harness (`reports/rag_grounding.json`). Tavily web search stays UNAVAILABLE without a key; corpus is curated local data. | Grounded retrieval over peer-reviewed agronomic docs, official guides, and verified web sources with citations (strict English output) | 0.6 | Vector/BM25 retrieval, citation checker, Tavily (optional) |
| **1.6 Multi-Agent Intelligence** | `COMPLETED (CODE + TESTS)` — six specialist agents (agronomy, climate, market, EO, RAG, vision), tool ACL, intent orchestrator, owner-scoped routing and persisted audit traces (`0006_agent_traces`). No external LLM: retrieval/vision degrade to UNAVAILABLE instead of inventing answers. | Central orchestrator coordinating specialized Earth/Soil/Climate/Market/Vision/RAG agents sharing traceable `ProvenanceRecord` payloads | 0.5, 0.6, 1.1–1.5 | Structured tool-calling, `LLMAudit`, strict guardrails |
| **1.7 Digital Twin** | `COMPLETED (CODE + TESTS)` — deterministic 12-month water/growth/economics simulator, assumption manifest with per-item status, uncertainty bands, persisted scenarios (`0007_twin_scenarios`), side-by-side comparison API and `DigitalTwinPanel.jsx`. Every projection is labelled `SIMULATED`. | Living parcel twin linking polygon, history, soil, climate, satellite timeseries, decisions, outcomes, and scenario comparison | 1.1–1.4, 0.6 | Time-series store, transparent scenario assumptions |
| **1.8 Environmental Intelligence** | `COMPLETED (CODE + TESTS)` — REAL persisted NDVI baseline and decline alerts separated from ESTIMATED NDVI-threshold cover class and biomass proxy; invasive checklist with external registry (`GBIF`/`CITES`/`WDPA`) UNAVAILABLE; explicit no-carbon-claims disclaimer. | Multi-use reforestation tracking, ecological suitability, water/erosion/biodiversity indicators, auditable biomass estimates | 0.6, 1.1, 1.3 | Remote sensing land cover, verified species catalogs |
| **1.9 Research & Development** | `COMPLETED (GOVERNANCE CODE + TESTS)` — JSON experiment registry, SHA-256 dataset manifest with PII gate, rules-v3 Top-1/Top-3/MRR backtest with confusion matrix, English leaf-vision model card and guarded training template. Validated ONNX weights, GPU training and held-out field split remain external blockers. | Internal benchmarking, field pilot evaluation (`OBSERVE → EVALUATE → LEARN`), reproducible ML/agronomic experimentation | 0.5, 0.6, 1.1–1.8 | Real field ground-truth, confusion matrices, ablation reports |

---

## Mission 2 — Integration Validation, Hardening & Deployment Readiness

**Scope audited against the roadmap:** verify end-to-end ownership, integration wiring, persistence, security, frontend behavior, builds and migration readiness after Mission 1; complete only locally feasible defects; keep externally unavailable resources honestly labelled.

### Implemented and tested locally

- `GET /api/system/deployment-readiness` (`app/deployment.py`) reports database connectivity/dialect, local storage write-read-delete probe, Alembic head/chain status, frontend build-artifact presence, and each external gate as `CONFIGURED`, `REAL`, `ESTIMATED`, or `UNAVAILABLE`; it returns no secret values and requires authentication.
- Baseline HTTP security headers on every response: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and restricted `Permissions-Policy`; `Strict-Transport-Security` is emitted only when `ENVIRONMENT=production`.
- `tests/test_mission2_workflow.py` drives one authenticated two-user workflow: parcel creation, rules-v3 recommendations, rotation plan, baseline/drought digital-twin creation and comparison, multi-agent orchestration, environmental dossier, grounded offline RAG answer, R&D dataset manifest, and cross-user 403 isolation.
- `crop_swap` now fails closed with HTTP 400 when `target_plant_id` is absent or unknown; automatic top-crop fallback is removed from that explicit scenario type.
- Frontend provenance coverage expanded in `ProvenanceBadge.test.jsx` for `ESTIMATED`, `SIMULATED`, `UNAVAILABLE`, unrecognized status fallback, and explicit limitations.
- Migration chain `0001 → 0007` upgraded successfully on a clean temporary SQLite database; existing tests for SQLite backup/restore and downloads remain green.

### Verified status by category

| Category | Local implementation | Automated test evidence | External/deployment status |
|---|---|---|---|
| Backend workflow and owner isolation | Implemented | `254 passed, 2 skipped`; Render `/api/health` returns HTTP 200 and latest revision; SPA root returns HTTP 200; anonymous readiness returns 401 | Authenticated production readiness output, PostgreSQL/S3-backed operations and live external data sources still unverified |
| Persistence and migrations | SQLite/local disk + backup scripts + Alembic chain | Persistence and migration tests; clean `0007` upgrade | Managed PostgreSQL/PostGIS and S3/MinIO not provisioned |
| Security hardening | Auth, rate limiting, upload validation, readiness auth, security headers | Bandit medium+ clean; dependency policy zero blockers; header tests; public Render response carries `nosniff`, `DENY`, referrer and permissions-policy headers | HSTS emission, secret rotation and authenticated production policy still require environment confirmation |
| Frontend | Panels, badges, English-only provenance labels | Vitest `9 passed`; production Vite build green | Live static serving depends on production build/deploy |
| Scientific data | Rules, climate cache, offline RAG, simulated twin, ESTIMATED biomass | Unit/workflow tests assert status labels | No live Sentinel pixels, ONNX weights, market feed, biodiversity registry, or field ground truth yet |

### Remaining external blockers

1. CDSE OAuth2 credentials for live Sentinel-2 acquisition and Sentinel-1 processing.
2. Managed PostgreSQL/PostGIS instance, S3/MinIO bucket, production backups and restore drill.
3. Licensed field dataset, GPU training run, held-out metrics and validated ONNX artifact (`<25 MB`).
4. Live commodity/FX provider keys, Tavily web-search key, GBIF/CITES/WDPA access.
5. Production follow-up: obtain an authenticated session to read `/api/system/deployment-readiness`, provision PostgreSQL/PostGIS + S3/MinIO, confirm production `ENVIRONMENT`, rotate legacy secrets, and execute the backup/restore drill.

**Deployment statement:** the latest commit (`3dd03a6`) is served by the Render web service: public `/api/health` returns HTTP 200 with that revision, the SPA root returns HTTP 200, baseline security headers are present, and anonymous access to the readiness endpoint correctly returns 401. This is liveness/front-door evidence only; authenticated readiness, managed PostgreSQL/PostGIS, durable S3, CDSE imagery, ONNX inference and external registry data are not verified operational from this environment. No scientific observation or production data claim is inferred from that health check.

---

## Target Modular Architecture Principles

- Preserve strict separation between **ingestion/observation**, **analytics/engines**, **orchestration (AI Core)**, **provenance/audit**, and **presentation (React SPA)**.
- Share `ProvenanceRecord` across all engines so agents, UI, PDFs, and backtests reason over traceable data quality.
- Maintain historical memory of observations, recommendations, decisions, and measured outcomes (privacy-isolated per user).
- Keep continuous delivery strictly gated: `IMPLEMENT → TEST → FIX → COMMIT → PUSH → DEPLOY → VERIFY`.
