# Engineering Phase 3 security report

## Executive summary

Phase 3 addresses the authorization and reliability findings S1–S5, plus the operational parts of Q1–Q3. Venue scopes and facility usage are enforced by the API. Account-free guests can manage their own custody ticket and present a pickup code. Physical release requires the assigned valet or the scoped emergency override. Inspection files remain on the persistent volume behind authorization. Real PostgreSQL transactions protect state changes, and reminder workers publish hints after durable commits.

The existing browser and Flutter clients require a coordinated contract cutover. The full custody journey ran through HTTP and WebSocket clients against the disposable gateway. Antigravity's worktree and the legacy client source files were left untouched.

## Preflight and baseline

- Engineering ran in `C:/Users/adwai/OneDrive/Documents/LPU/ValetIQ`, on `refactor/valetiq-improvements` at approved commit `c80256a`. Git reported the dedicated `ValetIQ-ui` worktree at UI commit `40ed994`, on branch `ui/phase-01-design-system`. No write, stage, or checkout was made there.
- Reviewed the Phase 2 deployment report, the original audit, installed schema verifier and migration, request and realtime routes, session/dispatch flows, photos, OTP, notifications, and integration fixtures.
- Before edits, the original SQLite suite passed **11 tests in 60.26 seconds**. The Phase 2 real PostgreSQL/Redis verification passed **8 integration tests in 42.95 seconds** and its original operational and recovery checks. Docker 29.5.3 and Compose v5.1.4 were available.
- All Phase 3 deployment exercises generated unique loopback Compose project names and synthetic customers and staff. PostgreSQL, Redis and media used dedicated volumes. Cleanup left all volumes in place. Existing developer databases and media were not used for mutation tests.

## Decisions and implementation

| Finding | Phase 3 behavior |
| --- | --- |
| S1 Tenant and facility authorization | Shared helpers enforce live actor scope and object ownership. Facility owners administer inventory. Active links grant usage and aggregate visibility. Old unowned facilities remain platform-managed. New customers are scoped to their business, and old unscoped contact details are withheld and read-only. Staff desk creation, session, payment, review and tip routes enforce explicit credential scopes. |
| S2 WebSockets and staff authority | Staff JWTs verify type, expiry, active account, role, membership and revocation. Refresh token consumption is atomic in Redis. Renewal and all-device logout serialize on the staff record. Redis GETDEL consumes each 30-second WebSocket ticket and matches its path. Established authority is checked on an approximately three-second cadence, with the access token deadline also enforced. Dependency failure closes with 1013. |
| S3 Private photos | API authorization replaces the public mount. Legacy paths remain behind the same guard. Only an assigned collector can upload. Valid PNG/JPEG/WebP images are decoded, size and pixel bounded, re-encoded without metadata and stored using generated names. Explicit private/no-store response headers prevent shared caching. Admins retain venue-scoped access after completion. No automatic deletion is introduced. |
| S4 Ticket scope and physical handover | Customer bearers are stored as digests and carried in headers. The old guest completion operation is retired. Scoped admins with venue PIN and documented support verification can rotate an active credential or revoke a credential during custody or feedback. Completion gives a default 48-hour feedback window. A nonce and HMAC replace plaintext pickup notices. The assigned valet verifies the code and commits consumption, slot release, assignment completion and audit in one transaction. Emergency PIN use has IP and venue budgets and requires a reason. |
| S5 Duplicate effects and reliability | One venue lock serializes intake, staff eligibility, assignment and lifecycle mutations. Shared-space rows and partial uniqueness remain independent cross-venue protections. Intake supports scoped request-key replay and payload mismatch detection. Later mutations use guarded transitions and stable constraints. Reminder claims use row locks and stable notice IDs, with persisted retries. In-app notifications and domain mutations commit before publishing realtime hints. |

The [threat model](../security/THREAT_MODEL.md), [permissions matrix](../security/PERMISSIONS_MATRIX.md) and [state transitions](../security/LIFECYCLE_TRANSITIONS.md) describe the controls and remaining trust boundaries. The [security ADR](../architecture/decisions/0004-operational-security-boundaries.md) records the selected credential, storage and locking strategy.

## Forward migration and deployment

`0004_security_boundaries` extends the Phase 2 frozen head. It adds explicit ownership, scoped customer-phone and intake-key indexes, staff revocation time, reminder retries, and a partial unique index for active valet assignments. It reconciles existing workload counts. Original ticket values are hashed in place and remain usable through the new header transport. Existing pickup-code verifiers are invalidated and plaintext OTP fields are removed from notification payloads. Session records and media files are preserved. Historical migrations remain untouched.

A restore is the rollback path because credential hashing cannot be reversed. Rehearse the migration on a disposable restore before changes to an active venue. Legacy unowned facilities require platform administration until ownership is explicitly assigned. Old ready-for-pickup sessions require authorized code regeneration. Authenticated old media paths retain their files. Controlled reminder execution uses the explicit worker profile in the [runbook](../deployment/OPERATIONAL_STACK.md).

## Frontend cutover

The [version 3 integration contract](../api/PHASE_03_FRONTEND_INTEGRATION_CONTRACT.md) identifies the HTTP and socket breaks, media fetch transport, intake-key behavior, terminal and handover transitions, expiry behavior, errors and synthetic examples.

The legacy UI can still be built and served behind Nginx. The retired token-in-URL routes and guest-side completion cannot perform the old workflow. The operational regression uses authenticated HTTP and WebSocket clients. UI integration and device verification remain deployment gates.

## Security dependency review

- Both lockfiles returned zero production-package findings from `npm audit --package-lock-only --omit=dev --json`. Including development dependencies reported two affected packages in each repository frontend, Vite and esbuild. The findings concern development/build tooling. The verified deployment serves built static assets. Frontend upgrades belong in the separate frontend worktree. [Vite project advisories](https://github.com/vitejs/vite/security/advisories) and [esbuild advisory](https://github.com/advisories/GHSA-67mh-4wv8-2f99)
- The first backend advisory scan found advisories in pip and setuptools. The backend image now installs the targeted versions in `backend/requirements-toolchain.txt`. The rebuilt image passed `pip check`. A fresh `pip-audit` scan installed only inside a disposable container reported zero known advisory matches. The image validator pins Pillow 13.0.0, which includes the maintainer's fix for the selected image parsing advisory. [Pillow maintainer advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-78g4-xqwv-q3g8)
- Docker Scout required an authenticated Docker account, so the OS-layer advisory scan could not be completed. No Scout login was performed. A narrow tracked-file check found only `.env.example` among the selected secret-file patterns and no matches for the scanned private-key and token markers. That does not establish absence of secrets elsewhere or in history. Demo credentials and PINs are development-only, and the production deployment still needs an approved identity and secret process.

## Verification

Commands ran from the engineering worktree with isolated resources. Unit tests used `APP_ENV=test` and a unique temporary media directory.

```powershell
python -B -m pytest -p no:cacheprovider -q backend/tests
python -B infrastructure/testing/verify_operational_stack.py --recovery
docker compose --env-file .env.example --profile full --profile reminders config --quiet
git ls-files --cached --others --exclude-standard -- '*.py'
git diff --check
```

The first full Phase 3 run found that a concurrent repeat of parking returned 403 after the first request had completed its assignment. The state guard now returns the documented 409 for that same-venue repeat, while the first request alone changes persistent state. The regression asserts both outcomes without relaxing the expected result. The original 11 scenarios were retained and their transports and fixture roles were updated for the new contract. Assertions for customer OTP completion were replaced with explicit customer denial and successful assigned-staff completion of the same session. Image validation uses actual fixtures.

Review also identified that token renewal could read account state before logout and finish minting afterward. The token renewal and logout transactions now lock the same account row. An independent PostgreSQL connection holds that row in the regression. Concurrent renewal either finishes before the cutoff and is revoked by logout, or is rejected after it.

| Verification | Observed result |
| --- | --- |
| Backend regression and syntax | **11 passed in 46.23 seconds** with the fast SQLite suite. Python AST parsing passed for **110 files**. |
| Disposable integration suite | **14 passed in 94.05 seconds**. Retained all eight Phase 2 integration scenarios and added six cases for the Phase 2 forward migration, full custody and tenant privacy, WebSockets, logout concurrency, shared-slot and availability concurrency, and assignment/reminder reliability. |
| Schema and migrations | Fresh upgrade and drift verification passed. Known ORM-era adoption and SQLite adoption succeeded. A database upgraded from the frozen Phase 2 baseline preserved the fixture and compatible QR ticket. Incompatible original SQL shape was detected and left intact. Migration startup failure blocked API and gateway startup. |
| Build and gateway | Compose syntax passed with full and reminder profiles. The backend image and gateway image built. Static admin and QR assets, repeated deep-link fetch, configured QR URL, REST persistence, protected inspection photo and a real WebSocket passed. |
| Tenant and credential controls | Venue-scoped staff, disjoint private lots, linked shared inventory, contact separation and cross-tenant denials were verified. Delivery was isolated between open tenant sockets. Expiry, staff and customer revocation, role changes, single-use tickets, wrong path and refresh-token rejection were exercised. |
| Physical custody and media | A synthetic two-tenant journey tested dispatch, inspection upload, private retrieval, collection, reservation, parking, retrieval, ready state, code presentation, authorized handover, override and feedback. Persistent checks confirmed terminal state, zero remaining workload, no raw OTP in notices and one handover outbox/audit record. Wrong/expired/replaced OTP, invalid or oversized images, guest completion, wrong tenant and disabled-account access were denied. |
| Concurrent work and reminders | Real concurrent requests preserved workload and the single shared-space reservation. Same-key intake and duplicate accept, parking, retrieval, and handover had one business effect. Two PostgreSQL reminder claims created one durable notice. Injected write failure and cancellation rolled back the notice and realtime; a later worker attempt succeeded. |
| Recovery and persistence | Missing/development production secrets were rejected. Redis loss returned readiness and login 503, allowed database-only reads, and closed an established socket with 1013. Reopening with a fresh ticket succeeded after recovery. PostgreSQL loss returned readiness 503 and recovered. A backup restored into a second test database. The ticket and authenticated photo survived container replacement. |

The browser journey, signed-in physical device integration and public TLS endpoint were not exercised. Worker interruption was simulated with cancellation inside an open database transaction. External notification delivery and OS-level image advisories remain unverified.

## File and Git scope

- **Server and persistence** Updated Alembic environment/schema verifier, models, seed, auth and resource policies, facilities, analytics, sessions, feedback, customer APIs, WebSockets, and lifecycle/dispatch/notification services. Added the forward revision and frozen schema extensions, shared resource and credential modules, security audit module, private image service and controlled reminder worker.
- **Operational and test changes** Updated Compose and environment settings, Docker dependency inputs, backend unit and real-service fixtures, and the disposable verification harness. Added the full two-tenant security tests and the Phase 2-to-3 migration data-preservation check.
- **Documentation** Added the threat model, permissions and transition matrices, security ADR, versioned frontend handoff and this report. Updated the runbook, schema inventory and README.

**Suggested commit message** `Harden tenant authorization and serialize vehicle custody workflows`

The engineering checkout contains 46 modified tracked files and 15 new files. The tracked diff reports 1,110 insertions and 499 deletions. Use `git diff --name-only` and `git ls-files --others --exclude-standard` for the two file inventories. No changes are staged. Git's index and the separate frontend checkout were left as found.

## Remaining risks and Engineering Phase 4

- Frontend contract integration, live TLS and device verification remain release gates. Keep the verified stack private until those checks are complete.
- The application still uses bearer tokens. Browser script compromise can steal any token available to the client. Redis replay markers depend on Redis persistence surviving failure. Account and ticket revocation during an established socket is periodic.
- Retention for historical media and backup copies is an operator policy. No automated purge, review of historical image metadata, or renewed public exposure was performed.
- The existing original-UUID PostgreSQL bootstrap layout still needs the separately rehearsed logical copy from Phase 2. Existing deployment migration must be approved and rehearsed for the actual data.
- In-app delivery is durable, Redis Pub/Sub is best effort, and the outbox remains available for Phase 4. No external provider, Kafka, Spark, warehouse, or model work was started.

The scoped backend controls and deployment regression criteria passed in the disposable environment. The report and versioned API contract are ready for engineering review and frontend handoff. Phase 4 can use the retained transactional outbox after separate approval.
