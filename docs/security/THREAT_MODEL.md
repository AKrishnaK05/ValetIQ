# ValetIQ operational threat model

Engineering Phase 3 covers the loopback gateway, API, PostgreSQL, authenticated Redis, and persistent inspection volume. The frontend is a separate integration boundary. Production TLS, public rollout, external identity proofing, and downstream Kafka delivery require separate verification.

## Assets and trust boundaries

| Boundary | Assets and actors | Trust decision |
| --- | --- | --- |
| Venue entrance | Public QR identifier and business code | May resolve an active venue and start a ticket. May not read an existing ticket or prove ownership. |
| Staff | Platform administrator, business administrator, facility manager, valet | Bearer access is scoped to the live account, role and membership. Refresh rotates once. All-staff-session logout persists an account revocation timestamp. |
| Customer | Account-free custody ticket, contact data, plate, session and feedback | A high-entropy ticket bearer authorizes its own read, retrieval, pickup-code presentation, notifications and feedback. Its visible ticket number does not grant access. |
| Physical release | Session-bound OTP and venue override PIN | Assigned retrieval valet consumes the code during a locked handover. The scoped administrator uses a separate PIN and documents emergency actions. Staff must establish physical custody identity independently of API credentials. |
| Shared facility | Slot geometry and aggregate occupancy | Links grant use and aggregate visibility. Administration depends on ownership or platform authority. A link conveys no rights to customer records. |
| Media and telemetry | Inspection images, metadata and active-transit valet location | Media is served by the authenticated API. GPS update authority belongs to the current valet, and supervisors read only their operational scope. |
| Storage and messaging | PostgreSQL state and outbox, Redis rate limits and socket tickets | PostgreSQL is authoritative. Redis credentials and volume are private. Realtime is a best-effort post-commit hint, and clients recover from REST. |

## Misuse cases and verification

| Threat | Components and controls | Verification requirement |
| --- | --- | --- |
| Cross-tenant access or facility modification | Live-account guard, resource helpers, facility owner and active link, tenant-local customer lookup | Two venues with private and shared lots. Verify cross-tenant object denial, linked aggregates, forbidden inventory changes, and tenant-local contacts using the same phone. |
| Unauthorized realtime subscription | REST mints a 30-second single-use ticket bound to a path and channel. Redis consumes it atomically. DB and token expiry revalidated during connection | Exercise scope mismatch, invalid/refresh/expired credentials, one-use replay, channel isolation, logout/disablement and Redis loss. |
| Stale staff access and refresh replay | Verify type, signature, expiry, account state, role, business and revocation timestamp. Redis records refresh consumption | Check rejected refresh reuse and revoked staff access. Deliberate credential rotation remains an operator task when compromise is suspected. |
| Stolen customer ticket or confused authority | SHA-256 digest at rest, bearer header, scope-specific actions. Active custody has no timer expiry. Completion starts a 48-hour default feedback window. Cancel or scoped revoke invalidates | Verify the wrong ticket cannot act on a different session. Rotate or revoke and test old credentials and sockets. Test completed expiry using controlled timestamps. |
| Replayed booking or retrieval | Tenant/operation/actor scoped request-key digest, stored fingerprint and tenant serialization. Lifecycle rejects repeated consequential transitions | Parallel registration with one key produces one ticket. Different payload gets 409. Parallel requests for a consequential state cannot duplicate business effects. |
| Unauthorized physical release, guessing or override abuse | Assigned retrieval valet, READY state, occupied assignment, atomic OTP attempts/consumption. PIN uses shared rate budget, scoped admin and audit reason | Test incorrect, expired, locked, replaced and concurrent OTP; wrong role/session/tenant; authorized and denied override; persisted terminal state and exactly one handover event. |
| Image exposure or unsafe contents | Authenticated media routes, tenant and active assignment access, generated name, canonical path, bounded decoder and metadata stripping | Check anonymous, disabled and other-tenant denial, valid image, unsupported/truncated/large payload, path validation, and retained image bytes after container replacement. |
| Concurrent dispatch and stale staff eligibility | Tenant transaction lock, eligible active staff row locks, cap and partial unique active assignments, parked-slot uniqueness | Concurrent independent requests, workload counts, pending redispatch, role/availability scope, slot conflicts and completion/cancellation invariants. |
| Duplicate reminder or phantom realtime | Tenant and reminder claim locks, stable internal notification ID, transactional insertion, retry and staged realtime after commit | Run multiple workers, simulate failure and cancellation before commit, assert durable retry and one notice. Observe Redis outage and use REST to reconcile missed signals. |
| Leakage through proxy, request or audit logs | Gateway and Uvicorn raw URL logging disabled, no credential URLs, redacted validation errors, route templates and request IDs | Inspect isolated logs for disposable signing secrets, JWTs, pickup codes, ticket credentials and raw headers. Review backups, retention and audit access separately. |

Direct database administration, physical ID and key verification, compromised devices, browser script compromise, and trusted operator misuse remain outside these controls. The deployment must stay private until the client cutover, TLS and operational policies are verified.
