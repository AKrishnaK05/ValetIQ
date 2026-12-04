# ValetIQ RC1 Integration Gate 2

## Disposition

The integrated RC completed the controlled academic custody demonstration and its core service regressions. Recommend academic acceptance for this verified scope. Power BI Desktop, physical Android field testing, hosted CI execution and full container advisory coverage remain separately open. The evidence supports a private academic demonstration.

## Source and consolidation

| Item | Commit or value |
| --- | --- |
| Engineering parent | `d68f354fe82a61c9242a7457db4889e377d573ed` on `refactor/valetiq-improvements` |
| Frontend parent of the merge | `55d08fca94e1e0a8f835bd0e0edf2824bb31cfe1` on `ui/phase-01-design-system` |
| Frontend checkpoint ancestry | Parent `082ab75061216392e2b23e6a224e10cb523b0681`, tree `e48fd66301830e2e3253acb4807e1bd0dccb0922`, 16 changed files |
| Common ancestor | `9e20dafc440bfc451e713f7bcbe2248ecc238192` |
| Two-parent merge | `d020ef711d51e23ee369f1574b66da746da3d463` |
| Final application source | `016c35937b719fd481009c5179f23b7cd94e5495` |
| Final live Playwright checkpoint | `12a05903ff29f2dc355bd3eb671e8f9657e53a77` |
| Local branch and checkout | `release/valetiq-v1.0-rc1`, sibling `ValetIQ-release` |

Git merged both committed trees without conflicts. The frontend's anchored media exclusions preserve the tracked Crew media source. The source has the archived Phase 6 research manifests and the existing Compose, Docker and Nginx configuration from engineering. The original frontend worktree's untracked Playwright outputs were excluded. Neither original worktree was modified.

| Release correction | Evidence |
| --- | --- |
| `7575060` | Live browser suite uses a supplied gateway and test-owned output paths. The Guest handover-code screenshot masks the code. Generated Playwright output is ignored. |
| `5936eca`, `17533fd` | Corrected the direction, values and policy labels of the surge result. The chart test binds each value to its named policy and the copy records 180 runs. |
| `d7fb40f`, `12a0590` | Reset Analytics and Feedback when the selected venue changes. The live regression delays a real previous-venue response until the new venue response arrives. |
| `016c359` | Align the Observatory Spark duration and warehouse publication fields with the implemented health payload. |
| `4552439` | Android's picker can return JPEG bytes under an original PNG suffix. Crew normalizes the filename at acquisition. The backend's type checks and private media authorization remain in effect. Focused media tests cover JPEG and PNG acquisition. |

## Builds, regression suites and dependencies

| Check | New result |
| --- | --- |
| `python -B -m pytest -p no:cacheprovider -q backend/tests data_engineering/tests` | 29 passed in 62.57 s on `016c359`. The initial merge run also passed 29 in 88.05 s. |
| PostgreSQL and Redis integration | 14 passed in 98.28 s in the final operational recovery run and 14 passed in 93.10 s in the final analytical run. Initial concurrent attempts hit the command timeout. The second operational attempt passed its integration tests but timed out waiting for PostgreSQL readiness after restart. A later unmodified run passed the full recovery sequence. |
| Command `npm ci`, `npm audit`, `npm run build`, `npm test` | Lockfile install, zero npm advisories, TypeScript and Vite build, 15 Vitest tests passed. Final Command build and Vitest rerun after the chart correction. |
| Command mocked Playwright | 4 passed after the chart correction. |
| Command live Playwright | 3 passed in 15.4 s on `12a0590`. The custody case uses Command and Guest browser controls and Crew HTTP. The separate three-client journey uses actual Android controls. |
| Streaming `verify_streaming_stack.py` | Passed on retry. The outage journey reconciled individual Kafka receipts and the deliberate acknowledgement crash window. Broker persistence, redelivery, Spark checkpoint restart, logical Silver deduplication, quarantine, late-event handling and replay passed. |
| Warehouse and Airflow `verify_analytical_stack.py --airflow` | Passed on retry. Incremental/no-op processing, late correction, tenant scoping, blocking quality failures, concurrent visibility of the previous publication during a write, interrupted publication, backfill, and an Airflow task retry passed. |
| Guest `npm ci`, `npm audit`, `npm run build`, `npm test` | Lockfile install, zero npm advisories, TypeScript and Vite build, 11 Vitest tests passed. |
| Guest mocked Playwright | 3 passed. |
| Flutter locked dependencies, analyze and tests | Flutter 3.41.1 / Dart 3.11.0. Locked install, analyzer clean and 17 tests passed, including a second run in a fresh Git archive of `016c359`. |
| Android debug APK | `frontend/valet_app/build/app/outputs/flutter-apk/app-debug.apk`, SHA-256 `0771699d2a0dc2a1887e8ad606baf5906b2017760607a19c5f088c38e388eadf`. Built for the private gateway with `VALETIQ_API_BASE_URL=http://127.0.0.1:25173/api/v1`. A fresh Git archive build took 124.3 s and produced SHA-256 `509b0bc796679d91979494b47a2f6129a5f48e9636872d0827d1c55ae6a08cef`. The rebuild was installed and launched on API 36. |
| FastAPI image Python dependencies | `pip check` passed in the image. pip-audit 2.10.1 on its exact installed package list found zero known advisories. |
| Gateway container advisory scan | Docker Scout 1.22.0 required account authentication. OS and container advisory coverage is incomplete. |

Both web lockfiles resolve Vite 8.4.1 and React plugin 6.3.1. The tools require Node 20.19.0 or a compatible newer major. Local Node 20.19.0 and npm 10.8.2 passed. The Docker Node 20 Alpine image resolved to Node 20.20.2. CI selects Node 20 by major and was reviewed locally. Hosted CI execution remains unverified. Nginx serves Command under /, proxies /valet/ to FastAPI, and serves the built Guest scripts under /valet/assets/. Zero npm or pip advisory findings apply to the scanned package inventory. Base images, OS packages, Android dependencies, authentication and configuration require separate evidence.

## Isolated deployment

Project `valetiq-rc1-d020ef7-gate02` uses Compose profiles `app`, `streaming` and `airflow`. PostgreSQL 15.20 Alpine, Redis 7.4.11 Alpine, migration, FastAPI on Python 3.11.18, Nginx 1.27.5 Alpine, Kafka 3.7.2, the relay, Spark 3.5.5 and Airflow 2.9.2 were built or started using private state. The analytical warehouse uses the `dw` schema within the disposable operational PostgreSQL instance. Airflow metadata uses a separate PostgreSQL service. Gateway and Airflow UI bind to 127.0.0.1 on 25173 and 28081. Migration and topic provisioning exited with status 0. The initial combined wait flagged Airflow unhealthy while it initialized. A restart of the isolated Airflow service restored the UI and scheduler. A scheduled DAG run and `gate02-initial` manual run succeeded. Existing container, volume and network inventories were checked. Lakehouse resources were left alone.

Image manifest IDs observed locally include backend `ea1599806402`, Command/Nginx `9cca03a80653`, Spark `2848080a47c0`, relay `1c1bdfe94aba` and Airflow `389f2e9a5148`. The backend dependency resolution includes version ranges. Local builds from committed source succeeded. Bit-for-bit reproducibility across future dependency resolution and base-image changes remains unverified.

## Operational and analytical evidence

The three-client journey uses synthetic plate DL02RC7913 and session `1fd9d2aa-a46c-4a69-8e97-5ee9b52d412c`. The first Crew APK verified assigned login and collection acceptance, then reproduced the PNG/JPEG mismatch. After installing the corrected APK, the active staff credential and inspection assignment were restored. Guest browser recovery rotated the ticket through the authorized staff endpoint with a reason and PIN. Without a credential, ticket access returned 401. The corrected APK uploaded the same labeled synthetic gallery PNG. Crew confirmed receipt, obtained Facility A / Zone A / Row 1 / Bay 06, parked the vehicle, accepted retrieval, advanced progress, marked it ready, and entered the Guest-presented OTP through the native input. PostgreSQL recorded COMPLETED. Guest submitted all five ratings and Command showed the completed plate. The authoritative retrieval duration rounded to 76 seconds. The full custody walk took 1,111.50 seconds including the browser recovery and APK replacement; it is not a performance benchmark. No OTP or bearer credential is included in repository evidence.

| Pipeline step | Same-session result |
| --- | --- |
| Authoritative outbox | 12 commits derived from intake, two assignments, receipt, inspection, allocation, parking, retrieval request and start, ready, handover and review. |
| Kafka acknowledgements | 12 matching payloads and recorded broker receipts in partition 2, offsets 0 through 11. |
| Bronze and Silver | 12 validated raw records, zero duplicate raw records or quarantines for this session, 12 distinct Silver identities. Source valetiq-backend and is_synthetic=0 classify this synthetic demonstration performed through live product workflows as operational. |
| Gold | 12 matching operational event IDs, zero missing or unexplained IDs. Airflow run gate02-custody published in 0.207 s of publisher execution and included the five ratings 5/4/5/5/5. |
| Analytics API, SQL and CSV | Publication 07caac85-c126-4787-9255-87ee2352a2d2. Three same-venue sessions in SQL and CSV, one eligible retrieval averaging 75.494925 observed seconds and one matching review. Warehouse API took 102.8 ms from the private network. The exclusive-end window, invalid range, pagination to the empty page, cross-tenant rejection and venue synthetic-source rejection passed. |

The custody publication detected one missing-request warning during the separate browser regression. Command showed degraded quality. After ingestion drained, gate02-quiescent published with zero missing-request warnings and zero confirmed receipts missing from Gold. [Event-level reconciliation](assets/gate02/custody-event-reconciliation.json) / [SQL, API and CSV reconciliation](assets/gate02/warehouse-api-csv-reconciliation.json)

The independent streaming run processed 120 logical events and two extra raw records in 5.58 seconds from publication to observed reconciliation. The 1,200-event checkpoint restart probe processed 1,203 messages in 40.58 seconds from publication to observation, including two duplicate records and one quarantine. Controlled replay delivered 25 raw records with 24 logical records and one duplicate. Transport is at least once. PostgreSQL remains authoritative during broker interruptions.

The disposable analytical regression published and reconciled 12 operational and 120 synthetic events in its separate scripted workload. Bronze recorded one duplicate and one quarantine. The late correction published a 240-second observed retrieval. Backfill took 0.21 s and one analytical report query took 172 ms. The first Airflow branch timed out during initial UI startup. A retry passed the scheduler, UI, LocalExecutor, failed-cursor retry and actual backfill checks. The RC stack separately recovered Airflow after restart and succeeded on scheduled and manual publications.

The live intelligence endpoint returned a 2.62-minute `operational_travel_rule` estimate in 47 ms with rule-1 provenance, a timestamp and no interval or p90. Demand with insufficient published history returned null horizons with feature and prediction timestamps. Command uses the protected prediction endpoint. Guest displays the ticket assignment estimate returned in seconds as approximate minutes or an updating state. The dispatch fallback is 240 seconds before the active-assignment adjustment when linked travel is unavailable. Research models and shadow optimization remain research-only and advisory respectively.

Direct archive recomputation found 180 recorded runs, facility mean MAE 162.30697 s, LightGBM MAE 283.04887 s, and event-surge collection wait of 362.21524 s for the operational heuristic versus 986.95048 s for bipartite optimization. Historical studies were reused from the tracked archive. The verified Command screenshot uses the corrected labels. No learned artifacts are served and shadow output cannot commit assignments or custody transitions.

## Security and scope

The real database integration suite covers tenant and assignment authorization, shared slot contention, private media, OTP and override behavior, expiring WebSocket admission, token renewal/logout contention and atomic rate limits. The live browser idempotency check passed. It used the production bundles and an actual invalid-PIN request. Platform health returned 200 for the platform administrator and 403 for the venue administrator. A controlled Kafka stop reported unavailable while PostgreSQL remained healthy. The restored live page reported Kafka healthy. The Command data platform API exposes Spark, relay, Kafka, Redis, outbox and warehouse snapshots. Airflow health came from its separate /health endpoint. The platform endpoint leaves unsupported status unknown. On the final UI, the publication time, last attempt outcome and quality counts matched the live response. The API sample reported a 0.691-second batch and the final UI screenshot shows a subsequent 1.981-second batch.

A narrow tracked-file signature search found no matching private-key or common token signatures. A tracked-artifact inventory found no APK, SQLite database, PBIX/PBIP, PEM/key files, or generated test results. Development fixtures include synthetic users and PINs and are restricted to the private deployment. Docker Desktop 4.79.0 and Engine 29.5.3 ran Linux containers with 12 vCPUs and 7.43 GiB memory on a Ryzen 5 5600H host. On emulator-5554, the Redis Crew subscription count changed from zero before login to one while signed in, then returned to zero after sign-out. Android reported fine and coarse location permission granted. The UI restored stored credentials after APK replacement, showed a fresh simulated GPS sample during transit and paused tracking at completion. PostgreSQL then showed ON_BREAK, tracking false and zero active assignments. Crew displayed a last-confirmed state when offline and recovered on reconnection. The final Android sign-out returned to the login screen. The camera intent launched, but the verified upload used the labeled synthetic gallery image. Emulator media and GPS are simulated. No physical Android device was used.

## Actual-service screenshots

- Command [completed session](assets/gate02/command-completed-session.png), [Business Analytics](assets/gate02/command-analytics.png), [Customer Feedback](assets/gate02/command-feedback.png) and [corrected Intelligence](assets/gate02/command-intelligence.png).
- Data Platform [Kafka unavailable](assets/gate02/command-data-platform-kafka-unavailable.png) [Kafka recovered](assets/gate02/command-data-platform-kafka-recovered.png) and [final publication fields](assets/gate02/command-data-platform-final.png).
- Guest [QR](assets/gate02/guest-qr.png), [parked](assets/gate02/guest-parked.png), [retrieval](assets/gate02/guest-retrieval.png), [code masked](assets/gate02/guest-ready.png) and [feedback complete](assets/gate02/guest-completed-feedback.png).
- Crew [Daylight](assets/gate02/crew-login-daylight.png), [Nighttime](assets/gate02/crew-login-nighttime.png), [restored credentials](assets/gate02/crew-restored-credentials.png), [inspection upload](assets/gate02/crew-inspection-uploaded.png), [bay guidance](assets/gate02/crew-parking-guidance.png), [completed](assets/gate02/crew-completed.png), [offline](assets/gate02/crew-offline.png) and [recovered](assets/gate02/crew-online-recovered.png).

## Remaining coverage

- The live browser verifies that both analytical views discard delayed previous-venue responses. The separate media inspection verified authenticated blob rendering and revocation on a venue switch. API authorization and shared occupancy privacy passed in the real database suite.
- The warehouse check read the last valid publication during an interrupted concurrent write. Ten local samples per endpoint gave median/max milliseconds of 15.2/18.7 for readiness, 16.7/24.6 for QR resolution, 44.8/62.2 for a scoped session read, and 34.8/71.9 for linked ETA. A live sample showed Airflow at 1.32 GiB, Spark at 417.9 MiB, Kafka at 416.1 MiB and FastAPI at 93.07 MiB. Multi-client high-concurrency load, minimum hardware sizing and production-scale throughput were outside the measured scope.
- Separate verification remains open for physical cameras and field GPS, container OS advisories, hosted CI, and final publication.

## Power BI Desktop

A Power BI Desktop app entry exists on the workstation. Current source and adjacent project folders did not contain an identifiable ValetIQ PBIX/PBIP artifact. Desktop acceptance is pending. Keep the refreshable CSV source and the documented model relationships and DAX. Open the supplied artifact in Desktop, set its dataset path to the verified export directory, refresh, verify visuals and filters, and compare the measures to published SQL and API results. [Semantic model and refresh guide](../../analytics/power_bi/POWER_BI_DASHBOARD_GUIDE.md)

## Verification checkpoint lineage

The original live Android journey began with the pre-repair Crew APK. All custody controls from inspection upload and receipt onward used the corrected Crew implementation at `4552439`, and subsequent commits changed only Command and its tests. Command's session, analytical screens, and Observatory were rechecked after those changes. The final Command image serves the application tree from `016c359`, which is identical to the application tree at `12a0590`. The streaming runtime regression ran before the later frontend fixes and the operational/analytical retries ran at `4552439`. Server, migration, stream and warehouse sources are identical to those in the final checkpoint.

The release branch tip includes the documentation and captured images in a separate commit. Its tracked application and test inputs are identical to `12a0590`. The private RC project was left running for local inspection with loopback-only gateway and Airflow ports. No public release actions were taken.

## Historical evidence

Phase reports and Gate 1 preserve their own source and runtime scopes. Neither historical browser cases nor earlier emulator sessions count as Gate 2 results. See [acceptance matrix](FINAL_ACCEPTANCE_MATRIX.md), [audit closure](ORIGINAL_AUDIT_CLOSURE.md), [release runbook](../deployment/RELEASE_CANDIDATE_RUNBOOK.md) and [demonstration runbook](../deployment/DEMONSTRATION_RUNBOOK.md).
