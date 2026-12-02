# ValetIQ — Version 3 Security Contract Cutover & Frontend Integration Report

**Date:** 2026-12-01  
**Contract Source:** `ValetIQ/docs/api/PHASE_03_FRONTEND_INTEGRATION_CONTRACT.md` (**Contract v3.0**) & `ValetIQ/docs/reports/PHASE_03_SECURITY_REPORT.md` (Engineering commit `c80256a`+)  
**Frontend Worktree:** `C:\Users\adwai\OneDrive\Documents\LPU\ValetIQ-ui` (branch `ui/phase-01-design-system`)  
**Isolation Verified:** `C:\Users\adwai\OneDrive\Documents\LPU\ValetIQ` (Codex engineering worktree) was not modified.

---

## 1. Breaking Changes Identified & Endpoint Migration Checklist

| Area | Legacy Behavior | Version 3 Contract | Migration Status |
| --- | --- | --- | --- |
| Staff Session Restore & Logout | Local `localStorage` only; no `/auth/me` or `/auth/logout`; concurrent refresh possible | `GET /api/v1/auth/me` on restore; single-flight `POST /api/v1/auth/refresh` with logout-epoch discard; `POST /api/v1/auth/logout`; non-idempotent POSTs not auto-retried | Migrated in **Command** & **Crew** |
| WebSocket Admission | Query-string tokens (`/ws/admin/{id}?token=...`, `/ws/valet?token=...`, `/ws/customer/{token}`) | Single-use `POST /api/v1/ws-ticket` (`scope: admin|valet`) or `POST /api/customer/ws-ticket` -> `new WebSocket(url, ['valetiq.v1', ticket])`; fresh ticket per reconnect; `1008` auth expiry vs `1013` bounded backoff | Migrated in **Command**, **Guest**, **Crew** |
| Customer Bearer & Storage | `localStorage` token + `/api/customer/tickets/{token}` URL routes | `sessionStorage` (`valetiq_guest_session_v1`) + `Authorization: Bearer` on `/api/customer/ticket`, `/ticket/status`, `/ticket/notifications`, `/ticket/retrieve`, `/ticket/handover-code`, `/ticket/review` | Migrated in **Guest** |
| Physical Handover Authority | Guest `POST /api/customer/tickets/{token}/verify-otp` | Retired (`403 STAFF_HANDOVER_REQUIRED`). Guest displays `GET /api/customer/ticket/handover-code`; assigned valet verifies via `POST /api/v1/sessions/{id}/verify-handover` or regenerates via `/handover-code/regenerate` | Migrated in **Guest** & **Crew** |
| Private Inspection Media | Public `/uploads/...` or `<img src>` | Authenticated `Authorization: Bearer` fetch (`Blob` -> `URL.createObjectURL` with `URL.revokeObjectURL` cleanup in Command; `Uint8List` `fetchPrivatePhotoBytes` in Crew) | Migrated in **Command** & **Crew** |
| Admin PIN Rotation | `PUT /businesses/{id}/admin-pin` with `{ new_pin }` only | `{ new_pin, reason, current_pin? }` with mandatory audit reason and immediate state clear | Migrated in **Command** |
| Intake Idempotency | Unkeyed `POST /sessions` and `POST /api/customer/requests` | `Idempotency-Key` (`crypto.randomUUID()`) retained across transient retries of the same payload and cleared on reconciliation | Migrated in **Command** & **Guest** |

---

## 2. Frontend Files Modified

- **Command (`frontend/admin_dashboard/`):**
  - `src/types.ts`, `src/api.ts`, `src/hooks/useRealtimeSync.ts`, `src/features/sessions/PrivateInspectionMedia.tsx` (new), `src/features/sessions/SessionDrawer.tsx`, `src/features/settings/SettingsPages.tsx`, `src/App.tsx`, `src/features/__tests__/commandFeatures.test.tsx`, `e2e/command.spec.ts`.
- **Guest (`frontend/customer_web/`):**
  - Verified Phase 3/3.1 v3 implementation in `src/services/customerApi.ts`, `src/services/guestSessionStorage.ts`, `src/hooks/useGuestRealtime.ts`, `src/features/handover/HandoverSection.tsx`, `src/features/digital-pass/DigitalPassView.tsx`, `src/App.tsx`.
- **Crew (`frontend/valet_app/`):**
  - `lib/services/api_client.dart`, `lib/screens/home_screen.dart`, `lib/screens/task_detail_screen.dart`, `test/api_client_v3_test.dart` (new).

---

## 3. Application Integration Status

- **Command (`admin_dashboard`):** Complete for v3 auth (`getMe`, single-flight `refresh` + logout-epoch guard, `logout`), `/api/v1/ws-ticket` subprotocol WS, `PrivateInspectionMedia` blob fetch + URL revocation, Admin PIN rotation (`current_pin` + `reason`), `Idempotency-Key` walk-in intake, `CommandApiError` (`401`/`403`/`409`/`429`/`503`), and tenant stale-request isolation.
- **Guest (`customer_web`):** Complete for v3 account-free QR onboarding, `Idempotency-Key` intake, `sessionStorage` restoration (preserved on transient failures, cleared on `401`/`CANCELLED`/completion), `/api/customer/ws-ticket` subprotocol WS, `/api/customer/ticket/handover-code` presentation (expired digits hidden), removed retired `verifyOtp`, and 5-dimension feedback.
- **Crew (`valet_app`):** Complete for v3 `ValetApiClient` (`getMe`, single-flight `tryRefreshToken`, `logout`, `createWsTicket` + `wsEndpointUri` without query token, `fetchPrivatePhotoBytes` with Bearer auth, `collectVehicle` `photoUrls`, `regenerateHandoverCode`, `verifyHandoverOtp`, structured `ValetApiException`) and `ValetHomeScreen` bounded WS backoff reconnection.

---

## 4. Verification Results

### Mocked Regression Suites (Executed After Final Edits)
- **Command (`frontend/admin_dashboard`):**
  - `npm run build` (`tsc -b && vite build`): **Passed** (`exit code 0`, `✓ built in 19.39s`).
  - `npm test` (`vitest run`): **Passed** (`Test Files 2 passed (2)`, `Tests 12 passed (12)` — including `PrivateInspectionMedia` bearer blob fetch + `URL.revokeObjectURL` cleanup and `VenueSettingsPage` Admin PIN audit reason).
  - `npx playwright test` (`e2e/command.spec.ts`, mocked `/api/v1/**`): **Passed** (`4 passed (13.9s)`).
- **Guest (`frontend/customer_web`):**
  - `npm run build` (`tsc -b && vite build`): **Passed** (`exit code 0`, `✓ built in 7.49s`).
  - `npm test` (`vitest run`): **Passed** (`Test Files 2 passed (2)`, `Tests 11 passed (11)`).
  - `npx playwright test` (`e2e/guest.spec.ts`, mocked `/api/customer/**`): **Passed** (`2 passed (8.5s)`).
- **Crew (`frontend/valet_app`):**
  - `flutter analyze`: **Passed** (`No issues found!`).
  - `flutter test`: **Passed** (`+6: All tests passed!` — 4 v3 `api_client_v3_test.dart` tests using `http.MockClient` + `design_system_test.dart` + `widget_test.dart`).

### Real-Backend & Device Integration Status
- **Real-Backend Operational Stack:** Checked `docker ps`; only `lakehouse-*` containers were running (`api`, `postgres`, `redis`, `gateway` were not started). Consequently, live end-to-end browser-and-staff verification against a disposable Phase 3 PostgreSQL/Redis Compose stack was **not** executed in this session and remains a joint integration gate.
- **Physical Device / Emulator:** Android APK build and physical-device / emulator WebSocket + camera upload testing were not executed (`flutter analyze` + `flutter test` ran on host).

---

## 5. Security Failure Scenarios Covered (Mocked / Unit)

- `401` unauthorized / expired credentials -> triggers single-flight refresh or clears local auth (`Command`) / `sessionStorage` with onboarding notice (`Guest`) / `onSessionExpired` logout (`Crew`).
- `403` forbidden private media -> `PrivateInspectionMedia` and `ValetApiClient.fetchPrivatePhotoBytes` surface explicit error state without exposing raw paths.
- `503` / network unavailability -> preserves valid saved Guest/Command credentials and renders offline/retry banner.
- Expired OTP -> `HandoverSection` suppresses 6-digit code display and offers refresh; Guest cannot verify OTP client-side.
- Tenant switching during slow pending requests -> Command `useCommandData` discards stale responses via monotonic `reqSeqRef`.

---

## 6. Recommended Commit Message

`feat(frontend): cut over Command, Guest, and Crew clients to Phase 3 security v3 contract`
