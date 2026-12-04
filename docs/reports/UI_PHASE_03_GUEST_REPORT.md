# ValetIQ Production UI Phase 3 — Guest Digital Concierge Experience Report

**Date:** 2026-12-01  
**Worktree:** `C:\Users\adwai\OneDrive\Documents\LPU\ValetIQ-ui` (branch `ui/phase-01-design-system`)  
**Scope:** `frontend/customer_web/` modular redesign & Phase 3 integration contract alignment  
**Isolation Verified:** `C:\Users\adwai\OneDrive\Documents\LPU\ValetIQ` (Codex engineering worktree) was not modified.

---

## 1. Executive Summary

`frontend/customer_web/` has been redesigned and modularized into **ValetIQ Guest**, an Automotive Luxury (Charcoal & Porcelain, Champagne accent, Inter typography) mobile-first digital valet concierge experience. It aligns directly with `docs/api/PHASE_03_FRONTEND_INTEGRATION_CONTRACT.md` (Contract v3.0): bearer-based customer endpoints (`/api/customer/ticket`, `/ticket/retrieve`, `/ticket/handover-code`, `/ticket/review`, `/ticket/notifications`), `Idempotency-Key` intake retries, short-lived `/api/customer/ws-ticket` WebSocket subprotocol admission (`['valetiq.v1', ticket]`), removal of retired client-side OTP verification, and `sessionStorage`-scoped credential handling.

---

## 2. Previous vs. New Architecture

- **Previous:** Single 846-line monolithic `src/App.tsx` mixing QR parsing, `localStorage` tokens, legacy `/api/customer/tickets/{token}` endpoints, client-side OTP submission (`verifyOtp`), query-string WebSocket URLs, and 5-second unconditional polling.
- **New Modular Structure (`frontend/customer_web/src/`):**
  - `types/guest.ts` & `types.ts`: Typed business, ticket, handover code, notification, WS ticket, and review schemas.
  - `services/customerApi.ts` & `api.ts`: Phase 3 bearer-authenticated REST client (`GuestApiError` with `isUnauthorized` / `isTransient` / `retryAfterSec` / `requestId`) + `generateIdempotencyKey()`.
  - `services/guestSessionStorage.ts`: Narrowly scoped `sessionStorage` (`valetiq_guest_session_v1`) preserving valid credentials on transient failures and clearing on `401` / `CANCELLED` / completion / deliberate reset.
  - `utils/lifecycle.ts`: Typed `mapGuestLifecycle` covering all 11 backend statuses + unknown fallback without client-side state authority.
  - `hooks/useGuestRealtime.ts`: Single-use `/ws-ticket` subprotocol WebSocket with bounded exponential backoff, fallback polling *only* while disconnected, and separate `connectionState` vs `freshnessState`.
  - `hooks/useGuestNotifications.ts`: User-initiated permission handling without sensitive credentials or OTPs in notification payloads.
  - `features/onboarding/OnboardingView.tsx`: Account-free QR onboarding, paused/invalid QR states, transient retry.
  - `features/vehicle-registration/VehicleRegistrationView.tsx`: Accessible mobile-first form preserving entered draft across validation/network errors with duplicate-submission protection and per-payload `Idempotency-Key`.
  - `features/digital-pass/DigitalPassView.tsx`: Flagship digital valet pass, check-in time, custody timeline, notification opt-in, recent status updates, and offline/weak-signal recovery banner.
  - `features/retrieval/RetrievalSection.tsx`: 2-tap confirmed retrieval request, ETA range / unavailable / delayed notices, and entrance pickup point (no internal bay IDs).
  - `features/handover/HandoverSection.tsx`: Server-authoritative `GET /api/customer/ticket/handover-code` presentation, expiry/unavailable/locked handling, zero client-side handover completion.
  - `design-system/GuestComponents.tsx`, `tokens.css`, `main.tsx`, `styles.css`, `App.tsx`: Bundled `@fontsource/inter`, Charcoal & Porcelain themes, mobile-first layout (`320px`–`1280px`), `prefers-reduced-motion`, and safe-area insets.

---

## 3. Feature-Parity Checklist

| Capability | Status |
| --- | --- |
| Account-free QR entry (`/valet/{id}` or `?biz=`) | Preserved |
| Venue identification & pricing display | Preserved |
| Vehicle registration (plate, category, model, optional colour/name/phone) | Preserved + draft retention + `Idempotency-Key` |
| Session restoration across reload | Preserved (moved to `sessionStorage`, transient error preservation) |
| Collection & Parking timeline | Preserved (typed `mapGuestLifecycle`) |
| Retrieval request & progress + ETA range | Preserved (2-tap confirm, delayed/unavailable handling) |
| Handover code presentation | Upgraded to `/api/customer/ticket/handover-code` + expiry; retired client OTP completion removed |
| Browser notifications opt-in | Preserved (user-initiated, safe payload) |
| Completed handover & 5-dimension review + written draft | Preserved |
| Charcoal & Porcelain themes + Inter font | Implemented |

---

## 4. Files Created & Modified

- **Created:** `src/types/guest.ts`, `src/services/customerApi.ts`, `src/services/guestSessionStorage.ts`, `src/utils/lifecycle.ts`, `src/hooks/useGuestRealtime.ts`, `src/hooks/useGuestNotifications.ts`, `src/features/onboarding/OnboardingView.tsx`, `src/features/vehicle-registration/VehicleRegistrationView.tsx`, `src/features/retrieval/RetrievalSection.tsx`, `src/features/handover/HandoverSection.tsx`, `src/features/digital-pass/DigitalPassView.tsx`, `src/tests/guestFeatures.test.tsx`, `vitest.config.ts`, `playwright.config.ts`, `e2e/guest.spec.ts`.
- **Modified:** `package.json`, `package-lock.json` (`@fontsource/inter`, `@playwright/test`), `src/types.ts`, `src/api.ts`, `src/design-system/GuestComponents.tsx`, `src/main.tsx`, `src/styles.css`, `src/App.tsx`.

---

## 5. Verification Results (Mocked Browser APIs)

All checks ran in `C:\Users\adwai\OneDrive\Documents\LPU\ValetIQ-ui\frontend\customer_web` after the final Phase 3.1 UX refinement & visual freeze edit:

- `npm run build` (`tsc -b && vite build`): **Passed** (`exit code 0`, `✓ built in 9.50s`, 0 TypeScript errors).
- `npm test` (`vitest run`): **Passed** (`Test Files 2 passed (2)`, `Tests 11 passed (11)`: 3 in `guestComponents.test.tsx` + 8 in `guestFeatures.test.tsx`), including targeted tests for `PARKED` retrieve-action priority, `READY_FOR_PICKUP` OTP priority, contextual notification visibility, expired OTP hiding, and concise `COMPLETED` feedback flow.
- `npx playwright test` (`e2e/guest.spec.ts` with mocked `/api/customer/**` routes in headless Chrome): **Passed** (`2 passed (19.7s)`), verifying above-the-fold `Retrieve My Vehicle` on `PARKED`, single-value `Est. ~3 min` ETA, above-the-fold `SECURE HANDOVER CODE` on `READY_FOR_PICKUP` with zero notification prompt, expired OTP digit suppression, consolidated offline/weak-signal banner, 5-dimension feedback preserving written text, `sessionStorage` reload restoration, and zero horizontal overflow at `320px`, `360px`, `390px`, `430px`, `768px`, and `1280px`.

## 6. Updated Visual Freeze Screenshots

- `phase3_1_parked.png` — Safely Parked (Retrieve CTA above the fold, collapsed custody timeline)
- `phase3_1_retrieving.png` — Retrieving (Progress + `Est. ~3 min` + Pickup Point)
- `phase3_1_ready_otp.png` — Vehicle Ready (Handover Code + Pickup Point above the fold, no notification prompt)
- `phase3_1_completed.png` — Completed Handover
- `phase3_1_offline.png` — Offline / Weak-Signal Recovery (consolidated banner)

## 7. Credential Lifecycle & Remaining Limitations

- **Credential Persistence Policy:** Customer bearer token is stored strictly in `sessionStorage` (`valetiq_guest_session_v1`). Valid credentials are preserved across transient `503`/`429`/network failures and cleared on `401` (with an explicit onboarding notice), `CANCELLED`, feedback completion, or deliberate session reset. Note: closing the browser tab/app or OS process termination clears `sessionStorage` by design; cross-session recovery requires staff credential rotation (`POST /api/v1/sessions/{id}/customer-credential`).
- **Mocked vs. Real Backend:** Playwright and Vitest checks ran against mocked `/api/customer/**` contracts. Live end-to-end verification against the running Phase 3 backend + PostgreSQL + Redis stack remains to be executed during joint integration.
