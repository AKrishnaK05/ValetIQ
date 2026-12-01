# Engineering Phase 4 event streaming report

## Executive summary

The implementation links the operational outbox to a private Kafka topic and a checkpointed Spark query. Per-event broker acknowledgements replace the previous optimistic publication marker. Operational and generated events use the same versioned contract. The local analytical sink retains source offsets, validated records and quarantine metadata with durable duplicate protection. The optional stack preserves the Phase 3 API and post-commit WebSocket delivery model.

The interrupted implementation was recovered as unstaged changes on the engineering branch. The configured Spark 3.5.5 image built with dependencies downloaded inside Docker. The resumed verifier completed the full lifecycle, failure recovery, checkpoint restart, benchmark and replay in a single disposable project with exit code 0.

## Baseline and audit comparison

Preflight was run in `C:\Users\adwai\OneDrive\Documents\LPU\ValetIQ`, on the clean `refactor/valetiq-improvements` branch at Phase 3 checkpoint `84ec172c73ab196b3da788c04a232e7cb5d3a914`. Phase 2 checkpoint `c80256a` established migrations and the disposable PostgreSQL/Redis verifier. The frontend worktree was a separate physical path on `ui/phase-01-design-system` at `7ccaf327`. No branch changes, staging, commits, pushes or merges were made.

The Phase 2 and Phase 3 reports establish the migrated operational stack and Phase 3 authorization, custody locking, reminder reliability and post-commit realtime. The Phase 3 baseline reports 11 backend and 14 PostgreSQL/Redis tests. Phase 4 reviewed the outbox writer, lifecycle and feedback producers, relay and spool, Spark defaults, simulator event generator, batch Bronze/Silver/Gold steps, Compose and integration fixtures.

| Audit item | Checkpoint baseline and Phase 4 change |
| --- | --- |
| P1 | Relay held a database transaction across network work and advanced publication after enqueue/spool. Phase 4 uses short fenced claims, per-event callbacks, durable receipts and retry schedules. |
| P2 | Operational envelopes used `occurred_at`; the simulator and Spark expected a different timestamp and metadata shape. A common v1 validator now serves writers and readers, with a legacy outbox adapter and a separate canonical synthetic export. |
| P3 | Kafka advertised localhost and the checked-in Compose stack had no relay or Spark workers. The explicit `streaming` profile supplies a private Kafka listener, topic initialization, deployed worker commands and persistent volumes. |
| P5, live ingestion | The batch path ingested research datasets and Spark emitted aggregate files. Phase 4 implements a separate live Bronze, Silver and quarantine store with offset lineage. |
| Q1–Q3 | Phase 3 already verified the database and security path. Phase 4 adds fast contract and sink tests, a detached streaming verification job, pinned primary runtime dependencies and deployment and API handoffs. External advisory and complete image scans remain open. |

The [architecture and inventory](../architecture/EVENT_STREAMING_ARCHITECTURE.md) define time semantics, every event type and its payload, Kafka partitioning and delivery, privacy, deduplication, late arrivals, checkpoints, storage, monitoring and replay. The [deployment guide](../deployment/EVENT_STREAMING_STACK.md) documents startup and isolated recovery. The [frontend handoff](../api/PHASE_04_DATA_PLATFORM_CONTRACT.md) defines version 1 of the platform health response.

## Implementation decisions

- PostgreSQL changes and outbox inserts share a transaction. Migration `0005_event_delivery` adds claim fencing, retry metadata and Kafka receipt coordinates. Historical markers remain intact and are classified as unconfirmed.
- Three Kafka partitions use the session UUID as key. Delivery is at least once for valid retryable events, and broker idempotence does not close the crash window between acknowledgement and recording the receipt.
- Spark processes an ongoing five-second micro-batch query by default. Available-now reads an isolated replay stream to completion. Bronze identifies Kafka records by offset and Silver persists one event per UUID. Both share a local SQLite transaction with quarantine, so sink retries can be reconciled without a time-limited deduplication window.
- Valid late events keep their original occurrence and recording timestamps. Phase 4 has no finalized business window. Rejected bytes may contain secrets, so malformed events preserve coordinates and a digest and rely on restricted Kafka retention for original content.
- Synthetic generation preserves the existing research projections and seed behavior. The new canonical JSONL export distinguishes injected arrival delay from occurrence and keeps stable event IDs for duplicates. Source-specific views keep synthetic data out of operational freshness metrics.

## Verification and reconciliation

On resumption, Docker build record `kza8ok6oi4920ztrc5rmijcpm` showed a successful 11-minute 31-second build. The build installed its Java and Python dependencies, resolved the Scala 2.12 Spark Kafka 3.5.5 connector from Maven Central, and launched Spark with OpenJDK 17.0.21.1. The disposable project `valetiq-verify-4f4455fe9e` rebuilt the images using those dependency layers and passed 14 real PostgreSQL and Redis tests in 88.37 seconds. The subsequent outage assertion failed because the preceding integration tests had already published fixture events. The verifier now waits for fixture outbox rows to drain and checks the outage journey's receipt state by session, while separately checking the authenticated global backlog.

| Check | Actual result |
| --- | --- |
| Backend and Phase 4 fast tests | Latest combined run passed 24 tests in 46.16 seconds, including the existing backend suite, the seeded generator, contract validation, sink restart and deduplication, late and malformed data, privacy projection, platform authorization and transaction rollback. A malformed legacy event type now produces a controlled validation error so the relay can record a terminal failure and continue. |
| Real PostgreSQL and Redis | 14 passed in 121.63 seconds in `valetiq-verify-330d16642f`. The earlier operational verifier also completed readiness and WebSocket checks, Redis/PostgreSQL outages, backup restore and migration failure gating. |
| Images and Compose | Apache Kafka 3.7.2 became healthy, and explicit topic initialization exited successfully. The backend migration and application became healthy. The pinned Spark 3.5.5 image used OpenJDK 17.0.21.1 and the Scala 2.12 Spark Kafka connector. |
| Continuous consumption and checkpoint restart | Both synthetic workloads reconciled by broker offset and logical event UUID on the packaged Spark 3.5.5 runtime. The verifier stopped Spark before producing the second workload, replaced the container and reused the checkpoint and storage volume. |
| Controlled replay | A dry run validated 25 retained Bronze events and published zero. Explicit replay produced 25 broker acknowledgements. Spark available-now replayed all 25 to a separate topic and volume, with zero rejects or duplicates, then exited successfully. |
| Platform health authorization | The live gateway returned 401 without a credential, 403 for the assigned valet and 200 for the platform administrator. Outage counts matched the expected committed event inventory. |
| Relay claiming and lease recovery | Two live PostgreSQL connections tested the production claim statement in an isolated schema. A locked head was skipped, a second event for the same aggregate stayed blocked, the expired lease was reclaimed with the same event UUID, and the old claim token could not finalize publication. |
| Broker storage after replacement | The disposable topic retained latest offsets 513, 444 and 428 in partitions 0, 1 and 2 after replacement of the Kafka container using the same volume. |
| Relay runtime consistency | The built relay image reported CPython 3.11.13 and `pip check` found no broken requirements. |
| Compose and static checks | The application-plus-streaming and full profiles validated. Git diff whitespace checks passed. AST parsing passed for 107 Python sources. |
| Remote CI | Workflow changes are local. No GitHub Actions run was triggered. |

### Real QR-to-review reconciliation

Project `valetiq-verify-330d16642f` completed authorized QR resolution, registration, collection assignment, collection and inspection, parking allocation and confirmation, retrieval request and dispatch, retrieval progress and readiness, staff-authorized OTP handover, and review. The repeated retrieval and review requests returned 409. The test vehicle used the live backend, so its events were operational (`is_synthetic=false`). Generated dataset records carry the simulator source.

Kafka was stopped during the journey. PostgreSQL recorded 12 pending rows with no confirmed publication for the session. The oldest was 19.172 seconds old and one delivery attempt had failed at observation. The verifier killed the relay, replaced the broker using its volume, published the first pending event without saving its receipt, then replaced the relay and Spark. Reconciliation completed in 50.94 seconds from the start of recovery. The simulated acknowledgement without a saved receipt landed at partition 2 offset 2. The relay republished the same UUID at offset 3, which Bronze marked as a duplicate. The journey reconciled to 12 committed events, 12 saved broker receipts, 13 Bronze records, 12 operational Silver rows and zero quarantined lifecycle events.

The owning business UUID was `bf23132f-e865-4438-b91a-ab8453ea4121`. All receipts used topic `valetiq.test.valetiq-verify-330d16642f`, partition 2. The table lists each compared identifier and exact UTC event time on 2026-12-01. Reconciliation verified the canonical message against PostgreSQL at each receipt offset, compared the Bronze digest to the Kafka value and checked the Silver UUID, business, event time and operational classification. It returned no differences.

| Event | Event UUID | UTC time | Receipt offset |
| --- | --- | --- | ---: |
| Vehicle requested | `190fa514-14c5-4cf6-9144-adaaffedc97f` | 13:33:27.460074 | 3 |
| Collection assigned | `58043952-215f-43b7-886d-41836dc4d8df` | 13:33:27.470950 | 4 |
| Vehicle received | `132c1449-c176-4d0e-ac9c-a20be9c336e8` | 13:33:27.647947 | 5 |
| Vehicle inspected | `ac28d66d-dd4f-4bbb-afa5-01b3f837ebcf` | 13:33:27.648140 | 6 |
| Parking space assigned | `4e69e3e4-39f4-4aff-9354-f6367cde6508` | 13:33:27.648244 | 7 |
| Vehicle parked | `a35e48e0-1983-43f7-8bcb-221aa8a1237f` | 13:33:27.715907 | 8 |
| Retrieval requested | `d743f647-661b-4439-a3db-561af7bb3525` | 13:33:28.101663 | 9 |
| Retrieval assigned | `9e934e74-16b6-4871-a702-62c23e207af9` | 13:33:28.126156 | 10 |
| Retrieval started | `5c4bf1d6-5d43-472e-9767-3b1dbef04b2d` | 13:33:28.177827 | 11 |
| Vehicle ready | `a1435314-092e-44a7-9a42-53a6f81` | 13:33:28.244923 | 12 |
| Authorized handover | `ebdd0b48-09fc-46cf-9cda-18eb86d1ee4a` | 13:33:28.302284 | 13 |
| Review submitted | `fa6daddf-8ecb-4168-ac9e-7d2b7c48021d` | 13:33:28.335296 | 14 |

## Benchmark method

The verifier generates deterministic bursts of 120 and 1,200 logical synthetic records. Each adds malformed and duplicate inputs, and the 1,200-event workload republishes an event from the earlier checkpoint. It reports generated and transmitted message counts, bytes, generation and acknowledgement times, per-stage throughput inputs, Kafka-to-Bronze ingestion delay, restart catch-up time and final output counts. The setup uses three partitions, Spark local mode with two threads, a 1 GiB Spark driver heap, a 512 MiB broker heap and a Docker VM reporting 12 vCPUs and 7,980,904,448 bytes of memory. Burst rates describe those tests only.

The final run used the packaged Spark 3.5.5 runtime and Kafka 3.7.2 broker. Bytes are encoded Kafka message values. Generation and publication clocks include their respective setup and loop work. Kafka-to-Bronze delay runs from the Kafka timestamp to the batch ingestion timestamp. Catch-up includes process startup and receipt polling.

| Metric | 120-event warm burst | 1,200-event restart burst |
| --- | ---: | ---: |
| Logical events / Kafka messages | 120 / 122 | 1,200 / 1,203 |
| Message bytes | 59,079 | 586,607 |
| Generation time | 0.0377 s | 0.2316 s |
| Kafka acknowledgement time | 0.0369 s | 0.0539 s |
| Generation burst rate | 3,183 logical events/s | 5,181 logical events/s |
| Kafka acknowledgement burst rate | 3,306 messages/s | 22,319 messages/s |
| Mean / max Kafka-to-Bronze delay | 0.857 / 0.857 s | 29.858 / 34.699 s |
| Observed completion after submit or restart | 3.81 s | 35.97 s |
| Silver / duplicate / quarantine | 120 / 1 / 1 | 1,200 / 2 / 1 |

Spark reported 146.74 input rows/s for its final 205-row restart batch. The sink callback took 0.678 seconds, including source iteration and the SQLite commit. Both bursts accepted an event whose occurrence was 30 days before recording. The restart burst deduplicated a republication from the warm run. The synthetic bursts published directly to Kafka. The operational outage separately grew the PostgreSQL backlog to 12 and drained it to zero, with full reconciliation in 50.94 seconds. These measurements cover local bursts and observed recovery. Steady-state throughput and isolated invalid-message overhead remain unmeasured.

## Changed files and dependencies

- Backend model, frozen migration schema, migration integration assertion, event writer, platform health router, and transaction regression test.
- Shared event and status code, Kafka relay/replay/verification code, reconciliation utility, Spark query, durable sink and contract tests under `data_engineering/`.
- Simulator occurrence tracking and canonical export under `data_generation/`.
- Compose, environment example, Docker build context, backend and streaming Dockerfiles, pinned Maven resolver configuration, verification entrypoints, and CI.
- Architecture, two decision records, deployment guide, frontend contract, README and this report.

Streaming runtime adds confluent-kafka 2.8.2, Psycopg and psycopg-binary 3.2.6, typing-extensions 4.12.2, PySpark 3.5.5, Py4J 0.10.9.7, the matching Scala 2.12 Spark Kafka connector and OpenJDK 17. Broker release is Kafka 3.7.2. See the [Kafka image documentation](https://kafka.apache.org/37/getting-started/docker/) and [Spark 3.5 Kafka integration guide](https://spark.apache.org/docs/3.5.8/structured-streaming-kafka-integration.html).

Git reported 19 modified tracked files with 412 insertions and 273 deletions, plus 20 new source, test and documentation files. Changes are unstaged.

## Phase 5 handoff and limits

Carry the validated Silver event grain, operational filter and raw-offset lineage into Phase 5. Define aggregate windows and measured lateness before materializing reporting outputs. Design partitioned analytical storage, retention and backups once demonstrated workloads exceed the local sink. Gold warehouse, Power BI, Airflow production orchestration and ML retraining remain out of scope. Phase 6 should evaluate the distinct event-time and recording-time fields when constructing prediction features.

Initial image builds encountered Docker Hub DNS failures and PyPI timeouts. The later successful build resolved the dependencies inside Docker. First-time builds still depend on access to the upstream registries and mirrors.

Recommended commit message `feat(streaming): deliver operational outbox events through Kafka and Spark`.
