# ValetIQ event streaming architecture

PostgreSQL owns valet custody, session state, authorization, and the transactional outbox. A service stages its event in the same database transaction as the business change. Redis/WebSockets still deliver best-effort post-commit updates to authorized clients. The API can commit while Kafka, the relay, or Spark is offline.

```mermaid
flowchart LR
    API -->|one transaction| PG[(PostgreSQL state and outbox)]
    API -->|after commit| WS[Redis and authorized WebSockets]
    PG -->|lease and commit| Relay
    Relay -->|keyed v1 JSON| Kafka
    Kafka -->|individual acknowledgements| Relay
    Relay -->|fenced receipts| PG
    Kafka --> Spark[Structured Streaming]
    Spark --> Store[(Bronze, Silver and quarantine)]
    Relay --> Status[Private health snapshots]
    Spark --> Status
```

## Wire contract

`data_engineering/event_contract.py` is the shared executable v1 schema. The backend, simulator export, relay, replay utility and streaming consumer use it. A small dependency-free validator keeps Spark and generator environments independent of FastAPI dependencies. A registry would add an operational dependency before there are independent schema owners or multiple versions to negotiate.

| Field | Type and semantics |
| --- | --- |
| `event_id` | Canonical UUID, created once for the logical event and copied on every retry or replay |
| `event_type`, `schema_version` | Supported domain name and integer payload-contract version, currently 1 |
| `event_timestamp` | Business-transition occurrence, normalized to UTC |
| `recorded_at` | Time the producer staged the durable record. Visibility begins on database commit. Simulator recording can be delayed. |
| `business_id` | UUID of the owning business |
| `aggregate_type`, `aggregate_id` | `valet_session` and the session UUID, respectively. This already identifies the session. |
| `correlation_id` | Session UUID for lifecycle tracing |
| `source_system`, `is_synthetic` | `valetiq-backend` plus false, or `valetiq-simulator` plus true |
| `payload` | Allowlisted object for the event type |

No producer currently supplies explicit causal links. Introduce a cause identifier only when a producer can establish it. Kafka timestamps, Bronze ingestion timestamps and Spark batch processing duration are separate measurements. Offset-aware timestamps are required and recording cannot precede occurrence. The relay and sink reject unsupported versions and invalid event types, identifiers or payloads. Add fields only with coordinated reader rollout because current v1 readers reject unknown keys. A breaking change needs a version bump, a reader deployed before the writer, and a replay plan. Preserve v1 readers throughout the relevant retention horizon.

### Event inventory

Every row uses v1, the owning business and valet-session UUID in the envelope, the aggregate UUID as its Kafka key, and the **business-internal** privacy classification. Producer projection excludes ticket codes, customer and vehicle identifiers, arbitrary comments and reasons, and media/authentication material. Audit details remain governed by the separate Phase 3 audit policy.

| Event type | Trigger and producer | Required payload | Optional payload |
| --- | --- | --- | --- |
| `vehicle.requested` | Lifecycle accepts QR or desk intake | — | vehicle size, recognized channel |
| `valet.assigned` | Lifecycle assigns collection or retrieval, or sessions API retries an assignment | valet ID, assignment type | assignment ID, estimated duration in seconds |
| `vehicle.received` | Lifecycle confirms authorized collection | valet ID | — |
| `vehicle.inspected` | Lifecycle records collection inspection | existing damage flag | photo count, fuel percentage |
| `vehicle.assigned` | Lifecycle allocates or overrides a space | facility and space IDs, or old and new space IDs | allocation method, distance in metres |
| `vehicle.parked` | Lifecycle confirms parking | facility and space IDs | valet ID |
| `retrieval.requested` | Lifecycle accepts retrieval | trigger code | cancelled reminder count |
| `retrieval.started` | Lifecycle enters retrieving | — | valet ID when a valet performed the action |
| `vehicle.ready` | Lifecycle confirms readiness | — | valet ID, actual retrieval duration in seconds |
| `vehicle.handed_over` | Lifecycle verifies authorized physical handover | — | released space ID, override flag, total parking duration in seconds |
| `session.updated` | Lifecycle applies administrative updates | — | — |
| `session.cancelled` | Lifecycle cancels the session | — | — |
| `review.submitted` | Customer or feedback API persists review | review ID, overall rating | wait rating, sentiment label |
| `tip.submitted` | Feedback API persists tip | tip ID, valet ID, amount | payment method code |

QR resolution and intermediate retrieval progress do not emit durable analytical events. Staff availability and facility capacity currently have no durable event contract. The research-only `vehicle.parking_started` record has no equivalent business transition and stays in the research export. New canonical simulator exports retain original logical event IDs and split simulated late occurrence from recording time. Older data can be joined to historical sessions for business IDs and normalized with `data_generation.event_export.normalize`. Its historical timestamp represented recording time for injected late records, so their original occurrence cannot be recovered from that projection alone.

## Relay and Kafka

The relay claims up to 32 rows in a short transaction using `FOR UPDATE SKIP LOCKED`. Each worker claims only the earliest unresolved row per aggregate, with a 60-second fenced lease. A second transaction updates publication or retry metadata only when the claim token still matches. Kafka traffic runs between the two transactions. Network retries use exponential backoff of 2 to 300 seconds. Invalid persisted envelopes are retained in PostgreSQL with a terminal diagnostic and available for reviewed repair. An expired claim is recoverable. An acknowledged message can be delivered twice if the process dies before PostgreSQL records the receipt. The design provides at-least-once delivery for valid, retryable records.

The producer applies `acks=all`, Kafka producer idempotence, LZ4 compression, a 10 ms linger, a 12-second delivery timeout and a 5-second connection setup timeout. Per-record success callbacks supply the broker topic, partition and offset. A missing callback, enqueue failure, timeout, or failed callback leaves the event unpublished. A flush only drives callbacks. Kafka idempotence covers the producer's own retries and does not cover a new worker replaying a logical event.

The default local topic is `valetiq.operations.events`, with three partitions, seven-day time retention and replication factor one. Compose creates it explicitly and disables automatic creation. Broker storage is a dedicated volume. The optional broker has a private listener at `kafka:9092`. Single-broker replication factor one provides no broker or disk redundancy. A production rollout requires independently provisioned Kafka with authenticated private listeners, ACLs, multiple brokers, replication factor at least three and min ISR at least two. Partition count changes can remap keys and should be coordinated with a drain or topic cutover.

All records for a session route to the same partition. Kafka ordering is per partition by append offset. Application ordering across different sessions is unspecified. Replay, lease-expired workers and repaired historical events may append older occurrences later. Consumers use event time for analytics and Kafka offset for ingestion lineage. Spark derives its own consumer groups and uses checkpointed offsets rather than Kafka consumer commits. Reconciliation uses an ephemeral independent consumer and reads exact receipt offsets.

### Legacy outbox and spool

Pending `event_version: "1.0"` rows adapt using `occurred_at`, the original database creation time and original event ID, with the same payload privacy projection. The adapter uses the session UUID as the correlation ID so historical and current events can be traced together. The migration leaves historical published timestamps and spool files in place. Historical rows with a publication marker and no receipt are uncertain. Preserve them until they have been inspected, and export them from PostgreSQL through the legacy adapter for replay to an isolated topic. Compare IDs against any available prior Kafka or spool data. Never reset the entire published set or assume the spool proves broker delivery. The current relay has no spool writer.

## Storage, late arrivals and recovery

Spark 3.5.5 reads binary keys/values and Kafka metadata using the matching Scala 2.12 Kafka connector. The default mode is an ongoing five-second micro-batch query using up to 1,000 input offsets per trigger. Available-now is the finite run mode. Driver-side validation and SQLite form a compact, single-writer local sink. Bronze, Silver and quarantine commit together before Spark completes the batch. This avoids partial publication across layers and requires no additional analytical server. The sink and checkpoint share one persistent volume and should be backed up together while stopped. Use a local Docker volume with POSIX locking. Phase 5 needs partitioned storage and a scale-out sink before increasing the cluster footprint.

| Layer | Grain and retention |
| --- | --- |
| Bronze | One row per topic, partition and offset. Stores the original bytes for schema-valid messages, SHA-256, Kafka time, ingestion time and disposition. Local retention lasts until reviewed archival or removal. |
| Silver | One canonical event per event ID, typed IDs/version/classification and normalized UTC timestamp text. Traceable to the first accepted Bronze offset. Separate views expose operational and synthetic records. |
| Quarantine | One record per rejected offset with a reason code, safe version and correlation ID when available. It joins to Bronze for ingest metadata and digest. Malformed or schema-invalid bytes can carry secrets, so only the Kafka offset and digest remain after broker retention. |

Incoming records are checked against the canonical aggregate key. Identical event IDs and content at different offsets count as duplicates. Different canonical content under a previously accepted ID is quarantined. Sink identity survives driver restarts without a watermark. Valid late records, even months old, enter Bronze and Silver. Phase 4 publishes no finalized event-time windows and therefore applies no lateness cutoff. Phase 5 can select and measure a watermark for business aggregates separately.

The checkpoint resumes previous source offsets. A new checkpoint starts at the earliest retained Kafka offset. Missing retained offsets fail the query and require a reviewed restore or replay. Use a new volume and checkpoint for a different topic, broker incarnation or incompatible query. Do not reuse a store with a recreated topic whose offsets restart at zero. An intentional same-topic checkpoint rebuild may re-read retained records, with the existing sink deduplicating offsets and events. Preserve both checkpoint and store before making changes.

## Observability

The authenticated platform health endpoint combines database counts with bounded-age relay and Spark snapshots. Logs record counts and technical failure codes without raw messages. The local stack runs one relay heartbeat writer. Additional workers can claim disjoint rows and need separate snapshots for per-worker status. Spark reports batch counts, storage processing duration, checkpoints and observed Kafka offset progress. An outbox backlog is a PostgreSQL count. Kafka lag must be calculated per partition from the latest and processed offsets. Cross-service freshness measurements assume synchronized clocks. See the deployment guide for live inspection and recovery commands.
