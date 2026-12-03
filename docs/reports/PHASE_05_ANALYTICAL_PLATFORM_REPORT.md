# Engineering Phase 5 analytical platform report

## Executive summary

Phase 5 connects the approved Phase 4 stream to a PostgreSQL analytical warehouse, a private Airflow runtime, tenant-scoped analytics APIs, and a refreshable Power BI source. A completed QR-to-review lifecycle traversed the operational database, transactional outbox, Kafka, Bronze, Silver, Gold, the API, and the BI export in a disposable Compose project. A retained historical cohort changed exactly once when a delayed event arrived. A blocking quality failure and a terminated PostgreSQL publication connection each preserved the preceding committed publication.

Power BI Desktop could not be confirmed on the workstation from its executable, uninstall records, or installed package listing. The CSV refresh source was exercised. Creating a PBIX or PBIP and verifying the measures, rendering, filters, and refresh inside Desktop remain pending.

## Preflight and audit disposition

The physical engineering worktree was `C:/Users/adwai/OneDrive/Documents/LPU/ValetIQ`, on clean `refactor/valetiq-improvements` at `3ef7d8f8fa9b9bd735f17cd919a749a106333aea`. The Phase 4 report and checkpoint, original audit, stream store and schema contract, synthetic generator, legacy Spark batch jobs, Gold Parquet model, Airflow DAG and Compose service, analytical views, NLP report, exporter, DAX, and API routes were reviewed before implementation.

Antigravity’s separate `ValetIQ-ui` worktree was on `ui/phase-01-design-system`. It had existing changes at preflight and advanced independently during verification. No Phase 5 files were written there. Verification used disposable Docker projects and volumes and a separate synthetic output directory. The engineering checkpoint remains the branch HEAD.

| Audit finding | Phase 5 disposition |
| --- | --- |
| P4 · Airflow incomplete | The previous DAG ran research transforms from a standalone configuration with incomplete metadata wiring. A scheduled publisher now runs from a pinned image through LocalExecutor with private PostgreSQL metadata, scheduler health and a localhost UI. |
| P5 · Disconnected data | Phase 4 already delivered PostgreSQL outbox events through Kafka into canonical Bronze and Silver, with quarantine, duplicate protection and late-event acceptance. Phase 5 consumes that Silver sink and allowlisted PostgreSQL projections in the Gold publication workflow. |
| P5 · Unsafe overwrite and weak quality | Phase 5 builds and validates one SQL transaction. Blocking checks abort the Gold changes and cursor advance. The research Parquet jobs remain outside operational publication and keep their legacy overwrite behavior. |
| P5 · Incremental and late processing | A cursor anchored by canonical event UUID advances atomically with Gold. SQL views recalculate observed metrics from facts. Historical reload is an idempotent scan of retained canonical Silver. |
| P6 · BI disconnected | SQL serving and an operational-only CSV export now share the warehouse. Model relationships, DAX, report layouts, and refresh steps are supplied. Desktop artifact verification is pending. |
| Q1–Q3 · Verification, documentation and dependencies | The disposable verifier exercises the real app, PostgreSQL, Redis, broker, Spark and Airflow. CI has a manual analytical verification job. Runtime versions and commands are recorded. Remote CI and a current full advisory and image scan were not run. |

## Architecture and model

SQLite remains the Phase 4 deduplication and checkpoint-adjacent event store. PostgreSQL `dw` provides typed analytical tables, date-aware SQL, percentiles and query indexes. The shared local PostgreSQL instance keeps app service discovery and the warehouse transaction simple. Dedicated metadata PostgreSQL isolates Airflow scheduler state. Parquet remains an offline research format, and MinIO is unnecessary for this publication path. The warehouse does not require Delta Lake.

| Dataset | Exact grain |
| --- | --- |
| Bronze | Kafka topic, partition and offset. Stores digest, disposition, UTC ingestion, broker time and raw bytes where privacy permits. |
| Silver | One accepted stable event UUID with v1 schema, source, UTC occurrence and recording times, and first Bronze coordinate. |
| Gold event | One canonical event UUID, with source and Kafka lineage. |
| Session / session metrics | One source and session UUID. Operational snapshot milestones have Silver event-time precedence. Synthetic session metrics derive from canonical synthetic events. |
| Parking | One operational parking assignment UUID, with physical space and tenant. |
| Workforce | One operational workforce assignment UUID, with task, tenant, and opaque staff ID. |
| Reviews | One operational review UUID and at most one per session. Five customer-provided ratings. |
| Capacity | One latest sample per physical facility per UTC hour. |

Business, facility, space and staff dimensions use stable operational UUIDs and Type 1 updates. Date, hour, status and category come from typed facts or the BI date table. Unknown facility and missing milestone duration stay null. Facility links provide reference data. They do not multiply physical-capacity facts. The default operational API and BI export exclude synthetic research rows. The verification fixture uses disposable database, topic, and volume boundaries. Controlled replay keeps its isolated topic and storage. Backfill preserves source origin.

Retrieval is observed request-to-ready duration for eligible uncancelled sessions, in seconds. SLA is 300 seconds, with missing durations excluded. SQL computes continuous median, P90 and P95 over eligible rows. Capacity is sampled physically and usage is reconstructed from retained operational assignment intervals. Tenant usage is clipped to the requested window. Utilization is occupied divided by allocatable physical spaces. Workforce reports task activity and current staffing availability, with no attendance or worked-hours estimate. Feedback contains ratings and retrieval associations. Protected text and unverified sentiment are excluded.

See the [architecture](../architecture/ANALYTICAL_PLATFORM_ARCHITECTURE.md), [ADR](../architecture/decisions/0007-postgresql-analytical-publication.md), and [warehouse model](../database/ANALYTICAL_WAREHOUSE_MODEL.md).

## Publication, quality and orchestration

Silver ingestion uses insertion order and verifies its previous event UUID anchor. Each run reads one SQLite snapshot and one repeatable PostgreSQL snapshot. The latter reads operational projections, inserts or changes facts, updates the cursor, evaluates checks, and publishes successful run metadata in one transaction. Operational extraction uses bounded columns and change-only upserts where mutable, but scans the projections each run. BI export reads one repeatable warehouse snapshot and replaces its generation pointer only after all CSV files are written.

The ledger retains dataset, topic, processing run, severity, counts, timings, and reconciliation evidence. Primary and foreign keys, check constraints, and SQL assertions cover grain, tenant consistency, timestamp ordering, source, valid ratings, and overlapping holds. Missing lifecycle data, overdue confirmed receipts and capacity discrepancies are warnings with counts. Source-specific event freshness and publication age are separate. The reconciliation inventory distinguishes committed-but-unconfirmed outbox work, terminal failures, legacy markers, quarantined records, duplicates, validated rows, and published Gold. The Phase 4 broker verifier additionally compares each lifecycle receipt to the broker message and Bronze digest.

Airflow runs a finite warehouse task every 15 minutes in UTC. Logical intervals schedule attempts. The ingestion anchor selects input. Concurrency is one active run, catch-up is off, and a failed task retries twice with two minutes between attempts. Manual `backfill` rereads retained canonical Silver without moving the checkpoint backward. Long-running Spark remains independent. Private Airflow `/health`, metadata states, and the run ledger establish scheduler and worker execution. Direct API consumers use published SQL and see the last valid publication during a quality failure.

The verified Airflow container reported Airflow 2.9.2, Python 3.11.9, Psycopg 3.2.6, and psycopg2 2.9.9. The optional Docker runtime extends the pinned Airflow base, uses its psycopg2 driver for the metadata database, and uses Psycopg 3 for the warehouse. Data services retain Kafka 3.7.2, Spark 3.5.5, PostgreSQL 15 and Redis 7. The initial Airflow image build timed out on a package download. Retrying with a longer pip timeout succeeded. Combined service startup initially timed out. Staging the operational/streaming startup ahead of the separate Airflow service allowed the verifier to complete those checks.

## End-to-end evidence

Disposable project `valetiq-verify-d10494d670` ran the security-enabled stack. The journey used customer QR access, valet collection and inspection, parking, customer retrieval, ready confirmation, staff-authorized OTP handover, and a five-dimensional review.

| Check | Observed result |
| --- | --- |
| Operational identifiers | Business `3b97ac33-9d88-42bd-b821-ac50ee72df28`, session `2a516ec1-6395-4f33-b670-c12b1901928e`. |
| Outbox → Kafka → Bronze → Silver | 12 committed events, 12 confirmed broker receipts, 12 validated Bronze records, 12 Silver UUIDs, zero discrepancies and zero lifecycle quarantines. |
| Gold → API | 12 event rows, one completed session, one parking interval, two completed workforce assignments, one review with rating 5, one eligible retrieval. |
| Measured session | 2.479640 seconds request to handover, 1.634729 seconds confirmed parking to handover, 0.487213 seconds retrieval request to ready. Values reflect the fast scripted journey. |
| Physical capacity | One observed facility sample with two available and two allocatable physical spaces after handover. |
| API boundaries | Unauthenticated reads returned 401, valet reads returned 403, another business could neither read those records nor request synthetic analytics. Stable review ordering, offset handling, empty states, and source exclusion were exercised. |
| BI reconciliation | The operational export contained the same completed session UUID and exact retrieval duration shown by the API. The first publication run was `5ec3602a-b6b7-4726-bc81-5441a0bb4ee5`. |
| Duplicate and quarantine | Synthetic Kafka burst added 120 valid unique events, one duplicate and one quarantine. Operational metrics remained one completed journey. |
| Historical late event | A synthetic retrieval-start cohort dated 30 days earlier was first published with one request and zero eligible measurements. Sending the ready event twice changed the cohort to one eligible retrieval, 240 seconds and within SLA, with a single corresponding Gold event. Backfill preserved the result. |
| Failed extraction and DQ gate | A missing SQLite source and a cross-tenant event injected into a disposable SQLite backup each failed. The prior warehouse and API remained available. |
| Interrupted publication | The verifier terminated the disposable warehouse connection after staging changes but before commit. A concurrent reader saw the prior publication. The next run recorded interruption and recovered. |
| Controlled replay | 25 retained events replayed through Kafka and Spark available-now into a separate topic and storage. The authoritative publication cursor remained on its configured topic. |
| Seeded research | Separate project `valetiq-research-7d2fdd68` acknowledged 648 canonical messages, retained one duplicate in Bronze, and published 647 Silver and Gold events, all synthetic. Gold served 62 completed sessions with measured retrievals and two incomplete sessions. The raw generator marks those two cancelled, but emits only their request events. The first shell poll required corrected PowerShell quoting, and the retained Gold query passed with the event-based outcome expectation. |
| Airflow | DAG import passed. The UI reported healthy scheduler and metadata. LocalExecutor published the manually triggered run. A deliberately damaged disposable cursor produced a task retry, and restoring the cursor resulted in one successful Airflow backfill. |

The final disposable run exited successfully with 14 PostgreSQL and Redis integration tests passing in 99.95 seconds. A second project, `valetiq-verify-1829b1073f`, independently exercised the completed lifecycle, source isolation, failed publication, controlled replay and scheduled runtime, and passed the same integration suite in 95.56 seconds. The combined local backend and stream contract suite passed all 24 tests in 55.82 seconds. Compose configuration and Git whitespace checks passed.

## Local performance

Docker reported 12 vCPUs and 7,980,908,544 bytes of RAM. Spark uses two local threads and a 1 GiB driver heap. The broker uses a 512 MiB heap. Each result below is an observed local sample with one operational tenant journey and small synthetic input. No enterprise throughput or sustained load extrapolation was made.

| Workload | Inputs | Measured elapsed | Quality checks |
| --- | ---: | ---: | ---: |
| First publication including DDL | 12 Silver rows | 0.665 s | 0.026 s |
| Warm, unchanged | 0 new Silver rows | 0.083 s | 0.021 s |
| Warm, incremental | 120 new Silver rows | 0.080 s | 0.018 s |
| Warm, full retained replay | 132 Silver rows read | 0.075 s | 0.017 s |
| Historical ready correction | 1 new Silver row, 1 duplicate receipt | 0.075 s | 0.022 s |
| Research-only initial publication | 647 Silver rows | 0.495 s | 0.026 s |

The historical SQL retrieval rollup executed in 2.935 ms and demand in 1.085 ms, with planning time of 5.910 ms and 2.747 ms respectively. One analytics endpoint call through the local HTTP gateway took 62 ms. PostgreSQL warehouse table and index bytes totaled 671,744 after the 132-event run. SQLite occupied 192,512 bytes after the subsequent historical correction. The initial operational BI CSV generation occupied 4,513 bytes. Cold image pulls, scheduling delay, storage growth and concurrent-user load are outside these timings.

## Delivery and remaining verification limits

- The business analytics and feedback contracts include UTC filters, tenant authorization, unit definitions, missing data and publication state. Current analytics excludes synthetic data by default. [API contract](../api/PHASE_05_ANALYTICS_CONTRACT.md)
- The Power BI source is refreshable as generation-based CSV. PostgreSQL also exposes the same analytics through SQL views. The report guide covers import, relationships, DAX, seven report pages, tenant sharing and reconciliation. Desktop artifact creation and verification are pending. [Power BI guide](../../analytics/power_bi/POWER_BI_DASHBOARD_GUIDE.md)
- The seed-42 research demo generates 64 sessions, 710 pre-normalization simulator events and 25 reviews. Its canonical event export uses the existing Phase 4 contract. Its generated statistics stay in the demo output directory, preserving the tracked large-research statistics. The demo warehouse supports event-derived session and retrieval metrics. Warehouse review ratings, staff and facility facts draw from operational projections.
- Historical facility blocks and capacity before the first observation are unavailable. The late-event test corrected an existing historical retrieval and verified delayed demand placement. Historical physical occupancy was verified from the real operational parking interval. A separate late operational parking mutation and multi-facility capacity stress test remain unmeasured.
- The interrupted connection exercise verified transactional rollback. Independent warehouse failover is unavailable because the local warehouse shares PostgreSQL with the operational schema. A full warehouse backup and restore exercise across checkpoints and retained capacity snapshots remains pending.
- CI workflow changes and local regression results are available. Remote Actions, dedicated venue BI RLS, reviewed production service accounts, and a full dependency and container advisory scan remain pending. [Deployment runbook](../deployment/ANALYTICAL_STACK.md)

## Files and handoff

- Warehouse schema, snapshot SQL, serving views, publisher, versioned BI exporter and disposable end-to-end verifier.
- Backend analytical routes and contract, platform health extension, source-filtered legacy summaries.
- Airflow DAG and Dockerfile, optional metadata service, environment settings and manual CI job.
- Synthetic demo settings and scoped statistics output, BI connection guide, semantic model, DAX, report layouts and SQL checks.
- Architecture, ADR, warehouse model, deployment documentation and this report.

The tracked diff covers 14 existing files with 309 insertions and 187 deletions, plus 15 new files. All changes are unstaged. The streaming runtime, event contract and application lifecycle were preserved. Phase 6 can use occurrence, recording and ingestion time to define point-in-time availability, incorporate only decision-time inputs, and keep retrospective Gold facts separate from features.

Recommended commit message `feat(analytics): publish validated warehouse facts and refreshable BI data`.

