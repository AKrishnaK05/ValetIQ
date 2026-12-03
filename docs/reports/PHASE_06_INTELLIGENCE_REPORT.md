# Engineering Phase 6 intelligence and resource optimization

## Summary and preflight

Phase 6 reproduced all five historical benchmarks, corrected research label and availability semantics, and ran 180 paired simulation experiments. The corrected results do not support deploying the trained models. Operational advisory endpoints serve transparent rules and tenant-scoped read-only recommendations. The transactional custody path stays on its existing locks, status checks and deterministic assignment rules.

The engineering worktree was `C:/Users/adwai/OneDrive/Documents/LPU/ValetIQ` on `refactor/valetiq-improvements`, at `3ef7d8f8fa9b9bd735f17cd919a749a106333aea` with approved Phase 5 changes unstaged. Antigravity's separate worktree was on `ui/phase-01-design-system` at `7da921c75c7acd5d72f6fe485e4e969fa1dcd884`. Phase 6 did not write there. Preflight reviewed the Phase 5 report, warehouse model and API contract, Phase 3 custody contract, original audit, all trainers, Gold feature generation, the generator and export, model loading and bundles, stored metrics, and the operational and experimental optimizers.

| Finding | Evidence and disposition |
| --- | --- |
| M1 | Demand labels use exact UTC horizons by business. Delayed observations, incomplete horizons and label windows crossing split boundaries are purged. |
| M2 | Operational demand shares availability-aware features with research. ETA uses contextual features only in research. Operational ETA projects linked configured walking and driving times and does not use a learned model. |
| M3 | The old recorded results all reproduced. New native artifacts have manifests, input and model hashes, exact splits, package versions, and preserved negative results. |
| M4 | Solvers have capacity-aware bounded hypothetical paths. Operational recommendations derive from scoped live inventory and staff. A normal transactional retry revalidates state and commits assignments. |

## Historical benchmark audit

Available synthetic Parquet marts reproduced the entire recorded JSON at its reported precision. The available generator uses seed 42, 35 venues and a 548-day simulation. Legacy training cutoffs were May 1 and August 1, 2026. LightGBM used seed 42 and the checked-in trainer hyperparameters. The rerun changed worker count to two. The optimization runner used seed 42 and 40 trials with SciPy HiGHS MIP and Hungarian matching. Full original dependency and data hashes were not recorded historically. The preserved artifacts and metrics were unchanged.

| Benchmark | Reproduced result | Limitation |
| --- | --- | --- |
| Demand | 60m MAE 0.3081, WAPE 118.46%. 120m MAE 0.4504, WAPE 86.58%. | Shifted hourly labels, an approximate half-current-hour target, zero-filled incomplete labels and unpurged boundaries invalidate the claimed forecast evaluation. |
| ETA | 0.7174-minute MAE, 1.2193-minute RMSE, 89.26% upper-bound coverage. | Historical workload, completed-task attributes and assumed weather and traffic do not match serving-time inputs. |
| Departure | ROC-AUC 0.8259, 0.8238 and 0.8408. | The legacy risk set came from completed sessions, with incomplete observation excluded by outcome rather than decision-time criteria. |
| Parking | 5.50% surrogate objective reduction. | Capacity input could exceed facility headroom and abstract tiers did not represent authorized slots. |
| Dispatch | 5.85% estimated ETA reduction. | Estimated costs did not observe queue waits and staffing slots were unconstrained by actual remaining assignment capacity. |

Demand, ETA and departure reruns took 7.0, 3.0 and 7.1 seconds, respectively. Both optimizer reruns took 0.33 seconds combined. [Legacy reproduction record](../../data/warehouse/phase06-verification/legacy-reproduction.json)

## Point-in-time research and results

Seed 42 across 56 simulated days yielded 906 sessions and 10,059 pre-normalization events. The canonical 4,852,760-byte export contained 9,144 unique events and had SHA-256 `f4309c20fd9a7eed7721b4e5261ec972c3da59dcd6a0b55cd564c34423b8c67e`. Input guardrails reject operational events and conflicting UUIDs. Synthetic availability is recording time. The live demand rule uses ingestion and publication time from PostgreSQL Gold.

Primary split boundaries were May 29, June 12 and June 26, 2025 UTC. Train / validation / test rows were demand 1,912 / 1,336 / 1,336, ETA 422 / 222 / 232, and departure 1,512 / 809 / 819. Evaluation also ran an earlier fixed-origin fit with May 18, May 25 and June 8 cutoffs, independently of the primary held-out cohort. Demand and departure early stopping use validation only. ETA uses a fixed training fit and an independent validation residual interval. Explicit unknown facility values are retained in evaluation slices. Venue, zero-demand, peak and facility/workload results are in the manifest.

The earlier-origin demand model recorded MAEs of 0.155, 0.263 and 0.428 for 30, 60 and 120 minutes. [Earlier-origin manifest](../../data/warehouse/phase06-verification/models-earlier-fold/manifest.json)

| Demand horizon | LightGBM MAE | RMSE | WAPE | Bias | Historical mean / calendar / seasonal / rolling MAE |
| --- | ---: | ---: | ---: | ---: | ---: |
| 30m | 0.146 | 0.296 | 175.5% | +0.004 | 0.157 / 0.142 / 0.136 / 0.143 |
| 60m | 0.258 | 0.458 | 144.7% | −0.013 | 0.296 / 0.257 / 0.254 / 0.272 |
| 120m | 0.426 | 0.684 | 119.4% | −0.027 | 0.526 / 0.411 / 0.493 / 0.519 |

Demand labels count future arrivals in (decision, decision plus horizon]. Sparse arrivals give WAPE a small denominator and small positive predictions on zero-demand rows add error. An empty denominator yields unavailable WAPE. Predictions are nonnegative and cumulative maxima enforce horizon coherence.

ETA measures retrieval request to vehicle ready. LightGBM MAE was 283.05 s, RMSE 361.69 s, median absolute error 232.09 s, P90 586.02 s, P95 644.04 s, and bias +77.83 s. Underprediction was 37.1% and overprediction 62.9%. Facility mean, historical median and queue-bucket median MAEs were 162.31 s, 278.69 s and 265.51 s. The validation-calibrated interval had 92.2% test coverage and a 1,204.71-second mean width. This evidence concerns synthetic completed retrievals.

Departure predicts the arrival of a retrieval request while the vehicle is parked. Complete future windows and risk-set membership are required. The LightGBM ROC-AUCs were 0.704, 0.712 and 0.686. PR-AUC was 0.119, 0.234 and 0.521. Brier scores were 0.058, 0.111 and 0.201. Elapsed-time baseline ROC-AUC was 0.762, 0.727 and 0.669. Threshold 0.5 selected zero positive predictions at 15 and 30 minutes. At 60 minutes precision was 0.577 and recall 0.234. No operational probabilities or uncertainty bounds were approved.

Repeated training produced identical manifests for every model and metric group, including all seven native artifact checksums. Native format loading verifies trusted manifest, file hash and ordered features. Historical Joblib remains for audit outside the application image. [Primary measured manifest](../../data/warehouse/phase06-verification/models-final/manifest.json) · [Feature contract and model cards](../architecture/INTELLIGENCE_FEATURE_CONTRACT.md)

## Operational advisory and simulation

The operational allocator retains Phase 3 link, slot, reservation and authorization checks. Live dispatch and read-only shadow share the same tenant, active-role and capacity predicate. Model loading and model timeouts have been removed from custody transactions. The ETA API may provide configured link estimates, the demand API returns unavailable with insufficient published history, and departure returns unavailable. The updated endpoint test checks these contract changes and provenance. Platform admins can inspect per-process counts and inference duration totals.

Shadow parking uses compatible physically available space on active linked facilities while excluding active assignments and nominal capacity exhaustion. Shadow dispatch uses pending retrievals and eligible staff. Results can be stale and reserve nothing. Atomic commit and status transitions remain with the existing Phase 3 endpoints. Hypothetical MIP enforces nominal headroom and each tier limit and uses a 150 ms solver limit with deterministic fallback. Capacity-aware bipartite matching reports unmatched work. Solver calls execute outside the event loop with bounded thread admission. There is no optimized custody commit.

The heap-based digital twin models staff assignments and a shift change, collection, inspection, reservations, parking, intention-driven retrieval, vehicle readiness and handover. It uses one venue and two facilities, and forbids double booking a stall or worker. A scheduled staff transition lets ongoing tasks finish. Each scenario shares pre-generated arrival times, service samples, vehicle mix and retrieval intentions across policies. Seeds were 42, 73, 101, 201 and 303. A SimPy dependency was unnecessary for these finite resource events.

Each result shows mean completed vehicles / mean replication P95 retrieval seconds. Replication minima and maxima are retained in the artifact.

| Scenario | First/FCFS | Nearest/least loaded | Operational-style | MIP/bipartite |
| --- | ---: | ---: | ---: | ---: |
| Normal | 58.0 / 362 | 58.0 / 360 | 60.0 / 362 | 60.0 / 359 |
| Peak | 73.4 / 553 | 73.4 / 539 | 74.0 / 567 | 78.6 / 424 |
| Event surge | 38.2 / 832 | 38.4 / 841 | 38.4 / 845 | 65.8 / 495 |
| Reduced staffing | 59.0 / 1,130 | 59.0 / 1,129 | 60.4 / 1,240 | 63.2 / 523 |
| Facility closure | 38.4 / 359 | 38.6 / 359 | 39.4 / 365 | 39.4 / 364 |
| Capacity pressure | 38.8 / 359 | 38.8 / 353 | 39.2 / 349 | 39.2 / 349 |
| Slow travel | 57.4 / 661 | 57.8 / 668 | 59.8 / 730 | 60.4 / 540 |
| Retrieval surge | 29.0 / 1,640 | 29.0 / 1,640 | 29.0 / 1,639 | 29.0 / 1,630 |
| Larger vehicles | 53.4 / 353 | 53.2 / 352 | 54.2 / 346 | 54.2 / 342 |

Collection wait is arrival to service start. Retrieval duration is request to readiness among served cases. SLA uses served eligible retrievals within 300 seconds. Utilization uses parked custody space-seconds over active physical space-seconds, and staff on-shift busy seconds over scheduled availability. Unserved is arrivals minus completions. Queue maxima combine outstanding collection and retrieval work.

The model treats the optimized policy as a joint scheduling change. It also prioritizes retrieval over intake where matches exist. Under event surge, mean collection wait worsened from 362.22 to 986.95 seconds. Under reduced staffing it worsened from 365.53 to 697.53 seconds. These trade-offs prevent attributing improvements to the optimizer alone or interpreting them as live benefits. The first simulation run exposed a double-selection bug when an intake consumed a worker reserved by the retrieval match. The dispatch loop now prevents that, and both optimized and simple policies have reproducibility checks. All 180 measured runs completed without a resource consistency check failing. [Full scenario configurations and results](../../data/warehouse/phase06-verification/simulation.json)

## Verification and performance

Disposable project `valetiq-verify-a5506d6a23` ran a secured QR-to-review journey for session `e2d1f05e-9aa8-49bd-a300-fd6654bd189e`. Unauthenticated and unassigned ETA were rejected. An authorized ETA produced a 2.62-minute travel estimate with no interval. An off-duty valet was ineligible. The returning valet appeared in the shadow recommendation, and the authoritative retry committed assignment and cleared that recommendation. Collection, parking, readiness, OTP handover and review completed with no trained artifact. Twelve events reconciled from PostgreSQL outbox through Kafka and Bronze/Silver to Gold. The API independently reported an observed retrieval of 0.282299 seconds for the scripted journey. Demand returned unavailable with the real publication timestamp on the insufficient-history fixture.

Final packaged verification repeated the lifecycle in `valetiq-verify-e3cbfde73b` for session `befa952c-550e-4945-87f2-d5974eba59eb`. All 12 events reconciled again. The authorized 2.62-minute travel estimate took 15 ms and the observed retrieval was 0.547588 seconds. Model status exposed actual available ETA and unavailable demand request counts to the platform administrator.

- The fast suite passed 29 tests in 52.22 seconds. The first and final integrated intelligence projects each passed 14 PostgreSQL and Redis tests in 92.90 and 92.25 seconds, respectively. Compose configuration and Git whitespace checks passed.
- Primary training took 3.563 seconds and deterministic repeat took 4.985 seconds including feature preparation. The seven native artifacts total 536,206 bytes. The additional earlier-origin fit took 2.594 seconds.
- The first integrated warm ETA request took 16 ms through the local gateway. Simulation took 10.359 seconds. Optimized replications used median total solver elapsed time of 0.187 seconds and maximum 0.328 seconds, including multiple decisions.
- Research ran Python 3.11.5, LightGBM 4.6.0, SciPy 1.16.1, NumPy 1.26.4, pandas 2.2.1 and scikit-learn 1.7.1. Docker ran on the workstation VM with 12 virtual CPUs and about 7.98 GB RAM. No sustained concurrency or remote CI claim was made.

## Files, limits and handoff

Changed the operational inference module, intelligence API, parking and dispatch services, Docker inclusion and numerical requirements commentary. Added the shared features, research trainer, native verifier, simulation and seed config, optimization shadow service, focused tests, disposable lifecycle verifier, API contract, model cards and runbook. Historical benchmark artifacts, Phase 4 stream guarantees and Phase 5 publication contracts remain preserved.

The verified demand API fixture measured unavailable history. Mature-venue operational forecast quality, live calibration and drift, prediction-outcome persistence, and learned ETA/departure serving parity remain unverified. The shadow parking branch and stale-candidate behavior under simultaneous cross-tenant load were not specifically exercised by the new lifecycle. Existing PostgreSQL custody tests passed. All results are operational fixture evidence, synthetic research or simulated outcomes with explicit provenance.

[Frontend intelligence contract](../api/PHASE_06_INTELLIGENCE_CONTRACT.md) · [Verification runbook](../deployment/INTELLIGENCE_VERIFICATION.md)

Changes remain unstaged. Suggested checkpoint subject `feat(intelligence): verify point-in-time models and add bounded advisory optimization`.
