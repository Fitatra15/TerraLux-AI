# TerraLux-AI Professor Demonstration Checklist (Phase 6)

Audience: university professor and scientific article co-author. This checklist can be
followed without developer assistance. Every scientific number on screen carries one of
four status labels:

- **REAL** — observed or fetched from a named provider on the record (e.g. NASA POWER
  growing-degree days, soil water balance computed from observed climate series).
- **ESTIMATED** — rule, catalog, or internal model output (e.g. ISRIC/SoilGrids-class
  soil property estimate, FAO ECOCROP suitability, economics estimate).
- **SIMULATED** — digital twin scenario (e.g. drought or baseline growth projection);
  never a measured crop yield.
- **UNAVAILABLE** — required provider/credential/raster missing; the UI shows the
  degraded reason instead of fabricated data.

## 0. Preconditions and what is deliberately not claimed

- Public URL: `https://terralux-ai.onrender.com/` (Render free tier; cold start can take
  ~30–60 s on first visit).
- No shared demonstration password is issued. Registration is local to the account and
  every parcel record belongs to its owner; a second account cannot read it.
- Production persistence on the free plan uses ephemeral SQLite (`terralux.db`); records
  created during a live demo may not survive a Render redeploy/restart. This is a
  hosting-tier limitation, documented in the audit (`docs/PHASE1_ACCEPTANCE_AUDIT.md`).
- Blocked external services (honest UNAVAILABLE states):
  - CDSE / Sentinel-2 live raster feed — no credentials configured; EO observation list
    returns an empty, labelled result, not a fabricated image.
  - Local ONNX leaf-disease model — file not packaged; disease panel falls back to a
    rule/UNAVAILABLE note.
  - Market price history endpoint requires an authenticated, enabled pricing source;
    unauthenticated responses are 401 by design and are never shown as live prices.
  - Open-Meteo / other providers may be unreachable from Render egress; the weather card
    then shows a degraded `UNAVAILABLE` note with fetch time and source.

## 1. Scenario A — Public scientific homepage (no login)

| # | Action | Expected evidence (VERIFIED pattern) |
|---|--------|----------------------------------------|
| A1 | Open `/login` (root redirects here) | Cinematic automatic film sequence starts; **no play/pause/next/previous/speed controls**; status chip shows automatic sequence with beat count. |
| A2 | Watch one automatic cycle | Seven-stage beats: Earth approach → geographic parcel context → climate → soil → crops → growth → harvest; sequence advances by itself. |
| A3 | Scroll below the film | Six-step pipeline: **Observe → Understand → Predict → Decide → Evaluate → Learn**; four domain cards (Earth Observation, Environmental, Agricultural, Scientific & Market Intelligence); provenance legend with all four labels. |
| A4 | Open **Sign in** from the corner dock or section CTA | Compact panel offers Sign in / Register; film remains visible behind; panel closes without leaving the page. |
| A5 | Open public links: About, Guides, Privacy, Terms | Static explanatory pages render; scientific claims carry source/provenance notes. |
| A6 | Mobile viewport (≤ 390 px) or narrow window | Film and science section stack vertically; sidebar hidden behind the menu button; no horizontal overflow. |
| A7 | Browser without WebGL | Film area shows the labelled fallback canvas/message; science section, links and auth dock remain usable; no blank white page. |

## 2. Scenario B — Authenticated parcel analysis workflow

Prerequisite: click **Register**, create an account with a valid email format and a
password (minimum strength enforced server-side). The account and its parcels are private.

| # | Action | Expected evidence | Status expected |
|---|--------|-------------------|-----------------|
| B1 | Sign in | Redirect to portfolio; token session persists on refresh until logout. | 200 session |
| B2 | **New parcel**, e.g. name `Demo Plot Diana`, coords lat `-12.2794`, lng `49.2914`, area `3.5 ha`, country Madagascar | Saved record appears in portfolio; creation button shows `Saving parcel record…`, no fake "analysing satellite" message. | Created record |
| B3 | Open parcel → Soil profile | WRB class, richness label and property list; badge **ESTIMATED** with source/method/limitations. | ESTIMATED |
| B4 | Recommendations | Top-3 crop list with suitability scores and engine version; badge **ESTIMATED** (FAO ECOCROP/catalog rule, not a certified yield). | ESTIMATED, top 3 |
| B5 | Economics panel | Cost/rent/output indicators with units; badge **ESTIMATED**; no currency guarantee. | ESTIMATED |
| B6 | Climate cards: GDD and water balance | Real observed-series computation from NASA POWER-style provider; badge **REAL** with days observed and units (°C·day, mm). | REAL |
| B7 | Weather card | Either live values labelled REAL with fetched_at, or a degraded UNAVAILABLE note naming the unavailable provider. | REAL / UNAVAILABLE |
| B8 | Science explorer (`/science`) | Supporting knowledge entries with source, retrieval method and date; no unsupported citation. | REAL / ESTIMATED |
| B9 | Digital twin panel → run **Baseline** and **Drought** scenarios | Scenario list stores both; timeline stages advance; yield figures labelled **SIMULATED** with assumptions list and seed. | SIMULATED |
| B10 | Return to portfolio | Same parcel and saved scenarios listed; switching to a second account shows none of these records. | Persisted, private |
| B11 | EO observations panel | Empty/UNAVAILABLE state with explanation when no CDSE raster is configured; no placeholder satellite image. | UNAVAILABLE |

## 3. Reproducible local command checks (operator only)

- Backend tests: `python -m pytest -q` (expects the recorded pass count in the Phase 7 report).
- Frontend tests: `cd frontend && npx vitest run`.
- Production build: `cd frontend && npm run build`; compare emitted chunk sizes with the
  Phase 6 baseline below.
- Health: `GET /api/health` returns `200` with the deployed revision SHA.

### Build budget baseline after Phase 6 code splitting

| Bundle | Minified | Gzip | Loaded when |
|--------|---------:|-----:|-------------|
| `index-*.js` public shell | ~80 kB | ~22 kB | First visit |
| `vendor-*.js` | ~282 kB | ~94 kB | First visit |
| `CinematicFilm-*.js` | ~61 kB | ~22 kB | `/login` after shell |
| `three-*.js` | ~784 kB | ~200 kB | Only when a 3D/WebGL scene activates |
| `charts-*.js` | ~376 kB | ~110 kB | Chart-bearing protected routes |
| `map-*.js` | ~155 kB | ~45 kB | `/map` route |
| Per-page chunks (portfolio, detail, dashboard, science, etc.) | 8–100 kB | 3–25 kB | Respective route only |

The `three` chunk remains the largest file because it carries the WebGL engine; it never
loads into the public initial bundle and it is replaced by the fallback path when WebGL
is unavailable.

## 4. Acceptance matrix for the reviewer

- [ ] Homepage loads without uncaught console errors on desktop Chromium.
- [ ] Same flow at an Android-sized viewport (360–414 px) without horizontal overflow.
- [ ] No-WebGL fallback renders the science section and authentication entry.
- [ ] Registration → login → parcel create → soil/reco/econ → GDD/water → twin scenarios completes.
- [ ] Every scientific panel shows a REAL / ESTIMATED / SIMULATED / UNAVAILABLE badge.
- [ ] No playback controls exist on the automatic film.
- [ ] No certification, bank-subsidy, or live-market-price claims appear.
- [ ] Logout clears the session; protected routes redirect to `/login`.
