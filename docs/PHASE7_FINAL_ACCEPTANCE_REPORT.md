# TerraLux-AI — Final Acceptance Report (Phase 7)

Date: 2026-12-28 (UTC+3). Scope: the seven-phase completion directive on the existing
repository `https://github.com/Fitatra15/TerraLux-AI.git`. No separate application,
mockup, force push, history rewrite, or destructive database operation was performed.

## 1. Release identifiers

| Item | Value |
|------|-------|
| Application code HEAD (behavioral revision to compare against Render) | `037f40b5a27b0293b5e41e7cb1891421eeb9ee64` |
| Documentation commits | Follow `git log --oneline 4236921..HEAD` after the push; they add reports/checklists/evidence only |
| Parent baseline | `42369212a2d44e4c207d7a44e0498fb3d95dc7f5` |
| Production URL | `https://terralux-ai.onrender.com/` |
| Production deployed revision (measured from `/api/health`) | `42369212a2d44e4c207d7a44e0498fb3d95dc7f5` |
| Render service | `terralux-ai`, free plan, frankfurt, health check `/api/health`; `GET /api/health` → HTTP 200 |
| Commit series (fast-forward, linear) | `4e70167` → `ab777f9` → `74ac64b` → `ef9799e` → `686f2d6` → `99f085a` → `037f40b` |

**Deployment status (NOT VERIFIED / blocked):** all seven commits exist locally on
`main`, but `git push origin main` fails in this environment (`fatal: could not read
Username for 'https://github.com'`; the supplied `GITHUB_TOKEN` previously returned
HTTP 401 on `api.github.com/user`). Render builds from GitHub, so the deployed site
remains at baseline `4236921`. No force push or history rewrite was used. The remaining
operator step is one valid repository-credential push followed by Render's automatic
build; the Dockerfile and `render.yaml` are unchanged.

## 2. Automated test results

### Backend (`python -m pytest -q`, Python 3.12.11, repo venv)

- **301 passed, 2 skipped** in 272.36 s (baseline was also 301 passed / 2 skipped; no
  regressions). Skips are pre-existing environment-dependent tests.
- `pip check`: no broken requirements (75 packages).
- Production build path: `Dockerfile` two-stage (node:20-slim builds `frontend/dist`;
  python:3.10-slim runtime); local `npm run build` succeeds and is served by uvicorn.

### Frontend (`npx vitest run`, Node 22.24.0)

- **13 test files, 54 tests passed** (baseline: 12 files / 48 tests). Added coverage:
  film caption/controls (Phase 2), provenance/passport honesty (Phases 1/4), and the
  application error boundary (Phase 6, 3 tests).
- Production `npm run build`: success. Public entry code-split result:

| Bundle | Minified | Gzip | Loaded |
|--------|---------:|-----:|--------|
| `index-*.js` | 80.24 kB | 22.32 kB | First public shell |
| `vendor-*.js` | 281.61 kB | 93.66 kB | First public shell |
| `CinematicFilm-*.js` | 60.73 kB | 22.09 kB | `/login` after shell |
| `three-*.js` | 784.37 kB | 200.09 kB | Only when a WebGL scene activates |
| `charts-*.js` | 375.54 kB | 109.52 kB | Chart-bearing protected routes |
| `map-*.js` | 155.19 kB | 45.33 kB | `/map` route |
| Per-page chunks | 8–100 kB | 3–25 kB | Respective route only |

The initial public shell dropped from a single ~1,194 kB / 352 kB-gzip entry to
index+vendor ≈ 362 kB minified / 116 kB gzip before optional feature chunks. The
`three` chunk remains large by nature (WebGL engine) and never enters the initial route;
the warning in the build log reflects that one lazy chunk, not the entry bundle.

### Dependency / security checks

- Backend: `pip check` clean; no lockfile vulnerability scanner available offline.
- Frontend official-registry `npm audit --omit=dev`: **3 findings (2 moderate, 1 high)**.
  Moderate: axios `allowAbsoluteUrls` redirect advisory (app sends relative `/api`
  URLs; not triggered). High/moderate: `react-router@6` advisories (open-redirect
  normalization edge cases, ReDoS in `matchPath`); the only remediation offered by npm
  is `react-router-dom@7`, a breaking major upgrade deliberately not applied under the
  non-destructive completion rule. Residual risk must be revisited in a planned
  dependency migration.
- Auth: registration and login use hashed passwords (bcrypt via passlib) and JWT bearer
  sessions; protected API and route guards verified (Section 4).

## 3. Scientific integrity (Phase 4)

- Status taxonomy enforced on outputs: **REAL** (observed/fetched), **ESTIMATED**
  (rule/catalog/internal model), **SIMULATED** (digital-twin scenarios), **UNAVAILABLE**
  (provider/credential/raster missing).
- `ProvenanceBadge` renders source, acquired_at/fetched_at, method, geographic coverage,
  resolution, uncertainty/confidence, model/method version and limitations.
- Wired into: soil profile (ESTIMATED), recommendations top-3 (ESTIMATED, engine
  version), economics (ESTIMATED), GDD / water balance (REAL), environmental panel
  acquisition quality, digital-twin assumptions and seed (SIMULATED), degraded weather
  card (UNAVAILABLE with reason and fetch time).
- No fabricated satellite raster, no simulated yield labelled as measured, no live
  market-price claim, and no certification/bank-subsidy wording. Compliance test
  `tests/test_phase5_polish.py` forbids the removed certification strings.

## 4. Browser and end-to-end evidence

### Local build (`http://127.0.0.1:8000`, latest build `037f40b`)

- Desktop Chromium-class browser: `/login` renders film testid, auth dock, 6-step
  pipeline nodes, 4 domain cards, and all four provenance badges; **0 failed network
  requests over 17 calls; console messages empty**.
- Route guards without a token: `/dashboard`, `/science`, `/parcel/{id}` all redirect
  to `/login`; console empty.
- Authenticated API workflow (throwaway account; data private to that account):
  register 201 → login 200 → `/me` 200 → parcel create 201
  (`10aeed77-f96f-4567-a147-f13b4dfad1fe`, 3.5 ha, Madagascar) →
  soil 200 ESTIMATED → recommendation 200 top-3=3 ESTIMATED → economics 200 ESTIMATED →
  GDD 200 REAL → water balance 200 REAL → diseases list → events list →
  twin baseline/drought scenario created (yield 1.9 t/ha labelled SIMULATED; detail 200
  with 11 assumptions) → twin list count 1 → EO observations count 0 (no CDSE
  credentials; honest empty state) → reforestation species 6.
- No-WebGL browser mode in this host: fallback path renders the labelled film stage;
  film chip reports "Automatic sequence enabled · 10 beats · no playback controls".
  There are no play/pause/next/previous/speed/manual-scene controls (test-enforced).

### Production (`https://terralux-ai.onrender.com`, revision `4236921`)

- `/`, `/login`, `/about`, `/privacy`, `/terms` → HTTP 200; `/api/health` 200 with
  baseline revision; `/api/journey/film` 200 with 10 scenes, `auto_presentation: true`,
  `visitor_controls: false`; browser console empty; 0 failed requests over 77 calls.
- Production weather endpoint currently returns `data_mode: degraded`,
  status `UNAVAILABLE` with a timestamp — the honest degraded path when Render egress
  cannot reach Open-Meteo.
- Because production is the baseline commit, the Phase 2 science section, Phase 3
  visual upgrades, Phase 4 provenance badges and Phase 5/6 reliability code are **not
  visible on the deployed site yet**; they are verified only against the local build.
  Evidence screenshots: `docs/evidence/phase6_desktop_hero.png`,
  `phase6_desktop_science.png`, `phase7_production_hero.png`.

### Verdict by claim

**VERIFIED**

- Backend suite 301 passed / 2 skipped; frontend suite 54 passed / 13 files; production
  frontend build succeeds.
- Public film API automatic (10 beats, no visitor controls); public `/login` shell,
  auth dock, six-step pipeline and four-domain section on the local build.
- Auth guards redirect unauthenticated protected routes to `/login`; authenticated
  parcel, soil, recommendation, economics, GDD, water, disease, event and twin-scenario
  API flows return 200 with correct status labels.
- Provenance labels and source/method/limitation fields present in scientific panels;
  compliance strings removed (unit tests green).
- Linear fast-forward local history; no force push/rewrite; no destructive DB operation.
- Application error boundary with English recovery UI and tests.
- Code-split production build with documented bundle sizes; local desktop browser
  console clean and zero failed requests.

**PARTIALLY VERIFIED**

- Production deployment: site is live and healthy at baseline, but the seven
  completion commits are not deployed because Git credentials are invalid in this
  environment; Render auto-build must be triggered after a valid push.
- 3D visual quality: Three.js scenes improved (instanced crop canopies, weather
  curtain/mist, harvest stubble/dust, growth smoothing, textured soil, lightweight
  mobile profile) and unit-tested; true WebGL rendering could not be screenshot in this
  host (WebGL unavailable), so photoreal quality on a GPU device remains PARTIAL.
- Responsive design: breakpoints and mobile lightweight profile implemented; the host
  browser tool could not emulate a 360–414 px viewport (CDP device-metrics override
  rejected), so narrow-layout visual evidence is PARTIAL.
- Persistence: SQLite writes verified locally; on the free Render tier the database and
  upload directory are ephemeral (no persistent disk), so production record durability
  is PARTIAL pending a managed Postgres/object-storage configuration.

**NOT VERIFIED / BLOCKED**

- Deployment of completion commits to Render and equality between production SHA and
  `037f40b` (credential blocker; see Section 1).
- Sentinel-2 / CDSE live raster acquisition (no credentials configured); EO list
  remains empty by design rather than fabricated.
- ONNX leaf-disease diagnosis model (model file not packaged); relevant panel uses the
  honest degraded path.
- Live market price feed (unauthenticated `/market/prices` 401 by design; no provider
  key configured); economics figures remain ESTIMATED.
- External live climate providers from Render egress (observed `UNAVAILABLE` for
  Open-Meteo during this audit); local runtime can reach them and labels REAL.
- Resolved frontend dependency CVEs (react-router 6.x advisories require a breaking v7
  migration not performed here).

## 5. Main working features

1. Public cinematic homepage on `/login`: automatic seven-stage film, discreet auth
   dock, science section (pipeline + four intelligence domains + provenance legend).
2. Registration / login with hashed credentials and JWT session; protected routes.
3. Parcel portfolio: create/list/select parcels with honest internal score bands;
   loading and empty states; restoration/global-map/events navigation entries.
4. Parcel analysis: soil ESTIMATED profile, top-3 crop recommendations ESTIMATED,
   economics ESTIMATED, GDD and water balance REAL, disease/event lists.
5. Science explorer with catalogued sources and provenance; FAO ECOCROP species list.
6. Agricultural digital twin: baseline/drought scenarios with SIMULATED timeline,
   assumptions, seed and provenance.
7. Restoration plan and species catalog; environmental indicators; resilience passport
   screen rewritten to remove unsupported certification claims.
8. Reliability: route-level code splitting, vendor/chunk split, error boundary,
   degraded-provider handling, English-only UI.

## 6. Remaining limitations and external dependencies

- Hosting: Render free tier sleeps/cold-starts (~30–60 s) and has ephemeral disk;
  production persistence requires managed Postgres (`DATABASE_URL` supported by
  `app/db.py`) and an object-storage backend (`S3CompatibleStorageBackend` exists but
  is inactive).
- External data: NASA POWER / Open-Meteo / ISRIC SoilGrids / FAO ECOCROP / NOAA
  IBTrACS / CDSE Sentinel-2 / Tavily; availability depends on network egress and keys.
- Models: recommendation engine and economics are rule/catalog estimates; twin yields
  are simulations; no local ONNX crop-disease model; no measured yield trial data.
- Security debt: react-router 6 advisory remediation deferred pending a v7 migration;
  audit tooling mirror restrictions were bypassed with the official registry.
- Known non-blocking backend notes: routers are mounted at both root and `/api`; the
  chat-agent fallback selects the first parcel when `user_id` is absent (defense note
  recorded in the Phase 1 audit).

## 7. Professor demonstration instructions

Full checklist: `docs/DEMO_CHECKLIST.md`. Short path:

1. Open the production URL (after the operator push, the new UI appears); wait for the
   health-cold start; `/login` shows the automatic film; scroll to the six-step
   Observe→Understand→Predict→Decide→Evaluate→Learn section and four domain cards.
2. Register a private account (no shared demo credentials are issued); Sign in.
3. Create a parcel with documented coordinates (e.g. lat `-12.2794`, lng `49.2914`,
   area 3.5 ha, Madagascar); open it and read the ESTIMATED soil, ESTIMATED top-3
   recommendation, ESTIMATED economics, and REAL GDD/water cards, including the badge
   source and limitations text.
4. Open Science Explorer for supporting sources; open the digital twin and run Baseline
   and Drought scenarios; the yield figures carry SIMULATED labels and assumption lists.
5. Observe honest empty/degraded states: EO observations without CDSE credentials,
   weather card when the provider is unreachable, and market data when no pricing source
   is configured.
6. Confirm there are no film playback controls, no certification seals, and that
   logout clears the session and protected routes redirect to `/login`.

## 8. Operator actions required to finish the production release

1. Configure a valid GitHub credential (PAT with `repo` scope) in the deployment
   environment and run `git push origin main` (fast-forward; current branch is already
   ahead of the remote by the seven linear commits).
2. Allow Render's build to finish; compare `GET /api/health` revision against the
   application code HEAD `037f40b5a27b0293b5e41e7cb1891421eeb9ee64`; the latest
   documentation commit carries only this report and checklist files.
3. Re-run the browser matrix from `docs/DEMO_CHECKLIST.md` on the deployed URL,
   including a real WebGL GPU device and a mobile viewport.
4. In a planned follow-up: migrate `react-router-dom` to v7, provision persistent
   Postgres/object storage, add CDSE and pricing credentials if policy permits, and
   package the ONNX disease model.
