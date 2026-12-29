# Dashboard Crash Fix Report

## Deployment

- GitHub commit: `72e228680ee044c40e2b1636b86c65e1cf8e8e9f`
- Render `/api/health` revision: `72e228680ee044c40e2b1636b86c65e1cf8e8e9f`
- Production URL: `https://terralux-ai.onrender.com/`

## Root cause

Two lifecycle problems were present on the Dashboard route:

1. `ParcelPortfolio.jsx` rendered `<BookOpen />` without importing it from `lucide-react`. This produced an unhandled `ReferenceError: BookOpen is not defined` during lazy route/portfolio rendering and could interrupt React's commit/cleanup phase.
2. The Dashboard/Three.js effects were not fully unmount-safe: asynchronous Three.js and OrbitControls initialization could continue after navigation away, renderer disposal lacked an idempotent `__disposed` guard, cleanup mixed renderer-owned DOM removal with React-owned cleanup, stale async callbacks could call `setState`, and the globe scene previously rebuilt when the parcel list length changed. Leaflet itself remains React/Leaflet owned; the Dashboard effect now guards async data updates after unmount.

## Code correction

- Added the missing `BookOpen` icon import.
- Added an `alive` guard to the Dashboard fetch effect so stats, summary, zones and loading state cannot update after unmount.
- Reworked `EarthGlobePanel` initialization with:
  - a cancelled flag checked before the OrbitControls dynamic import and after resolution;
  - an idempotent renderer cleanup guarded by `renderer.__disposed`;
  - ResizeObserver disconnect, animation-frame cancellation, click-listener removal, controls disposal and renderer disposal;
  - parent-node-guarded canvas removal owned by the renderer cleanup;
  - stale marker-group invalidation after disposal;
  - scene creation independent of parcel-list length; parcel markers update without rebuilding the renderer;
  - cancelled async recommendation/detail callbacks.
- Applied the same idempotent `__disposed` cleanup guard to `CropTwin3DPanel` and `UniverseScene`; duplicate manual canvas removal in those cleanups was removed.

## Regression coverage

New automated coverage:

- `frontend/src/pages/__tests__/Dashboard.test.jsx` (6 tests)
  - initial Dashboard mount and zero-parcel state;
  - multiple regions/parcels and Leaflet markers/circles/popups;
  - React StrictMode double effect;
  - async fetch resolution after unmount;
  - five mount/unmount cycles;
  - repeated navigation between Dashboard and another route.
- `frontend/src/three/__tests__/EarthGlobePanel.test.jsx` (6 tests)
  - WebGL unavailable fallback for zero and multiple parcels;
  - StrictMode fallback;
  - Three.js initialization resolving after unmount;
  - renderer creation, exact disposal count, observer/rAF/listener cleanup and repeated remount;
  - idempotent second cleanup call.

Results:

- Frontend: 15 files, 66 tests passed.
- Backend: 306 passed, 2 skipped.
- Production frontend build: successful; Three.js, map, chart and vendor chunks retained.

## Verification evidence

- Local browser route cycle: `/dashboard`, `/`, `/map`, `/dashboard`, `/science`, `/dashboard`, `/`, `/dashboard`; zero console error messages; one Leaflet container on Dashboard and no stale canvas in this WebGL-disabled automation host.
- Production health reports the deployed commit SHA.
- Fresh production audit account: `/api/me`, `/api/dashboard/dynamic-summary` and `/api/parcels` return 200 with zero parcels; global `/api/stats/overview` returns 200.
- Screenshots:
  - `docs/evidence/dashboard_fix_local_dashboard.png`
  - `docs/evidence/dashboard_fix_production_home.png`

## Remaining limitations

- The automation browser reports WebGL unavailable, so a real GPU WebGL renderer's visual cleanup could not be exercised visually; renderer disposal/idempotence is covered by mocked Three.js cleanup tests.
- The authenticated production Dashboard page requires sign-in. The browser reached the login guard and the interactive authenticated production Dashboard UI pass was therefore marked partial; API-level authenticated responses were verified after creating a fresh audit account.
- Render's free plan uses ephemeral storage; external NASA tile requests may be blocked by the browser network policy; react-router 6 dependency audit findings remain deferred to a major-version upgrade.
