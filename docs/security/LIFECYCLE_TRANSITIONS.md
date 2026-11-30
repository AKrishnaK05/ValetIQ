# Vehicle custody transitions

The PostgreSQL lock order is venue, then session or reminder, then affected operational rows. Shared-slot selection uses PostgreSQL row locks, and space switches lock both rows in ID order. Partial unique indexes enforce active space, session-space and session-assignment invariants. Duplicate transitions fail without a second mutation.

| From | Action and destination | Actor and preconditions | Durable effects and event/audit |
| --- | --- | --- | --- |
| No session | Intake → REQUESTED or COLLECTION_ASSIGNED | Active entrance QR or scoped desk admin. No active same-venue plate. Eligible valet with capacity for immediate assignment | Tenant-local guest/vehicle, ticket digest and intake event. Assignment and ETA when available. |
| REQUESTED | Assign or collect → COLLECTION_ASSIGNED or PARKING_ASSIGNED | Scoped admin can retry dispatch. An eligible venue valet can claim during collection | One active collection assignment. Collection creates inspection, reserves compatible slot and records receive/inspect/assign. RECEIVED is internal to the same transaction. |
| COLLECTION_ASSIGNED | Collect → PARKING_ASSIGNED | Assigned valet, compatible linked space | Active collection and reserved slot. |
| PARKING_ASSIGNED | Confirm → PARKED | Assigned collection valet and active reserved space | Occupy slot, end collection, reconcile workload and GPS, schedule configured reminder, record parked event. |
| PARKING_ASSIGNED / PARKED | Slot change → same state | Scoped admin and active compatible free slot in linked facility | Release old assignment and reserve/occupy new slot atomically, audit reason. |
| PARKED | Retrieval → RETRIEVAL_REQUESTED or RETRIEVAL_ASSIGNED | Own bearer or scoped admin, occupied slot | Cancel reminders, record retrieval, optionally assign eligible staff. |
| RETRIEVAL_REQUESTED | Retry → RETRIEVAL_ASSIGNED | Scoped admin, occupied slot and staff capacity | One active retrieval assignment and retry audit. |
| RETRIEVAL_ASSIGNED | Start → RETRIEVING | Assigned retrieval valet or scoped admin reports an assigned task | Timestamp start, mark work in progress and record retrieval start. |
| RETRIEVING | Transit → same state | Assigned valet or scoped admin, first report only | Persist one transit notification. |
| RETRIEVING | Mark ready → READY_FOR_PICKUP | Assigned valet or scoped admin | Set timestamp, issue session-specific pickup code, record ready event and OTP issuance. |
| READY_FOR_PICKUP | Regenerate → same state | Assigned retrieval valet or scoped admin | Replace code and expiry and reset attempts, audit regeneration. |
| READY_FOR_PICKUP | Verify → COMPLETED | Assigned retrieval valet, occupied slot, current valid code | Consume OTP, release slot, complete assignment, persist payment placeholder and handover audit. Inaccurate attempts persist separately without completing. |
| PARKED through READY_FOR_PICKUP | Emergency override → COMPLETED | Scoped admin, valid venue PIN, occupied slot, documented reason | Same completion transaction, override audit. |
| REQUESTED / COLLECTION_ASSIGNED | Cancel → CANCELLED | Scoped admin before physical custody | Cancel active work, clear credential and OTP, audit reason. |
| COMPLETED | Feedback | Own valid ticket bearer during feedback window | Optional single review/tip. Session remains terminal. |

The default staff cap is three concurrent tasks. Pending tasks can be retried through the scoped API after capacity opens. If Redis goes down, committed database actions remain authoritative and realtime hints may be lost. Transactional outbox rows remain intact for the later delivery phase.
