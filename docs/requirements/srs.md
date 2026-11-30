# ValetIQ — Software Requirements Specification (SRS)

Version: 1.0 (Phase 1 Frozen Baseline)

## 1. Product Philosophy
ValetIQ is an **intelligent valet orchestration platform** for businesses without sufficient adjacent parking. Customers interact exclusively through **WhatsApp** (zero app download). Valets use a **Flutter mobile app**, administrators use a **React + TypeScript dashboard**, and operations are driven by **FastAPI, PostgreSQL, Redis, Kafka, Spark, Airflow, ML prediction models, OR-Tools optimization, and Power BI**.

## 2. User Roles & Access Control
1. **Customer (WhatsApp):** Scoped strictly to own `valet_sessions` and `vehicles`. Authenticated via E.164 phone context and CSPRNG handover OTP.
2. **Valet Staff (`VALET`):** JWT-authenticated Flutter mobile app user scoped to assigned `business_id`.
3. **Business Admin (`BUSINESS_ADMIN`):** JWT-authenticated web user with full operational, configuration, staff, facility-link, and analytics access for their `business_id`.
4. **Facility Manager (`FACILITY_MANAGER`):** Optional role scoped to a shared `facility_id`.
5. **Platform Super Admin (`SUPER_ADMIN`):** Cross-tenant administration, onboarding, and system telemetry.

## 3. Core Business Rules
1. Retrieval can be requested at **any time** once status is `PARKED`. Reminders never restrict retrieval.
2. Automated retrieval reminders are optional and configurable per business (`enabled`, `default_delay_minutes`, `use_ml_prediction`).
3. Transitioning to `RETRIEVAL_REQUESTED` immediately cancels all `SCHEDULED` reminders for that session.
4. Strict slot mutual exclusion: one `parking_space` can hold at most one active `RESERVED` or `OCCUPIED` assignment at any instant (enforced via row locking + partial unique index).
5. Handover is idempotent: a `COMPLETED` session cannot be handed over twice.
6. Handover OTPs are CSPRNG-generated, stored hashed, expire after `OTP_TTL_SECONDS`, and lock after `OTP_MAX_ATTEMPTS`.
7. **Admin Emergency Override:** A Business Admin can initiate retrieval on behalf of an offline customer or authorize emergency handover using a configured Admin Override PIN and mandatory `override_reason` (fully audited).
8. **Shared Remote Facilities & Business-Sponsored Pricing:** Remote facilities support many-to-many sharing across businesses. Valet parking is business-sponsored by default (`WAIVED_BY_BUSINESS`), while customers may optionally leave an online **Valet Tip** alongside their post-handover review.
9. **Active-Transit-Only GPS:** Valet mobile GPS telemetry is enabled only during active pickup/retrieval transit (`COLLECTION_ASSIGNED` -> `PARKED` and `RETRIEVAL_ASSIGNED` -> `READY_FOR_PICKUP`) and automatically paused at rest.
10. All critical state transitions are written atomically to `audit_logs` and `outbox_events`.
11. ML, Kafka, or external WhatsApp outages must never block core operational ticketing, parking confirmation, or vehicle handover.
