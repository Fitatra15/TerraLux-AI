# TerraLux-AI — Phase 1 Functional Acceptance Audit

- Baseline commit inspected: `42369212a2d44e4c207d7a44e0498fb3d95dc7f5`
- Production URL: https://terralux-ai.onrender.com/
- Audit date: 2026-12-28 (UTC+3)
- Method: repository inspection, backend pytest suite, frontend vitest suite, production HTTP probes, API schema inspection (`/openapi.json`).

## 1. Test and build evidence (baseline)

| Check | Command | Result |
| --- | --- | --- |
| Backend suite | `python -m pytest -q` | **301 passed, 2 skipped** (skipped: external CDSE acquisition paths without credentials) |
| Frontend suite | `npm run test` (vitest run) | **12 files, 48 tests passed** |
| Production build | `npm run build` | Success; 2041 modules; warnings: main JS ≈ 1.17 MB gzip 346 kB, three chunk ≈ 765 kB gzip 196 kB (Phase 6 code-splitting target) |
| Production health | `GET /api/health` | `200 {"status":"ok","version":"2.0.0","revision":"42369212…"}` — deployed commit matches baseline HEAD |
| Public SPA routes | `GET /login /about /privacy /terms /science` | All `200`; SPA fallback serves `index.html` |
| Film contract | `GET /api/journey/film` | `cinematic-film-v1`, `auto_presentation: true`, `visitor_controls: false`, 10 beats |
| Reforestation species | `GET /api/reforestation/species` | 6+ MDG species with uses, spacing, ESTIMATED biomass disclaimer |
| Protected API | `GET /api/system/llm-status` | `401` without Bearer token (expected; ownership enforcement present) |
| Weather endpoint | `GET /api/weather/current` | Honest `data_mode: degraded`, `UNAVAILABLE`, null numerics, provenance envelope; no fabricated values |

## 2. Workflow acceptance classification

Status legend: **WORKING** = code + tests + API evidence; **PARTIALLY** = works but with known external/data gaps; **BROKEN** = fails; **BLOCKED** = requires external credential.

| # | Workflow | Actual endpoint / module | Status | Evidence and notes |
| --- | --- | --- | --- | --- |
| W1 | Public homepage cinematic film | `CinematicFilm.jsx` · `film/engine.js` · `director.js` · `GET /api/journey/film` | **PARTIALLY WORKING** | Automatic 10-beat WebGL film, no playback controls, `FallbackFilm` no-WebGL fallback present. Gap: no substantial second public section under the hero (Phase 2). |
| W2 | Authentication + session persistence | `POST /api/auth/register`, `/auth/login`, `GET /api/me` · `AuthContext.jsx` · `AuthDock.jsx` | **WORKING** | Tests `test_security_auth_idor.py`, `test_auth_rate_limit.py`, `test_upload_security.py`; JWT in `localStorage`; 401 interceptor clears token/cache; IDOR parcel ownership enforced. |
| W3 | Parcel creation and selection | `POST /api/parcels`, `GET /api/parcels`, `ParcelPortfolio.jsx` | **WORKING** | `test_mission2_workflow.py`, `test_mission_04_persistence.py`; geometry validation in `app/geometry.py`; portfolio list/create/delete flows implemented. |
| W4 | Parcel analysis (soil + recommendation) | `GET /parcels/{id}/soil`, `/recommendation`, `/agronomy/v3` | **WORKING** | `test_engine.py`, `test_dynamic_engine.py`, `test_agronomy_mission12.py`; SoilGrids client returns ESTIMATED soil profile; ranked crop outputs with reasons. |
| W5 | Climate and soil visualization | `weather_service.py`, `realtime_weather.py`, `climate_service.py`; `ClimatePanel.jsx` | **PARTIALLY WORKING** | Open-Meteo direct probe healthy; Render egress intermittently degraded → endpoint returns UNAVAILABLE with nulls (honest). NASA POWER reference (J-4 margin) and SPoRT-LIS-style soil moisture heuristic labelled REAL/ESTIMATED/UNAVAILABLE. |
| W6 | Crop recommendations | `app/engine.py`, `app/agronomy_service.py`; `ParcelDetail.jsx` | **WORKING** | Rule-based FAO ECOCROP + climate/soil scoring; reasons positive/rotation; score shown with provenance badge. |
| W7 | Scientific source explorer | `app/science/*`, `app/rag/*`; `ScienceExplorerPage.jsx` | **PARTIALLY WORKING** | Tests `test_axis3_science.py`, `test_rag_service.py`, `test_provenance_api.py`; CORE API key absent → connector UNAVAILABLE by design; OpenAlex/Crossref metadata connectors operate without key. |
| W8 | Digital twin + growth simulation | `app/digital_twin/*`; `three/CropTwin3DPanel.jsx` | **WORKING** | `test_twin_mission17.py`; scenarios carry `data_status=SIMULATED`; yield/water/profit marked SIMULATED vs reference ESTIMATED; never presented as measured yield. |
| W9 | Market and environmental intelligence | `app/market_service.py`, `environmental_service.py`, `eo/*` | **PARTIALLY WORKING** | `test_market_mission14.py`, `test_environmental_mission18.py`; live commodity/FX providers need keys (`MARKET_API_BASE_URL`, `MARKET_API_KEY`) → ESTIMATED reference bands; Sentinel-2 CDSE acquisitions BLOCKED without credentials; biomass explicitly non-certified. |
| W10 | Assistant chat with parcel context | `POST /api/chat`; `app/chat_agent.py`; `ChatWidget.jsx` | **WORKING** | `test_phase5_polish.py`: explicit `parcel_id` never replaced by free-name search; unknown explicit parcel rejected with "not found"; pesticide guardrail routes to ASTA/DRAE; Groq active externally when key present (`active_model: llama-3.3-70b-versatile`, audit `EXTERNAL_MODEL_USED`). |
| W11 | Error handling and API availability | Global middleware, degraded payloads, `cachedGet` TTL cache, 401 interceptor | **WORKING** | Missing providers return `data_status`/`UNAVAILABLE` envelopes; no fabricated scientific placeholders in weather/soil modules. |
| W12 | Resilience passport + PDF | `app/passport_generator.py`, `ResiliencePassportScreen.jsx` | **PARTIALLY WORKING → FIXED in Phase 1** | Score labelled internal; SHA-256 = integrity only. Residual UI labels (OFFICIAL/Sovereign registry/Rating) and KB marketing phrases corrected in this phase. |
| W13 | Reforestation / restoration plan | `app/restoration_service.py`; `ReforestationPlanScreen.jsx` | **WORKING** | `test_phase3_restoration.py`; biomass `ESTIMATED`, "not certified" disclaimer present; 6 MDG species, usage split, calendar. |
| W14 | Leaf diagnosis | `app/leaf_diagnosis.py`; `LeafDiagnoseModal.jsx` | **BLOCKED** | ONNX model artifact absent (`LEAF_MODEL_PATH` unset) → diagnosis UNAVAILABLE with documented confidence thresholds; code path tested via `test_leaf_diagnosis_mission05.py`. |
| W15 | Persistence (DB + uploads) | `app/db.py`, `app/storage.py`, `render.yaml`, `Dockerfile` | **BLOCKED (infra)** | Default `sqlite:///./terralux.db` on ephemeral Render disk; `STORAGE_BACKEND=s3` interface implemented but inactive; requires managed Postgres + object-storage credentials (Phase 6/infra decision). |

## 3. Prioritized defect register

| ID | Severity | Defect | Location | Action | Phase |
| --- | --- | --- | --- | --- | --- |
| D1 | P1 compliance | UI strings "OFFICIAL RESILIENCE PASSPORT", "Sovereign Trust Registry", "Sovereign Rating", "certified PDF"; KB answers "Sovereign Enterprise Edition" / "official PDF documents" | `ResiliencePassportScreen.jsx`, `locales/en.json`, `data/knowledge_base.json`, `scripts/generate_knowledge_base.py` | Replaced with internal-estimate / internal-record wording; PDF described as internal summary with SHA-256 integrity seal only. | Phase 1 (done) |
| D2 | P1 product | No second public content section; public page is single-viewport hero | `LoginPage.jsx` | Add four-domain scientific intelligence section + OBSERVE→UNDERSTAND→PREDICT→DECIDE→EVALUATE→LEARN narrative below the film, preserving `/login` and the automatic 3D experience. | Phase 2 |
| D3 | P1 compliance | Production DB ephemeral SQLite; uploaded photos and passport PDFs lost on redeploy | `render.yaml`, `Dockerfile`, `app/db.py`, `app/storage.py` | Code already supports Postgres (`DATABASE_URL`) and S3 (`STORAGE_BACKEND=s3`); provision managed Postgres + object storage, add migration/seed-runbook; keep SQLite as local fallback only. | Phase 6 / infra |
| D4 | P2 performance | Vite chunks > 500 kB (main ≈ 1.17 MB, three ≈ 765 kB) | `frontend/vite.config.js` | Manual chunks / dynamic imports for three.js, heavy panels; verify mobile bundle budget. | Phase 6 |
| D5 | P1 data | CDSE Sentinel-2 acquisition blocked without credentials; leaf ONNX model absent | `app/eo/*`, `app/leaf_diagnosis.py` | Keep UNAVAILABLE states; document required env vars; do not synthesize imagery or diagnoses. | Phases 4/6 |
| D6 | P2 UX | No documented read-only demo account/scripted scenario for professor walkthrough | docs + seed | Prepare seeded demo scenario with clearly labelled synthetic/SIMULATED data and a checklist. | Phase 6 |
| D7 | P2 robustness | Render egress to Open-Meteo observed degraded during one probe; weather fallback already honest | `app/realtime_weather.py`, `app/weather_service.py` | Add one short retry before degraded payload; verify front-end shows UNAVAILABLE badge with source timestamp. | Phases 4/6 |
| D8 | P2 code hygiene | Router mounted twice (`/` and `/api`) enlarges OpenAPI; harmless but redundant | `app/main.py` | Keep `/api` as canonical; evaluate removing root alias after client audit. | Phase 6 |
| D9 | P1 scientific integrity | Verify every chart/panel exposes source, date, method, units, status label, limitation | All scientific panels | Extend `ProvenanceBadge` usage to climate, soil, market and twin panels; mark REAL/ESTIMATED/SIMULATED/UNAVAILABLE. | Phase 4 |
| D10 | P1 flow | End-to-end navigation/empty/session states need browser verification after visual changes | Pages under `frontend/src` | Browser-automated workflow test visitor → login → portfolio → parcel → analysis → science → twin → saved record. | Phase 5 |

## 4. Critical defects fixed during Phase 1 (D1)

1. `frontend/src/pages/ResiliencePassportScreen.jsx`:
   - "OFFICIAL RESILIENCE PASSPORT" → "INTERNAL RESILIENCE ASSESSMENT"
   - "Sovereign Trust Registry" → "Internal evaluation record"
   - "Sovereign Rating" → "Internal score class"
   - "Error opening certified PDF." → "Error opening the internal PDF."
2. `frontend/src/locales/en.json`:
   - `brand.tier`: "Tier 1 Data Architecture" → "Reference scientific data architecture"
   - `portfolio.certified_data`: "NASA & SoilGrids Data" → "NASA POWER · ISRIC SoilGrids · FAO ECOCROP (provenance-labelled sources)"
3. `data/knowledge_base.json` (500 entries) + `scripts/generate_knowledge_base.py`:
   - Version answer: removed "Sovereign Enterprise Edition"; states internal research advisory build, no third-party certification.
   - Export answer: removed "official PDF documents"; internal summary PDFs with SHA-256 seal, not official/bank/insurer/government/carbon certificates.

## 5. Verification after Phase 1 fixes

- Targeted backend: `pytest tests/test_phase5_polish.py tests/test_chat_v2.py tests/test_phase2_assistant.py tests/test_passport.py tests/test_provenance_foundation.py tests/test_rag_service.py` → **29 passed**.
- Targeted frontend: `vitest run` on locales, AuthDock, LoginPage, CinematicFilm, director → **16 passed**.
- Full backend baseline: 301 passed / 2 skipped; full frontend baseline: 48 passed; production build successful.

## 6. Deployment note

Local git credentials are not configured in this environment (`gh` token invalid; `git push` rejected without a terminal prompt). Fixes are committed locally only; Render has **not** been redeployed from this phase. Pushing requires a valid GitHub PAT or push from the owner machine; production revision remains `42369212`.
