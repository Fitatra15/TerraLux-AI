# TerraLux AI — Methodological Note (Phase 4)

Internal version `rules-v2`. This document describes exactly what each module computes, which data sources are used, and the associated confidence limits. It does **not** constitute an external certification.

## 1. General Trust Principles

1. **Real data when available**: Open-Meteo weather, NASA POWER climate reference, ISRIC SoilGrids soils, FAO ECOCROP crops, NOAA IBTrACS cyclone tracks.
2. **Transparent rules**: scores and bands are explicit combinations of variables (soil, slope, elevation, rainfall, temperature, crop risk). No opaque AI model produces a final decision.
3. **Uncertainty labels**: estimates carry `data_mode` (`live`, `reference_catalog`, `rule-engine-local`, `estimate`) and an explicit source.
4. **No external certification**: grades, margins, and carbon balances are internal estimates. They do not replace an agronomic diagnosis, insurance underwriting, a bank credit assessment, or a carbon registry.

## 2. Weather and Climate (User Constraint)

| Data | Source | Window used | Displayed limit |
|---|---|---|---|
| Real-time | Open-Meteo (public API, CC BY 4.0) | Current days | Local observation/model, not a deterministic forecast beyond 16 days |
| Forecast | Open-Meteo forecast | **1 to 16 days maximum** | Beyond 16 days: crop-stage scenarios only, never deterministic weather |
| Climate reference | NASA POWER | **Rolling last 12 months** (D-4 margin) | Not an old multi-decade average used as a decision; serves as a comparison reference |
| Recent environment | Open-Meteo short history | Last 14 days | Short-term trend, not a full season |

Crop stages covered (3 to 38 months and beyond): establishment, vegetative, flowering, production/harvest, dormancy. Each sheet lists acceptable temperature/rainfall windows and conditional risks.

## 3. Soils and Recommendations

- Soil: SoilGrids (pH, texture, clay, organic matter) combined with slope, elevation, and geolocation.
- Recommendation score: weighted sum of climatic compatibility, soil compatibility, local risk resistance, and socio-economic suitability. Weights are explicit in code (`app/engine.py`); the score is a trial priority, not a guaranteed yield.
- Displayed yields: reference ranges per crop; never a harvest promise.

## 4. Disease Risks

- Rule engine (`app/weather_service.py`): crop family × recent humidity/rainfall × temperature × growth stage.
- Output: risk level (`Low / Moderate / High`), justification, source (`rule-based weather crop watch`), and required field observation (leaves, soil).
- This module is **not a certified phytosanitary diagnosis**: confirm with an ASTA (LU) or DRAE (MG) technician before any treatment. Pesticide dosages are never provided by the assistant.

## 5. Leaf and Soil Photos

- Collection and geolocation (`photo_type=leaf|soil`, caption, GPS, 10 MB upload cap, Pillow validation, server-side re-encoding with EXIF metadata stripped).
- Current use: parcel memory, visual comparison, discussion support.
- Fine-grained leaf anatomy and soil texture analysis remain to be strengthened (dedicated vision model in Mission 0.5 or human expert); no certainty of pathogen species identification is claimed.

## 6. Economics and Markets

- Prices and costs: indicative 2025–2026 references per crop and country, with **low/high range** and reference date.
- EUR/MGA conversion: indicative rate `EUR_TO_MGA = 5000` in `app/economics.py`, to be updated before any real financial use.
- Margin is a planning simulation: it excludes taxes, insurance, transport, market quality grade, and FX volatility.
- Without a Tavily key, no real-time market price is claimed.

## 7. Reforestation and Biomass

- Multi-use catalog by ecozone (`app/restoration_service.py`): timber, food, medicinal, fodder, windbreak, soil/water protection.
- Biomass: indicative average `t CO₂/ha/yr` × estimated wooded area. **Not certified**: any carbon credit requires a recognized standard (VCS, Plan Vivo, REDD+) and third-party verification.

## 8. AI Assistant

- Without an external key: `rule-engine-local`, strictly English answers generated from parcel tools, no outbound network LLM call.
- With a Groq/OpenAI-compatible key: external model constrained by the same strict scope rules (agronomy only, English output).
- Systematic refusals: pesticide dosages, human/veterinary medicine, off-topic subjects, guaranteed yield promises.
- Every assistant response is logged in `llm_audit` (model, timestamp, session).

## 9. Tests and Quality

- `pytest` suite: isolated temporary SQLite database and temporary upload/report directories; offline execution (no live external calls). Consolidation run: 181 collected cases, 179 passed, 2 skipped (legacy `terralux.db` migration-verification fixture absent on a fresh machine).
- Latest committed local backtest (`reports/last_run.json`, `rules-v2`, n=21 matched rows): Top-1 14.3 %, Top-3 47.6 %, MRR 0.286; **below the 70 % Top-3 pilot threshold, not pilot-ready**. Previously quoted figures (Top-1 20.8 %, Top-3 91.7 %, MRR 0.535, n=24) are not reproduced by any committed report artifact and must not be cited as current results. This is **not** a production statistical validation.
- Before production: larger real-world dataset, expert calibration, legal review, and security hardening.

## 10. Public Data Sources Used

- Open-Meteo — forecasts and observations (CC BY 4.0).
- NASA POWER — agrometeorology and climate reference (public domain).
- ISRIC SoilGrids — soil properties (CC BY 4.0).
- FAO ECOCROP — crop ecological criteria.
- NOAA IBTrACS — cyclone tracks (public domain).
- Indicative local references: Statec/ASTA (LU), INSTAT/DRAE (MG), to be verified with official services.
