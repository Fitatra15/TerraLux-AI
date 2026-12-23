# TerraLux AI — Mission 0.6: Data Provenance & Traceability Specification

Status: **Audit complete; unified reusable foundation implemented (`app/provenance.py`); API roll-out pending next increment.**

## 1. Audit of Existing Provenance Mechanisms (Zero Duplication)

TerraLux already stores partial provenance across 11 backend modules — Mission 0.6 **standardizes and extends** these fields instead of creating a parallel database table:

| File | Existing Field(s) | Limitation Found |
|---|---|---|
| `app/models.py` | `Observation.source`, `Event.source`/`confidence`, `SoilProfile.source`, `Plant.source`, `CropHistory.source`, `Recommendation.engine_version`, `BacktestRun.engine_version`, `ResiliencePassport.engine_version`/`data_sources`, `LLMAudit.model_version` | Inconsistent vocabularies, missing unified `REAL`/`ESTIMATED`/`SIMULATED`/`UNAVAILABLE` enum |
| `app/weather_service.py` | `data_mode` (`live`, `degraded`), `source`, `horizon_note` | No unified `ProvenanceRecord` envelope |
| `app/economics.py` | `price_reference_date`, price band low/high | Not linked to canonical `ESTIMATED` status |
| `app/restoration_service.py` | `data_mode` (`reference_catalog`), non-certified biomass note | Lacks structured resolution/uncertainty/version envelope |
| `app/leaf_diagnosis.py` / `context_fusion.py` | `model_info`, `data_sources_used`, `limitations` | Already aligned with Mission 0.6 principles |
| `app/passport_generator.py` | `engine_version`, `data_sources`, SHA-256 hash | Needs explicit `ESTIMATED` status in provenance envelope |
| `app/rupture_twin.py` | `owner_user_id`, scenario params | Must always be labeled `SIMULATED` |

## 2. Canonical Provenance Contract (`app/provenance.py`)

- **`DataStatus`**: strictly one of `REAL`, `ESTIMATED`, `SIMULATED`, `UNAVAILABLE`.
- **`ProvenanceRecord`**:
  - `source`: named upstream dataset, API, model, or internal rule engine.
  - `status`: `REAL | ESTIMATED | SIMULATED | UNAVAILABLE`.
  - `acquired_at`: ISO-8601 UTC timestamp when observed/computed.
  - `method`: processing/acquisition method identifier.
  - `resolution`: spatial and/or temporal resolution (e.g., `250 m raster`, `daily up to 16 days`).
  - `geographic_coverage`: applicable region/domain.
  - `uncertainty`: plain-English uncertainty statement.
  - `limitations`: list of explicit caveats/disclaimers.
  - `model_or_method_version`: version string (e.g., `rules-v2`, `cv-pipeline-0.5.0`).
  - `reproducibility`: seed, parameters, commit/config references, or content hash.
- **Backward-compatible mapping**: `map_legacy_data_mode()` translates existing `data_mode` strings (`live` → `REAL`, `reference_catalog`/`rule-engine-local`/`estimate` → `ESTIMATED`, `demo`/`simulated` → `SIMULATED`, `degraded`/`not_deployed` → `UNAVAILABLE`).

## 3. Acceptance Criteria

1. Every major API response domain (weather, climate, soil, leaf CV, disease watch, recommendations, economics, reforestation/biomass, passport, rupture simulation) attaches or maps to a valid `ProvenanceRecord`.
2. Zero `SIMULATED` or `ESTIMATED` output is labeled `REAL`.
3. Missing upstream APIs or undeployed ML models always surface `UNAVAILABLE` (never silent hardcoded numbers).
4. Reproducibility metadata (`engine_version`, `model_version`, `period`, `content_hash`) is preserved without exposing secrets.
5. Existing API consumers remain backward compatible (`data_mode` and `source` preserved alongside optional `provenance`).

## 4. Test Matrix

- Unit tests (`tests/test_provenance_foundation.py`): implemented and passing.
- Integration tests (next Mission 0.6 increment): assert `provenance` block presence and honest `DataStatus` on `/api/weather/current`, `/api/weather/reference`, `/api/parcels/{id}/diseases`, `/api/parcels/{id}/diagnose`, `/api/reforestation/plan`, `/api/passport/{id}`, `/api/rupture/simulate`, and `/api/system/provenance` catalog endpoint.
