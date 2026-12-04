# ValetIQ — Final Frontend Release Checkpoint Report

**Date:** 2026-12-04

**Frontend Worktree:** `C:\Users\adwai\OneDrive\Documents\LPU\ValetIQ-ui` (`ui/phase-01-design-system`, baseline `082ab75`)

**Engineering Worktree:** `C:\Users\adwai\OneDrive\Documents\LPU\ValetIQ` (`refactor/valetiq-improvements`, baseline `d68f354`, untouched; Gate 1 real-backend baseline `84ec172`)

**Proposed Checkpoint Commit:** `feat(frontend): complete final contract integration and release readiness` (staged; awaiting explicit user approval)

---

## 1. Git & Ignore Diagnostics

- **Root Cause:** `ValetIQ-ui/.gitignore` line 95 contained an unanchored `media/` rule that caused Git to ignore `frontend/valet_app/lib/core/media/media_capture_service.dart`.
- **Fix Applied:** Anchored `/uploads/`, `/media/`, `/backend/uploads/`, and `/backend/media/` in `ValetIQ-ui/.gitignore`.
- **Verification:** Confirmed via `git check-ignore` and `git archive` against staged tree `ecd70cf96e7e5196f2632051005892fbd927d646` (`MEDIA_EXISTS=True`), ensuring `media_capture_service.dart` is tracked while generated media, caches, and build outputs remain excluded.

---

## 2. Preserved Runtime Fixes & Phase 4–6 Contract Integrations

### ValetIQ Crew (`frontend/valet_app`)
- Preserved all Android runtime fixes and UX polish from `082ab75` (assignment-state reconciliation, multipart photo upload & retry guard, GPS permission & freshness handling, `/ws-ticket` WebSocket reconnection, private `Image.memory` photo viewer, offline recovery, and Crew brand polish).

### ValetIQ Command (`frontend/admin_dashboard`)
- **Routes & RBAC (`src/routes.ts`):** Removed `deferred: true` on `data-platform`; restricted `data-platform` to `['SUPER_ADMIN']` and `feedback` to `['SUPER_ADMIN', 'BUSINESS_ADMIN']`.
- **Typed API & Contracts (`src/types.ts`, `src/api.ts`, `src/hooks/useCommandData.ts`):** Added `getPlatformHealth` (`GET /api/v1/platform/health`), `getWarehouseAnalytics` (`GET /api/v1/analytics/warehouse`), `getAnalyticsReviews` (`GET /api/v1/analytics/reviews`), `getMlStatus` (`GET /api/v1/ml/status`), `predictRetrievalTime` (`POST /api/v1/ml/predict/retrieval-time`), `getOptimizeShadow` (`GET /api/v1/optimize/shadow`), and nullable `DemandForecast` fields (`status`, `model_version`, `feature_schema_version`, `feature_as_of`, `predicted_at`, `reason`).
- **Overview Guard (`src/features/overview/OverviewPage.tsx`):** Guarded `horizons` rendering when `status === 'unavailable'` or `expected_*` values are null.
- **Phase 4–6 Pages (`src/features/intelligence/IntelligencePages.tsx`, `src/App.tsx`):**
  - `IntelligencePage`: Corrected Phase 6 research benchmarks (Facility mean MAE `162` sec vs LightGBM `283` sec; Event-surge collection wait `362` sec vs `987` sec) with research-only / advisory-only provenance, unavailable demand state handling, `POST /ml/predict/retrieval-time`, `GET /optimize/shadow` with `(shadow.parking ?? [])` / `(shadow.dispatch ?? [])` nullish guards, and `GET /ml/status`.
  - `AnalyticsPage`: Wired `GET /api/v1/analytics/warehouse` with `503` fallback handling.
  - `DataPlatformPage`: Wired `GET /api/v1/platform/health` with 15-second polling and freshness indicators.
  - `FeedbackPage`: Wired `GET /api/v1/analytics/reviews` paginated review stream and 5-dimension means.
- **Regression Coverage (`src/features/__tests__/commandFeatures.test.tsx`):** Added 3 Vitest tests covering corrected Phase 6 benchmarks, `DataPlatformPage`, and `AnalyticsPage` + `FeedbackPage`.

---

## 3. Security Advisory Remediation

Both `frontend/admin_dashboard` and `frontend/customer_web` lockfiles previously reported:
- **High:** `vite <=6.4.3` (`GHSA-587h-7wmj-h5pm` Windows `launch-editor`, `GHSA-4w7w-66w2-5vf9`, `GHSA-v6wh-96g9-6wx3`, `GHSA-698v-4r3x-3vcv`, `GHSA-r825-w8mm-5pxw`, `GHSA-9jrq-w75r-8gcw`, `GHSA-rq7h-c2jc-7f22`, `GHSA-fx2h-pf6j-xcff`)
- **Moderate:** `esbuild <=0.24.2` (`GHSA-67mh-4wv8-2f99`, devDependency via `vite`)

**Remediation:** Upgraded `vite` to `^8.4.1` and `@vitejs/plugin-react` to `^6.3.1` in `package.json` and `package-lock.json` for both `admin_dashboard` and `customer_web`.

**Result:** `npm audit` reports `found 0 vulnerabilities` in both web applications.

---

## 4. Clean-Checkout Verification (`ValetIQ-ui-clean-verify`)

Exported cleanly from Git tree `ecd70cf96e7e5196f2632051005892fbd927d646` (no untracked or ignored local artifacts):

| Application | Command | Result | Scope / Notes |
| --- | --- | --- | --- |
| **Guest** (`customer_web`) | `npm ci` | **Passed** (`0 vulnerabilities`) | Clean lockfile install |
| **Guest** (`customer_web`) | `npm run build` | **Passed** (`vite v8.4.1`, `846ms`) | Production bundle |
| **Guest** (`customer_web`) | `npm test` | **Passed** (`11/11` in 2 files) | Vitest (mocked APIs) |
| **Guest** (`customer_web`) | `npx playwright test` | **Passed** (`3/3` in `9.1s`) | Mocked `/api/customer/**` |
| **Command** (`admin_dashboard`) | `npm ci` | **Passed** (`0 vulnerabilities`) | Clean lockfile install |
| **Command** (`admin_dashboard`) | `npm run build` | **Passed** (`vite v8.4.1`, `1.10s`) | Production bundle |
| **Command** (`admin_dashboard`) | `npm test` | **Passed** (`15/15` in 2 files) | Vitest (mocked APIs) |
| **Command** (`admin_dashboard`) | `npx playwright test --grep-invert "Integration Gate 1"` | **Passed** (`4/4` in `13.8s`) | Mocked `/api/v1/**` |
| **Crew** (`valet_app`) | `flutter pub get` | **Passed** | Clean dependency resolution |
| **Crew** (`valet_app`) | `flutter analyze` | **Passed** (`No issues found!` in `72.8s`) | Static analysis |
| **Crew** (`valet_app`) | `flutter test` | **Passed** (`15/15` passed) | Unit + widget (`http.MockClient`) |
| **Crew** (`valet_app`) | `flutter build apk --debug` | **Passed** (`152.0s`) | `build\app\outputs\flutter-apk\app-debug.apk` |

---

## 5. Visual Verification & Remaining Blockers

- **Visual Inspection:** Reviewed `phase2_1_overview_dark.png`, `phase2_1_overview_light.png`, `phase2_1_intelligence_dark.png`, `phase3_1_parked.png`, and `crew_polish_01..08.png`.
- **Verification Boundary:**
  - Playwright and Vitest checks in this checkpoint ran against mocked APIs (`--grep-invert "Integration Gate 1"` excluded the live-stack Gate 1 spec).
  - Live backend and Android emulator (`emulator-5554`, API 36) integration was verified historically at Integration Gate 1 against Engineering Phase 3 (`84ec172`). Full live-service Release Candidate verification against Engineering Phase 6/7 (`d68f354`) remains pending Docker recovery and RC execution.
  - Physical Android device field verification remains outside emulator scope.
