# ValetIQ capstone technical report

## Problem and motivation

A venue that sends vehicles to shared remote facilities must track who holds each vehicle, which space is reserved, and when a guest can safely collect it. ValetIQ explores how transactional custody, event-driven reporting, and bounded planning assistance can support that workflow. The academic evaluation uses reproducible synthetic data and controlled service experiments.

The design draws on transactional consistency for authoritative state, event sourcing techniques for replayable analytics, chronological model validation for time-dependent features, and paired discrete-event simulation for comparing policies under the same workload. The engineering reports describe how each method was applied to this project.

## Workflow and security

Guest opens the venue QR in a browser, registers a vehicle and receives a scoped ticket. Command tracks sessions, facilities and staff. Crew accepts the collection assignment, performs inspection, uploads private media, receives the vehicle and confirms parking. A retrieval request creates new work. After Crew marks the vehicle ready, Guest can display its pickup code, and assigned Crew can complete handover with it. A reasoned, PIN-protected override is audited. Guest can submit feedback after completion.

FastAPI enforces role, venue, facility and assignment scope. PostgreSQL transactions, locks and uniqueness constraints protect assignment and custody. Redis supplies rate limiting and realtime signals. Single-use expiring WebSocket tickets authenticate subscriptions and clients fetch current REST state after disconnects. Media reads require authorization and responses use private caching controls. [Phase 3 report](PHASE_03_SECURITY_REPORT.md)

## Data architecture

PostgreSQL commits custody and its outbox event together. A relay sends events to Kafka, records individual broker acknowledgements and retries unpublished rows. Spark Structured Streaming consumes Kafka into a checkpointed local sink. Bronze retains broker deliveries, including repeats. Silver deduplicates logical event identifiers and quarantines invalid data through the stream contract. The Phase 5 publisher builds typed PostgreSQL Gold tables and commits accepted quality checks and publication state together. Airflow schedules finite publication runs in an independent metadata database. Phase 5 reconciled the portable CSV export. Command provides the supported business analytics and feedback interfaces. [Phase 4 evidence](PHASE_04_EVENT_STREAMING_REPORT.md) · [Phase 5 evidence](PHASE_05_ANALYTICAL_PLATFORM_REPORT.md)

## Experimental methodology and results

The original historical dataset is synthetic. Phase 7 verified 120,928 session rows and 1,343,903 event rows from local Parquet footers. These counts describe data size. The corrected Phase 6 model study used a separate seeded cohort with 906 sessions and 9,144 unique canonical events, point-in-time feature availability, purged chronological splits and an independent earlier-origin fit. The primary held-out retrieval cohort included 232 completed retrievals. The target was elapsed seconds from retrieval request to vehicle ready.

The facility mean achieved **162.31 seconds MAE**, compared with **283.05 seconds** for LightGBM. Earlier favorable results used historical feature values that differed from available serving inputs, and the older demand targets used approximations and incomplete future windows. The corrected study supersedes those results as the current evaluation. Simpler demand baselines also performed better at some horizons. Trained models remain research-only. The operational linked travel estimate excludes queue and handover time and carries no validated interval. [Phase 6 methodology and results](PHASE_06_INTELLIGENCE_REPORT.md)

## Simulation and optimization

The simulation compared policies on paired pre-generated workloads across recorded scenario definitions and seeds. The 180 measured runs track intake and retrieval wait, retrieval tail latency, SLA compliance, queue lengths, workload and facility capacity. Under event surge, average collection wait increased from **362.22 to 986.95 seconds**. Under reduced staffing it increased from **365.53 to 697.53 seconds**. The experiment changes scheduling and retrieval priority together, so those outcomes cannot be attributed to the solver alone. They support retaining bounded advisory and shadow behavior. Existing transactions retain authority over assignment, reservations, custody and handover. [Simulation tables and configuration](PHASE_06_INTELLIGENCE_REPORT.md)

## Reliability evidence and limitations

Disposable historical runs exercised PostgreSQL migration and restore, secure custody, Kafka backlog recovery, Spark checkpoint recovery, and preservation of the preceding Gold publication during quality and transaction failures. Phase 7 fast regression on the committed Phase 4 source passed 24 tests. The [Gate 2 report](FINAL_INTEGRATION_GATE_02_REPORT.md) records current release verification and its limitations. Historical-data workload timings and physical Android validation remain outside the verified scope. Workstation experiments provide no commercial service validation. Future evaluation should focus on concurrent shared-facility fairness, live calibration, integrated recovery and realistic physical-device operation. [Phase 7 release evidence](PHASE_07_RELEASE_HARDENING_REPORT.md)

## Integrated academic release validation

Gate 2 used production web bundles, an API 36 emulator and a disposable PostgreSQL, Redis, Kafka, Spark and Airflow deployment. Command, Guest and Crew completed a synthetic custody session. Its 12 outbox identities reconciled through Kafka, Bronze, Silver and operational Gold, and its observed retrieval and all five feedback dimensions agreed across the warehouse API, SQL and portable CSV export. The transport offered at-least-once delivery, with durable logical deduplication downstream.

The new release results include 29 fast Python checks, 14 PostgreSQL and Redis integration checks, 15 Command and 11 Guest Vitest checks, seven Command and three Guest Playwright cases, and 17 Flutter tests. Streaming and analytical recovery suites passed after initial startup or readiness timeouts. The controlled environment verified neither physical Android sensors nor commercial-scale operation. [Detailed Gate 2 evidence](FINAL_INTEGRATION_GATE_02_REPORT.md)

## Team contributions

The README records the seven-member responsibility allocation. Adwaid Krishna K is Project Lead, and Madhav Hemakumar is Data Engineering Lead. Nitin Gupta’s assigned showcase scope covers the Data Platform Observatory, pipeline health monitoring, Airflow execution, warehouse publication status and data engineering support. Quality assurance is shared across the team. [Team contributions](../../README.md#team-contributions)
