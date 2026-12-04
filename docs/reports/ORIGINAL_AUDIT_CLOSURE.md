# Original audit closure review

The approved checkpoints are merged. Gate 2 findings are recorded in the [integration report](FINAL_INTEGRATION_GATE_02_REPORT.md). The table below preserves the historical audit assessment.

The evidence below comes from the phase reports unless marked as a new Phase 7 check. “Verified historically” applies to the stated scope and configuration. Integrated release verification remains open for every finding from the [original audit](../audits/REPOSITORY_AUDIT.md).

| Finding | Original severity | Implementation and evidence | Status and remaining risk |
| --- | --- | --- | --- |
| D1 · Production secrets | High | Production overlay requires secrets. Phase 2 exercised missing and development signing secret rejection. | Verified historically. Recheck current overlay, production origin and secret grants on candidate. |
| D2 · Migrations | High | Alembic is schema authority. Phases 2–4 exercised fresh upgrades, supported adoption, failure gating and rollback. | Verified historically. Original UUID SQL conversion remains unverified and unsupported in place. |
| D3 · Guest packaging | High | Customer build shipped with FastAPI. Phase 2 Chrome deep-link reload passed. | Verified historically. Integrated secured frontend packaging remains open. |
| D4 · Android inputs | High | Phase 1 restored the runner and built a debug APK. Phase 7 found the committed frontend omitted the Crew media service because of an ignore rule. An isolated repair passed analysis, tests and debug build. | Reopened on the frontend checkpoint. Commit the reviewed source repair and verify the candidate APK and runtime. |
| D5 · Network and persistence | High | Loopback gateway, private service networks and distinct volumes. Phase 2 restore and dependency recovery passed. | Partial. Production TLS, external grants and combined state recovery remain open. |
| D6 · Container inputs | Medium | Explicit image inputs and generated-file exclusions. Phase 1 inspected context and built clean images. | Verified historically. Repeat image build and layer inventory with final inputs. |
| S1 · Tenant scope | High | Live actor and facility-link authorization. Phase 3 PostgreSQL tests exercised cross-tenant denial and shared scope. | Verified historically. Repeat candidate contention and browser tenant-switch checks. |
| S2 · Realtime auth | High | Expiring, one-use WebSocket tickets. Phase 3 exercised expiry and replay. | Verified historically at service level. Candidate client connection and reconnection remain open. |
| S3 · Private media | High | Scoped upload and retrieval, format validation and private caching policy. Phase 3 exercised authorized and denied reads. | Verified historically. Device camera, per-tenant cleanup and retention remain open. |
| S4 · Handover authority | High | Guest credential permits viewing and code access. Assigned staff or scoped override controls physical release. Phase 3 recorded OTP negatives and an override audit. | Verified historically. Repeat against final clients and database. |
| S5 · Concurrent effects | High | Venue locking, active uniqueness, durable reminder claims and guarded transitions. Phase 3 exercised concurrent transitions and retries. | Verified historically. External notification delivery is outside the implementation. |
| S6 · Redis behavior | Medium | Readiness probes shared Redis. Rate limiting is atomic and fails closed. Phase 2 exercised recovery. | Verified historically. Repeat candidate outage and reconnect. |
| P1 · Relay acknowledgement | High | Per-event broker receipts, retries and fenced claims. Phase 4 reconciled outage backlog and redelivery. | Verified historically. At-least-once delivery requires downstream deduplication. |
| P2 · Event envelope | High | Versioned canonical normalization and quarantine. Phase 4 exercised invalid, duplicate and late events. | Verified historically. Recheck final publisher and replay scope. |
| P3 · Kafka and Spark | High | Private broker, declared connector and checkpointed stream. Phase 4 exercised broker persistence and checkpoint restart. | Verified historically. Single broker and local sink limit availability and scale. |
| P4 · Airflow | High | Phase 5 records PostgreSQL metadata, scheduler, finite publication and retries/backfill. | Historically verified from local source. Committed checkpoint and restart regression pending. Spark runs independently. |
| P5 · Gold publication | High | Phase 5 records transactional publication, late corrections and retention of the prior snapshot on failure. | Historically verified from local source. Candidate reader consistency, coordinated backup and restore remain open. |
| P6 · Power BI | Medium | Phase 5 reconciled and refreshed a CSV source and documented the semantic model and DAX. | Historical partial result. Desktop opening, rendering, filters and refresh were unevaluated. Closure retires this deliverable. |
| M1 · Demand labels | High | Phase 6 records point-in-time labels and purged splits with baseline comparisons. | Research verified historically from local source. Mature venue calibration remains unmeasured. |
| M2 · ETA feature parity | High | Phase 6 records corrected held-out evaluation and configured travel-rule serving. | Research verified historically. Learned ETA has no approved serving parity or deployment. |
| M3 · Model evidence | Medium | Phase 6 records seeds, split provenance, repeat fit and artifact hashes. | Partial. Preserve manifests and reproducible inputs in the approved checkpoint and rerun. |
| M4 · Optimization | High | Phase 6 records bounded hypothetical and read-only shadow results with authoritative transactional assignment. | Partial. Concurrent shared-facility shadow checks and fairness remain open. Surge collection wait worsened from 362.22 to 986.95 seconds in simulation. |
| F1 · Command reliability | Medium | Frontend reports describe scoped data, reconnection and Gate 1 browser regression. | Historically verified in limited scope. Final Observatory, Analytics and Intelligence integration pending. |
| F2 · Guest reliability | Medium | Frontend reports describe ticket recovery and secured registration and retrieval. | Historically verified in limited scope. Candidate browser and realtime acceptance pending. |
| F3 · Crew reliability | High | Frontend runtime report describes secure storage, realtime, GPS and photo upload on API 36 emulator with local fixes. | Partial. Fixes lack a committed acceptance baseline. Physical camera, real GPS and cellular recovery remain open. |
| Q1 · Regression coverage | High | Database, streaming, analytical and browser suites exist. Earlier phases record local execution. | Partial. Clean integrated run and remote CI execution remain open. |
| Q2 · Documentation | Medium | Versioned operations, event, analytics and intelligence contracts exist. | Partial. Candidate README, architecture, capstone and packaging require an exact integrated source baseline. |
| Q3 · Dependencies | Medium | Lockfiles and runtime pins exist. Phase 3 reports a dated backend image dependency scan. Phase 7 npm audit found high Vite and moderate esbuild issues in both frontend lockfiles. | Open. Current candidate Python, Flutter and OS image advisory coverage is incomplete. New host Python consistency check failed in the shared Anaconda installation. |

## Gate 2 closure updates

- D1 through D6. Verified production configuration rejection checks, scoped loopback binding, clean web and Android package builds, PostgreSQL migration and backup/restore. Original UUID layout conversion remains outside this deployment.
- S1 through S6. 14 actual PostgreSQL and Redis cases passed, including tenant and assignment scope, private media, handover safeguards, concurrency, token races and socket controls. Real UI and outage evidence are in the Gate 2 report.
- P1 through P5. Disposable Kafka/Spark recovery and warehouse/Airflow suites passed. The final Android journey reconciled all 12 events through Gold.
- P6. The portable CSV export matches warehouse SQL and the live analytical API. The historical Desktop finding was retired from current scope at closure.
- M1 through M4. Reconciled archived manifests and corrected the displayed surge direction and policy labels. Learned models remain research-only, and optimization remains advisory.
- F1 through F3. Command, Guest and Crew completed a real controlled journey. Physical devices and the explicitly scoped browser checks in Gate 2 remain open.
- Audit scope. npm and Python package results are advisory database checks. Container OS scan and hosted workflow execution remain open.
