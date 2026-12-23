# TerraLux AI — Phase 1 Technical Blueprint

> **Architecture Goal:** Modular international agricultural, environmental, and scientific intelligence platform executing `OBSERVE → UNDERSTAND → PREDICT → DECIDE → EVALUATE → LEARN`.
>
> **Important:** Do **not** start all nine missions simultaneously. Sequence strictly by dependencies below.

## Recommended Execution Order (Dependency-Driven)

```
[Phase 0.4 PG+S3] ──► 1.1 Earth Observation ──► 1.8 Environmental Intelligence
                  ├──► 1.3 Climate Intelligence ──┐
                  ├──► 1.4 Market Intelligence ───┼──► 1.2 Agricultural Intelligence ──► 1.7 Digital Twin
                  └──► 1.5 RAG & Research ────────┘                                           │
[Phase 0.5 ONNX]  ──────────────────────────────► 1.2 (Disease Diagnosis)                     │
[Phase 0.6 Prov.] ──► ALL Phase 1 Modules ──────► 1.6 Multi-Agent Orchestrator ◄──────────────┘
                                                       │
                                                       ▼
                                                  1.9 R&D & Continuous Benchmarks
```

**Wave 1 (lowest risk, can start immediately in parallel with Mission 0.4/0.5):** **1.3 Climate Intelligence**, **1.4 Market Intelligence** (existing online product-price API), **1.5 RAG & Research Intelligence** (document retrieval & citations).  
**Wave 2 (requires PostgreSQL + PostGIS/durable storage from 0.4):** **1.1 Earth Observation Intelligence**, **1.2 Agricultural Intelligence**.  
**Wave 3 (requires Waves 1–2):** **1.6 Multi-Agent Intelligence**, **1.8 Environmental Intelligence**, **1.7 Digital Twin**.  
**Wave 4 (continuous loop across all waves):** **1.9 Research & Development**.

---

## Mission Blueprints

### 1.1 Earth Observation Intelligence
- **Objectives:** Replace point-only parcels with GeoJSON/PostGIS polygons; ingest Sentinel-2 optical (NDVI, NDWI, EVI) and Sentinel-1 radar; cloud masking; temporal change detection.
- **Inputs / Datasets:** Parcel polygon boundaries, Sentinel-2 L2A (SCL cloud mask), Sentinel-1 GRD.
- **External APIs:** Copernicus Data Space Ecosystem (CDSE) STAC/Process API (free quota; verify terms).
- **Internal Components:** `app/eo_ingestion.py`, `app/spectral_indices.py`, background ingestion worker, parcel-polygon DB migration.
- **Dependencies:** **0.4** (PostgreSQL/PostGIS + S3 rasters), **0.6** (`ProvenanceRecord` with scene ID, acquisition timestamp, cloud %, resolution).
- **Scientific Validation:** Cloud-cover threshold checks, atmospheric correction metadata preserved, cross-check against field observations before claiming yield correlations.
- **Security & Infra:** Owner-isolated polygons, cached GeoTIFFs in S3, strict rate limiting & retries.
- **Acceptance Criteria:** Real NDVI/NDWI/EVI time series replacing `PastEventsScreen.jsx` illustrative curve, tagged `REAL` with exact Sentinel scene IDs and cloud percentages.
- **Incremental Sequence:** (1) Polygon CRUD + area calc → (2) CDSE auth + scene search → (3) Cloud-masked NDVI/NDWI → (4) UI temporal chart + change alerts.

### 1.2 Agricultural Intelligence
- **Objectives:** Unified crop identification, soil & crop health scoring, disease diagnosis (Mission 0.5 ONNX), agronomic rules, and contextual recommendations.
- **Inputs / Datasets:** SoilGrids/lab samples, polygons, EO indices, climate series, FAO ECOCROP, crop history, verified leaf photos.
- **External APIs:** ISRIC SoilGrids REST API (with caching), FAO ECOCROP catalog.
- **Internal Components:** Refactor `engine.py` + `soil_intelligence.py` + `leaf_diagnosis.py` behind a clean domain service interface (`rules-v3`).
- **Dependencies:** **0.5** (for live CV diagnosis), **0.6**, **1.1** (EO), **1.3** (climate).
- **Scientific Validation:** Expanded ground-truth dataset (> 100 real parcels), Top-1/Top-3/MRR backtest improvement over `rules-v2` demo baseline.
- **Security & Infra:** Owner-scoped queries; no fabricated soil defaults silently masked as SoilGrids.
- **Acceptance Criteria:** Lab vs SoilGrids vs default clearly tagged; recommendations explain every contributing weight & limit.
- **Incremental Sequence:** (1) Live SoilGrids fetcher with cache & provenance → (2) Align `engine_version` → (3) Integrate Mission 0.5 ONNX predictions → (4) Multi-season rotation planner.

### 1.3 Climate Intelligence
- **Objectives:** Historical climate trends, 1–16 day Open-Meteo forecasts, agricultural climate indices (GDD, dry spells, ET0 water balance), cyclone/frost/drought alerts with explicit uncertainty bands.
- **Inputs / Datasets:** Open-Meteo forecast/archive, NASA POWER daily, NOAA IBTrACS tracks.
- **External APIs:** Open-Meteo (CC BY 4.0), NASA POWER (public domain), NOAA IBTrACS.
- **Internal Components:** Extend `app/weather_service.py` with retry/backoff, persistent caching, and anomaly calculators.
- **Dependencies:** **0.6** (can start **immediately** without waiting for 0.5 or PG).
- **Scientific Validation:** Never extrapolate deterministic weather beyond 16 days; compare anomaly z-scores against documented rolling baselines.
- **Security & Infra:** Timeout & graceful `UNAVAILABLE` degradation; no SSRF via user coordinates.
- **Acceptance Criteria:** GDD, water balance, and seasonal anomaly API endpoints with `REAL` / `ESTIMATED` / `UNAVAILABLE` provenance.
- **Incremental Sequence:** (1) Persistent weather cache + retry → (2) ET0 water balance & GDD → (3) Seasonal anomaly & alert engine → (4) UI climate panel.

### 1.4 Market Intelligence
- **Objectives:** Connect the **existing online product-price API** to crop, production, and margin decisions; compare expected gross value vs. input costs; preserve exact market source and acquisition timestamps.
- **Inputs / Datasets:** Online product-price API feed, crop yield ranges, FX rates, user parcel area, input cost profiles.
- **External APIs:** Existing online product-price API (to be configured via env secret), optional official benchmarks (Statec/ASTA, INSTAT/DRAE, FAO GIEWS), FX feed.
- **Internal Components:** `app/market_service.py` feeding `app/economics.py` with fallback strictly marked `ESTIMATED` (static catalog) vs. `REAL` (live API quote).
- **Dependencies:** **0.6** (can start **immediately** once online product-price API endpoint/credentials are confirmed).
- **Scientific Validation:** Always show currency, unit, timestamp, source URL/name, low/high band, and exclusion of taxes/transport.
- **Security & Infra:** API key in env secrets only; cache responses; zero hardcoded secrets; remove `db.query(Parcel).first()` internal fallback in `economics.py`.
- **Acceptance Criteria:** Live price retrieval with `REAL` provenance + acquisition timestamp, falling back cleanly to `ESTIMATED` catalog when API is offline.
- **Incremental Sequence:** (1) Adapter & contract for existing product-price API → (2) FX refresh → (3) Connect to `economics.py` margin simulator → (4) UI price history + provenance badge.

### 1.5 RAG & Research Intelligence
- **Objectives:** Retrieval-augmented answers grounded in verified scientific documents, official extension guides (ASTA/DRAE/FAO), and optional real-time web search (Tavily) with explicit citations separating retrieved facts from generated interpretation.
- **Inputs / Datasets:** Verified English PDF/Markdown agronomic guides, `data/knowledge_base.json`, live web search results (when configured).
- **External APIs:** Tavily Search API (optional), configured LLM provider (Groq/OpenAI/Ollama).
- **Internal Components:** `app/rag_index.py` (hybrid BM25/embeddings), citation verifier, strict separation `{facts[], sources[], interpretation}`.
- **Dependencies:** **0.6** (can start **immediately**).
- **Scientific Validation:** Zero hallucinated citations; measure grounding score > 95% on English benchmark; strict English-only output.
- **Security & Infra:** Guardrails for pesticides/medical/off-topic preserved; PII stripped before external LLM calls.
- **Acceptance Criteria:** Every RAG answer lists verifiable citations, dates, and `ESTIMATED` / `REAL` status per source.
- **Incremental Sequence:** (1) Clean `knowledge_base.json` English index → (2) Hybrid retrieval with chunk IDs → (3) Live Tavily integration without fake fallback → (4) Grounded citation eval suite.

### 1.6 Multi-Agent Intelligence
- **Objectives:** Central orchestrator delegating to specialized agents (Earth Observation, Soil/Agronomy, Climate, Market, Vision, RAG, Environmental) exchanging typed `ProvenanceRecord` payloads with tool permissions, tracing, failure handling, and human oversight.
- **Inputs / Datasets:** Typed tool outputs from Waves 1–2, `ChatSession`, `LLMAudit`.
- **External APIs:** Configured LLM endpoint (with strict local fallback).
- **Internal Components:** `app/orchestrator.py`, `app/agents/*`, role-scoped tool ACLs, step-trace recorder.
- **Dependencies:** **0.5**, **0.6**, **1.1–1.5**.
- **Scientific Validation:** Orchestrator refuses unsupported conclusions when any required sub-agent returns `UNAVAILABLE`.
- **Security & Infra:** Every tool enforces `user_id` ownership; prompt-injection isolation between web content and tool execution; full audit log.
- **Acceptance Criteria:** End-to-end traced multi-agent run across at least 3 specialized agents with zero cross-user leakage and full provenance chain.
- **Incremental Sequence:** (1) Shared agent message schema + ACL → (2) Orchestrator routing + trace log → (3) Human-in-the-loop confirmation flags → (4) Regression eval suite.

### 1.7 Digital Twin
- **Objectives:** Living parcel/crop/farm simulation supporting realistic assumptions, time-based evolution, scenario comparisons (drought, cyclone, crop swap, input price shock), calibration, and explicit uncertainty.
- **Inputs / Datasets:** Parcel geometry, soil profile, climate series, EO history, crop params, economic inputs.
- **External APIs:** Consumes Waves 1–2 internal APIs.
- **Internal Components:** Evolve `app/rupture_twin.py` into `app/digital_twin/` with immutable scenario snapshots, assumption manifests, and sensitivity bands.
- **Dependencies:** **0.4**, **0.6**, **1.1–1.4**.
- **Scientific Validation:** Backtest simulated trajectories against real seasonal logs; always label outputs `SIMULATED`.
- **Security & Infra:** Strict owner isolation on saved scenarios and GeoJSON exports.
- **Acceptance Criteria:** Side-by-side scenario comparison API + React screen showing explicit assumptions, uncertainty ranges, and `SIMULATED` provenance badge.
- **Incremental Sequence:** (1) Scenario schema & assumption manifest → (2) Time-stepped water/growth balance → (3) Economic/shock sensitivity → (4) Frontend comparator UI.

### 1.8 Environmental Intelligence
- **Objectives:** Track forests, water resources, biodiversity, ecological restoration, and land-use change over time using real EO layers and verified species catalogs.
- **Inputs / Datasets:** Sentinel-1/2 land-cover change, DEM/slope, watercourse vectors, ecological species lists (CITES/invasive checks).
- **External APIs:** CDSE, ESA WorldCover / open biodiversity registries.
- **Internal Components:** Extend `app/restoration_service.py` with temporal tracking and non-certified carbon/biomass disclaimers.
- **Dependencies:** **0.4**, **0.6**, **1.1**, **1.3**.
- **Scientific Validation:** Never issue carbon credits or claims without third-party standard (VCS/Plan Vivo/REDD+).
- **Security & Infra:** Respect protected-area and land-tenure disclaimers; owner-scoped restoration plans.
- **Acceptance Criteria:** Temporal land-cover monitoring + multi-use restoration tracking with `REAL` (EO) vs `ESTIMATED` (biomass) provenance separated.
- **Incremental Sequence:** (1) Land-cover baseline → (2) Forest/riparian change alerts → (3) Biodiversity/species screening → (4) Transparent monitoring dossier.

### 1.9 Research & Development
- **Objectives:** Proprietary models and methods, reproducible experiment tracking, benchmarks, evaluation datasets, scientific validation, and technical documentation/publications.
- **Inputs / Datasets:** Field pilot ground-truth, anonymized consented observations, versioned dataset manifests.
- **External APIs:** GPU training environment (Colab/workstation/EU cloud).
- **Internal Components:** `experiments/` registry, `backtest.py` extensions, model cards, automated benchmark CI.
- **Dependencies:** **0.5**, **0.6**, and feeds continuously from **1.1–1.8**.
- **Scientific Validation:** Strict train/val/test separation, anti-leakage audits, confidence calibration, per-class metrics, ablation logs.
- **Security & Infra:** Anonymization/GDPR compliance for any farmer-contributed pilot data; zero raw PII in datasets.
- **Acceptance Criteria:** Every model release includes reproducible script, dataset hash/license, held-out metrics, confusion matrix, and model card.
- **Incremental Sequence:** (1) Experiment metadata template → (2) Mission 0.5 CV model card & benchmark → (3) Recommendation engine v3 field evaluation → (4) Pilot feedback loop.
