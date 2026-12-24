---
title: TerraLux AI
emoji: 🌱
colorFrom: green
colorTo: emerald
sdk: docker
app_port: 8000
pinned: false
---

# TerraLux AI 🌍🌾
### Sovereign, explainable, multimodal agronomic decision support
**Grand Duchy of Luxembourg (temperate) & Republic of Madagascar — Diana Region (tropical)**

[![Test Suite](https://img.shields.io/badge/pytest-191%20passed%20/%202%20skipped%20(local)-blue.svg)]()
[![Backtest latest run](https://img.shields.io/badge/Backtest%20latest%20run-Top--3%2047.6%25%20(below%2070%25%20pilot%20threshold)-orange.svg)]()
[![Guardrails](https://img.shields.io/badge/Agronomic%20guardrails-rule%20based-blue.svg)]()
[![Hosting](https://img.shields.io/badge/demo-Render%20free%20SQLite%20ephemeral-orange.svg)]()
[![License](https://img.shields.io/badge/license-EUPL--1.2-blue.svg)]()

> Production demo: `https://terralux-ai.onrender.com` (free plan, ephemeral SQLite/local disk; not a durable production deployment).

---

## 💡 Vision

TerraLux AI is a decision-support platform that turns agricultural spatial data into explainable recommendations: a parcel resilience passport (internal estimate), a rupture/jumeau simulation, and transnational agronomic collaboration with data ownership preserved. Resilience grades remain **internal estimates** until an independent third party (bank, insurer, carbon registry) audits them.

A single agronomic decision engine serves **Luxembourg** (supply security, agro-ecological transition) and **Madagascar (Diana)** (cyclone resilience, cash-crop value), under a strict explainability policy: no black-box claim, every inference exposes its source, date and uncertainty.

---

## 🌟 Three Historical Innovations (honesty labels)

| Innovation | What it does | Verified status |
| :--- | :--- | :--- |
| **I1: Resilience Passport** | Aggregates soil, climate, water and health indicators into an internal resilience grade (AAA, AA, A, B) with SHA-256 seal and QR integrity code. | Code and PDF/QR generation implemented; grade is an **internal estimate**, bank/insurer acceptance requires external audit (`docs/AVIS_JURIDIQUE_ET_CONFORMITE.md` §1). |
| **I2: Rupture Twin** | Rule-based spatial stress-propagation graph (≤15 km) for drought (>45 days) or cyclone scenarios; interactive GeoJSON output. | `data_status=SIMULATED`; no calibrated physical model yet. |
| **I3: Federated Chatbot** | Demonstrator of a federated coordination loop with SHA-256 gradient hashes and a differential-privacy parameter (`epsilon=1.0`). | **Simulation/demonstrator only**: synthetic gradients, no trained model, no remote nodes; not a production federated-learning deployment. |

---

## 📊 Validation & Backtesting (latest committed artifact)

The agronomic engine was evaluated on the local demonstration ground-truth set (`backtest.py`, 25 annotated rows; 21 matched to catalog plants in the latest run). The latest committed run (`reports/last_run.json`, engine `rules-v2`) reports:

- **Top-1 Accuracy:** 14.3 %
- **Top-3 Accuracy:** 47.6 %
- **MRR:** 0.286
- **Verdict:** **NOT pilot-ready** (Top-3 below the 70 % threshold). Earlier documentation figures (Top-1 20.8 %, Top-3 91.7 %, MRR 0.535, n=24) are **not reproduced by any committed report artifact** and must not be quoted as current results.
- Reports: `reports/backtest_report_*.html`; API: `/backtest/*`.

These numbers concern a small demonstration dataset; they are not statistical validation on real farms. A field dataset and leakage-free splits are required before pilot claims.

---

## 🤖 Chatbot V2: Memory, Feedback & Strict Guardrails

The agent (`chat_agent.py`) calls real backend tools and refuses out-of-scope requests:
1. **Session memory:** last exchanges persisted in `chat_sessions` / `chat_messages`.
2. **Feedback:** user ratings persisted via `POST /chat/feedback`.
3. **Guardrails:** no pesticide dosage (redirect to ASTA Luxembourg / DRAE Madagascar); no human/animal veterinary advice; yield answers framed probabilistically.
4. **Benchmark (`eval_chatbot.py`):** 30 questions; scores must be regenerated and published after each run. The current committed report uses French questions and must be replaced by an English RAG benchmark (Mission 1.5).

Provider chain: Groq → OpenAI-compatible → Ollama → local rule engine. `/system/llm-status` exposes only booleans (no key material).

---

## 🔒 Sovereignty, RGPD & Auditability

- **Target EU hosting:** `docker-compose.eu.yml` prepared for Scaleway / Exoscale (Bissen) / OVHcloud. The current demo runs on Render free (Frankfurt); vendor audit and EU-transfer certification remain open.
- **Right to erasure (Art. 17 GDPR):** `DELETE /parcels/{id}/photos` removes files from storage and rows from the database.
- **Art. 30 register:** `GET /compliance/registre`.
- **LLM inference audit:** SHA-256 hashes in `llm_audit`; `GET /audit/llm`.
- Documentation:
  - [compliance/DPIA_simplifie.md](compliance/DPIA_simplifie.md)
  - [compliance/registre_traitements_art30.md](compliance/registre_traitements_art30.md)
  - [compliance/guide_souverainete_cloud.md](compliance/guide_souverainete_cloud.md)
  - [docs/AVIS_JURIDIQUE_ET_CONFORMITE.md](docs/AVIS_JURIDIQUE_ET_CONFORMITE.md)

---

## 🚀 Quick Start

### 1. Docker Compose (sovereign EU stack)
```bash
git clone https://github.com/Fitatra15/TerraLux-AI.git
cd TerraLux-AI
docker compose -f docker-compose.eu.yml up -d --build
curl http://localhost:8000/api/health
```

### 2. Local development (Python 3.10+)
```bash
python -m venv venv
# Windows: .\venv\Scripts\activate
# Linux/macOS: source venv/bin/activate

pip install -r requirements.txt

# Demo seed (plants, regions, knowledge base; demo parcels disabled in production)
python db_seed.py

# Offline backend test suite (Mission 2 validation: 254 collected cases pass with 2 skipped in this
# sandbox; the legacy `terralux.db` migration-verification fixture may skip on a clean machine)
pytest -q

uvicorn app.main:app --reload --port 8000
```

### Environment variables (Render / `.env`)
| Variable | Role |
|---|---|
| `JWT_SECRET` | Required in production, ≥32 random chars; forbidden weak defaults rejected at boot. |
| `GROQ_API_KEY` / `OPENAI_API_KEY` / `TAVILY_API_KEY` | Optional external providers; local rule engine fallback when absent. |
| `CDSE_CLIENT_ID` / `CDSE_CLIENT_SECRET` | Mission 1.1-C Sentinel-2 L2A acquisition; public STAC discovery works without them, band acquisition returns `UNAVAILABLE`/503. |
| `DATABASE_URL` | `sqlite:///./terralux.db` demo; managed PostgreSQL/PostGIS for durable operation. |
| `STORAGE_BACKEND` | `local` (default) or `s3`; S3 requires `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` and `boto3`. |
| `ENVIRONMENT` | `development` (default) or `production`; production enforces a strong JWT secret, rejects placeholder CORS with credentials, and enables the HSTS response header. |
| `UPLOAD_DIR` | Leaf/soil photo directory; hard limit 10 MB per file with Pillow validation and EXIF stripping. |

No secret may be committed; production keys are Render secrets (`sync: false` in `render.yaml`).

### Production front-door check (liveness only)
```bash
curl https://terralux-ai.onrender.com/api/health
```
A 200 response reports the running Git revision and serves the SPA root, but it does **not** verify PostgreSQL/PostGIS, S3, CDSE imagery, ONNX inference, external prices or biodiversity registries. Call `/api/system/deployment-readiness` with an authenticated operator token to review those non-secret gate states.

---

## 📑 Key API Endpoints (interactive docs: `/docs` when enabled)

### Core
- `GET /api/health` — public service liveness probe.
- `GET /api/system/deployment-readiness` — authenticated non-secret report: DB connectivity/dialect, local storage probe, Alembic head/chain, frontend build artifact, and external gates labelled `REAL`, `ESTIMATED`, `CONFIGURED` or `UNAVAILABLE`.
- `GET/POST /parcels`, `GET/PUT /parcels/{id}/geometry` — parcels and RFC 7946 GeoJSON geometry (1.1-A).
- `GET /parcels/{id}/recommendation` — Top-3 crops with explanations (`engine_version=rules-v2`).
- `GET /parcels/{id}/soil` — multi-depth soil profile.
- `POST /parcels/{id}/photo` (`photo_type=leaf|soil`), `GET /parcels/{id}/photos`, `DELETE /parcels/{id}/photos`.
- `GET /parcels/{id}/report.pdf`.

### Earth Observation (Mission 1.1)
- `GET /api/eo/status` — spectral engine, STAC discovery and CDSE credential readiness.
- `GET /parcels/{id}/eo/scenes` — public Sentinel-2 L2A STAC discovery.
- `POST /parcels/{id}/eo/acquisitions` — band acquisition (503 until CDSE credentials are configured).
- `GET /parcels/{id}/eo/observations` — persisted scalar indices with provenance.
- `POST /parcels/{id}/eo/compare` — temporal change comparison between valid observations (1.1-E).

### V2 & Innovations
- `POST /backtest/run`, `GET /backtest/report/{run_id}`.
- `POST /chat`, `POST /chat/feedback`.
- `POST /passport/{parcel_id}`, `GET /passport/{parcel_id}/pdf`, `GET /passport/verify/{hash}`.
- `POST /rupture/simulate`, `GET /rupture/geojson` (SIMULATED).
- `POST /federated/round`, `GET /federated/status` (demonstrator simulation).
- `GET /compliance/registre`, `GET /audit/llm`, `GET /system/llm-status`.

### Weather & Crop Health
- `GET /weather/current` (public coordinates; honest `degraded/UNAVAILABLE` when upstream fails).
- `GET /weather/reference`, `/weather/forecast?days=1..16`, `/weather/stage-brief` (owner-scoped).
- `GET /parcels/{id}/diseases` — rule-based climate × crop × stage risk; no treatment dosage.

---

## 📚 Strategic Documents
- [dossier_financement_EIP_BottomUp.md](dossier_financement_EIP_BottomUp.md) — funding dossier (historical French annex).
- [plan_pilote_3mois.md](plan_pilote_3mois.md) — 10-farm pilot plan.
- [TERRALUX_MASTER_ROADMAP.md](TERRALUX_MASTER_ROADMAP.md) — Phase 0 / Phase 1 mission plan.
- [docs/PHASE_0_FINAL_AUDIT.md](docs/PHASE_0_FINAL_AUDIT.md), [docs/PHASE_0_ACCEPTANCE_MATRIX.md](docs/PHASE_0_ACCEPTANCE_MATRIX.md), [docs/TERRALUX_RISK_REGISTER.md](docs/TERRALUX_RISK_REGISTER.md).
