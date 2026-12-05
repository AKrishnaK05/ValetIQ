# ValetIQ release acceptance matrix

The engineering and frontend sources are approved and integrated. RC1 was accepted for controlled academic use at `c86fe927e186c3097107c1cc022114ddc72dee8e`. Current closure scope includes built-in Command analytics and optional CSV exports. See the [Gate 2 report](FINAL_INTEGRATION_GATE_02_REPORT.md) for current results and release disposition. The following table records historical Phase 7 evidence.

| Capability | New verification | Historical evidence | Release status |
| --- | --- | --- | --- |
| Source reproducibility | Phase 7.1 clean engineering clone passed 29 fast tests, regenerated the research input and reproduced the primary model manifest and 180 simulation runs. | Phase 5 and 6 reports explicitly used scoped local inputs. Phase 7 used standalone engineering and frontend clones. | Engineering base identified. Evidence follow-up and final frontend checkpoint await approval. |
| Backend and stream contracts | 24 fast tests passed in 54.12 s on engineering Phase 4, and 29 passed in 60.42 s on local Phase 5–6 source. Tests use local fixtures and substitutes. Compose configurations checked as described in the report. | Phase 4 fast suite also recorded 24 passes. | Verified through fast tests in both scopes. Candidate run pending. |
| Deployment, migrations and restore | Phase 7.1 Docker and WSL inventory succeeded. Combined Compose config passed static validation on the engineering checkpoint. | Phases 2–4 exercised healthy images, migrations, supported adoption, backup restore, failure gating and transaction rollback. | Candidate actual-service run awaits approved inputs. Original UUID SQL conversion deferred by design. |
| Custody, media and security | Fast Phase 4 suite only. | Phase 3–6 real integration suites exercised actual PostgreSQL and Redis, custody, scope and replay controls. Gate 1 separately exercised real browser and REST clients. | Verified against actual services historically. Candidate journey and database reconciliation blocked. |
| Kafka, Spark and outbox | Fast Phase 4 contract coverage. | Phase 4 actual acknowledgement, broker outage, recovery, checkpoint, deduplication, quarantine, late events and replay. | Verified against actual services historically. Candidate run blocked. |
| Gold and tenant analytics | Contract and source review. | Phase 5 actual event reconciliation, backfill, late correction, quality failure and interrupted publication. | Verified historically from local source. Candidate reader and restore verification blocked. |
| Airflow | Runbook and source review. | Phase 5 actual scheduler, LocalExecutor, retry and backfill. | Verified historically from local source. Candidate restart and recovery pending. |
| Power BI | Standard Desktop executable path absent. | Phase 5 CSV refresh and reconciliation. | CSV verified historically. Desktop rendering was unevaluated and has been retired from current scope. |
| Dataset scale | Historical Parquet footer counts, storage and projected grouping benchmark verified. | Original generator metadata and Phase 4–6 smaller measured workloads. | Dataset inventory and direct Parquet reporting verified. Full historical warehouse publication and SQL reporting unverified. |
| Operational estimates | Phase 6 interface reviewed. Primary research model manifest reproduced from local source. | Phase 6 linked travel ETA, insufficient-history demand and no learned artifact in custody. | Verified historically from local source. Mature demand and calibration unverified. Learned serving deferred by design. |
| Optimization and simulation | All 180 local simulation replications matched prior non-timing outputs. | Phase 6 advisory dispatch and 180 simulation runs, including adverse collection delays. | Reproduced from local Phase 6 source. Concurrent shared-facility shadow and committed reproduction pending. Global optimization deferred by design. |
| Observability and failure isolation | Compose configuration and source review. | Prior service probes, backlog, quarantine, publication, quality and model response counters. | Candidate runtime and optional-service fault matrix blocked. |
| Command and Guest | Standalone checkpoint checks are tracked separately below and cannot validate final analytical integrations. | Gate 1 records mocked Vitest and Playwright and two actual backend browser scenarios with Crew REST. | Final integration, automated and manual UX acceptance pending. |
| Android | No connected Android target. Clean frontend analysis failed on missing ignored media source. A disposable repair passed analysis and 11 tests and built a debug APK. | API 36 emulator journey used local runtime fixes, injected GPS and gallery media. | Failed committed build preflight. Candidate real-device and emulator acceptance blocked. Physical camera and field GPS unverified. |
| Secrets and dependencies | Narrow signature scan on Phase 4 found no matches. Shared Anaconda dependency check failed. Both web lockfiles showed high Vite and moderate esbuild advisories. | Phase 3 historical backend advisory scan. | Open dependency findings. Current candidate image and secret scans incomplete. |
| CI and release packaging | No remote workflow run verified. | Prior local suites and workflow definitions. | Candidate build, test artifacts and packaging blocked. Public publication deferred. |

See the [Phase 7 report](PHASE_07_RELEASE_HARDENING_REPORT.md) for commands and exact checkpoints, and the [original audit closure](ORIGINAL_AUDIT_CLOSURE.md) for the individual findings.

## Gate 2 current results

| Gate | RC1 result |
| --- | --- |
| Clean source and production bundles | Passed. Two approved parents, reproducible local builds and committed media source. |
| Three-client custody and feedback | Completed through actual Command, Guest and Android Crew controls. |
| PostgreSQL, Redis and security | 14 integration passes, both live browser cases, actual outage and restoration. |
| Kafka, Spark, Gold and Airflow | Stream recovery and analytical suites passed on retry. All 12 Android journey events reconciled. Scheduled and triggered publication succeeded. |
| Analytics, feedback and platform | Actual screenshots, warehouse SQL/API/CSV agreement, and Kafka degradation and recovery captured. |
| Research and estimates | Corrected archive values, operational travel rule and advisory boundary verified. |
| Android | 17 tests, analyzer and debug APK passed. Gallery/GPS data simulated. Physical field acceptance deferred. |
| Dependencies | Both web audits and backend package audit returned zero known findings. Container OS scan remains open. |
| Portable CSV | Verified against warehouse SQL and the analytics API. Built-in Command pages provide interactive reporting. |

## Published RC1 CI

The published RC1 run passed six jobs with zero failures. Streaming and analytical CI were skipped because they require manual dispatch. The historical rows above record the evidence available at each gate. [GitHub Actions run](https://github.com/AKrishnaK05/ValetIQ/actions/runs/47513684261)
