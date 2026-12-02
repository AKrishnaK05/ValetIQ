# ValetIQ — Integration Gate 1: Real Backend & Cross-Application Security Verification Report

**Date:** 2026-12-01  
**Engineering Phase 3 Commit:** `84ec172` (`refactor/valetiq-improvements` in `C:\Users\adwai\OneDrive\Documents\LPU\ValetIQ`, untouched)  
**Frontend Baseline Commit:** `7ccaf32` (`ui/phase-01-design-system` in `C:\Users\adwai\OneDrive\Documents\LPU\ValetIQ-ui`)  
**Disposable Integration Environment:** Temporary worktree `ValetIQ-gate1` (`integration/gate-01` from `84ec172` + mirrored `ValetIQ-ui/frontend/{admin_dashboard,customer_web}`) running `COMPOSE_PROJECT_NAME=valetiq_gate1`, `GATEWAY_PORT=15173`, completely isolated from `lakehouse-*` containers (port `8080`, `9083`). Cleaned up after verification (`docker compose down -v`, worktree removed).

---

## 1. Environment Health & Migration Verification

- Built `valetiq_gate1-backend:operational` (FastAPI + `customer_web` production dist) and `valetiq_gate1-admin_dashboard` (Nginx gateway + `admin_dashboard` production dist).
- `migrate`: Alembic migrations completed cleanly (`Exited 0`).
- `seed`: Seeded `superadmin@valetiq.com`, `admin@restauranta.com`, `Saffron Bistro (Restaurant A)` (`REST-A`), `Facility A (Plaza Lot)` (20 bays), `Facility B (Central Deck)` (30 bays), and `valet1..3@restauranta.com`.
- `GET http://127.0.0.1:15173/health/ready`: **`200 {"ready":true,"database":true,"redis":true}`**.

---

## 2. Real-Backend Verification Results (`e2e/gate1_real_backend.spec.ts`)

Executed against the live disposable stack at `http://127.0.0.1:15173` **without mocking any operational API responses** (`2 passed (12.9s)`):

1. **Complete Custody Journey (22-Step End-to-End):**
   - Command (`admin@restauranta.com`) signed in via unprefilled login, verified `/api/v1/auth/me`, acquired `/api/v1/ws-ticket`, and established a live WebSocket (`Live · 0s ago` in header).
   - Guest resolved real QR entry `http://127.0.0.1:15173/valet/REST-A`, registered synthetic vehicle (`DL99GT...`, `Porsche Taycan`), received real `VIQ-...` Digital Valet Pass, and survived browser reload via `sessionStorage`.
   - Crew (`valet1..3@restauranta.com`) located the dynamically assigned valet via `/api/v1/valets/me/assignments`, acquired a single-use `/api/v1/ws-ticket` (`scope: valet`, `protocol: valetiq.v1`), uploaded a valid 1x1 inspection PNG via `POST /api/v1/sessions/{id}/photos`, called `/collect` (`photo_urls`), and called `/confirm-parked`.
   - Command opened `SessionDrawer` and rendered the **private inspection photograph** via authenticated `Authorization: Bearer` `Blob` -> `blob:` object URL.
   - Guest observed `Vehicle Safely Parked`, confirmed `Retrieve My Vehicle`, Crew advanced `RETRIEVING` -> `READY_FOR_PICKUP`, and Guest fetched the real 6-digit code from `GET /api/customer/ticket/handover-code`.
   - Crew submitted the real 6-digit OTP via `POST /api/v1/sessions/{id}/verify-handover` (`COMPLETED`), Guest observed `Handover Complete` via live WebSocket/refresh, and submitted all 5 feedback dimensions + written feedback.
   - Command signed out cleanly (`POST /api/v1/auth/logout`).
2. **Security Failure Scenarios Verified Against Real Backend:**
   - Unauthenticated photo GET (`/api/v1/sessions/{id}/photos/...`): **`401`**.
   - Unassigned valet photo upload: **`403`**.
   - Retired guest OTP verification (`POST /api/customer/tickets/fake/verify-otp`): **`403` / `404`**.
   - Wrong OTP on Crew `/verify-handover`: **`400`** (handover blocked).
   - Duplicate OTP replay after completion: **`409`**.
   - Same `Idempotency-Key` + same payload on `/api/customer/requests`: replayed exact `ticket_code` without creating a second session; same key + conflicting payload: **`409`**.
   - Invalid current PIN on `PUT /api/v1/businesses/{id}/admin-pin`: **`403`**.
3. **Redis Interruption & Recovery:**
   - Stopped `valetiq_gate1-redis-1` -> `/health/ready` returned **`503`**.
   - Restarted `valetiq_gate1-redis-1` -> `/health/ready` recovered to **`200 {"ready":true,"database":true,"redis":true}`**.

---

## 3. Defects Discovered & Fixed During Gate 1

1. **Long Real-Backend Ticket Codes (`VIQ-B8A930DB05F3B8C1`) Clipping on 390px Mobile:**
   - Discovered in real-backend screenshot `gate1_real_guest_ready_otp.png`. Fixed `DigitalValetPass` in `frontend/customer_web/src/design-system/GuestComponents.tsx` to use `clamp(18px, 5vw, 28px)`, `letterSpacing: '0.03em'`, and `overflowWrap: 'anywhere'`.
2. **Command Lifecycle Action Reconciliation (`Mark Ready` on `RETRIEVAL_REQUESTED`):**
   - Restricted `Mark Ready` in `LiveOpsPage.tsx` and `SessionDrawer.tsx` strictly to `session_status === 'RETRIEVING'`, preventing `409 INVALID_STATE` errors.
3. **Workforce GPS & Intelligence Chart Consistency:**
   - Replaced raw un-timestamped `lat, lng` in `WorkforcePage.tsx` with `Active Transit (GPS Armed)` badge.
   - Aligned `IntelligencePage` in `IntelligencePages.tsx` to use `CumulativeForecastChart` (matching `OverviewPage.tsx`).
4. **Mocked Fixture Consistency & Time-Sensitive Test:**
   - Reconciled `e2e/command.spec.ts` mocked `total_spaces` (`3`) and `available_valets` (`1`) with the mocked bay/valet lists, and updated `SAMPLE_TICKET.handover_verification.otp_expires_at` in `guestFeatures.test.tsx` to a dynamic future timestamp.

---

## 4. Regression & Android Build Results (After Final Edits)

| Suite | Command | Result | Scope |
| --- | --- | --- | --- |
| Command Build | `npm run build` (`admin_dashboard`) | **Passed** (`✓ built in 13.24s`) | Real TypeScript + Vite bundle |
| Command Vitest | `npm test` (`admin_dashboard`) | **Passed** (`12/12` in 2 files) | Unit / mocked API |
| Command Playwright (Mocked) | `npx playwright test e2e/command.spec.ts` | **Passed** (`4/4` in 13.4s) | Mocked `/api/v1/**` |
| Command/Guest Real Backend | `npx playwright test e2e/gate1_real_backend.spec.ts` | **Passed** (`2/2` in 12.9s) | Real PostgreSQL/Redis/FastAPI/Nginx |
| Guest Build | `npm run build` (`customer_web`) | **Passed** (`✓ built in 7.93s`) | Real TypeScript + Vite bundle |
| Guest Vitest | `npm test` (`customer_web`) | **Passed** (`11/11` in 2 files) | Unit / mocked API |
| Guest Playwright (Mocked) | `npx playwright test e2e/guest.spec.ts` | **Passed** (`2/2` in 9.7s) | Mocked `/api/customer/**` |
| Crew Analyze & Test | `flutter analyze; flutter test` (`valet_app`) | **Passed** (`No issues`, `6/6` passed) | `http.MockClient` + widget tests |
| Crew Android APK | `flutter build apk --debug` (`valet_app`) | **Passed** (`app-debug.apk` in 81.2s) | Compilation only |

---

## 5. Acceptance Matrix & Remaining Limitations

| Area | Status | Notes |
| --- | --- | --- |
| Command v3 Auth, WS, Media, PIN, Idempotency | **Passed against actual backend** | Verified in `gate1_real_backend.spec.ts` + Redis 503/200 |
| Guest v3 QR, Registration, `sessionStorage`, WS, OTP, Feedback | **Passed against actual backend** | Verified in `gate1_real_backend.spec.ts` |
| Crew v3 API (`ws-ticket`, media upload/fetch, collect, park, OTP verify) | **Passed against actual backend (REST) + `http.MockClient` (Dart)** | Android APK compiled; **physical Android device / emulator runtime not executed** |
| Real-backend Evidence Screenshots | **Captured** | `gate1_real_command_overview.png`, `gate1_real_command_media_drawer.png`, `gate1_real_guest_onboarding.png`, `gate1_real_guest_parked.png`, `gate1_real_guest_ready_otp.png`, `gate1_real_guest_completed.png` |
| Browser Closure Policy | **Verified / Documented** | `sessionStorage` clears on tab/app close by Phase 3 policy; recovery requires staff `POST /api/v1/sessions/{id}/customer-credential` |

**Remaining Device Gate:** Run `app-debug.apk` on a connected Android emulator or physical device with `--dart-define` / configured LAN origin to verify mobile WebSocket + camera photo upload end-to-end on device.
