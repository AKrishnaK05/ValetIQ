# Phase 7.1 release recovery

## Checkpoint approval request

Review the existing consolidated engineering checkpoint `56c498326614738afb26a7eb204814ab8c4ea2a4` and approve one follow-up with the subject `docs(release): preserve Phase 6 evidence and record recovery gates`. The base commit already combines Phases 5 and 6 over `3ef7d8f8fa9b9bd735f17cd919a749a106333aea`. Changes overlap in the warehouse, generator, environment, CI and API integration. Preserve the existing commit boundary and review the follow-up separately.

At preflight the engineering branch `refactor/valetiq-improvements` at `C:/Users/adwai/OneDrive/Documents/LPU/ValetIQ` was clean, with no staged, unstaged or untracked non-ignored changes. The frontend worktree at `C:/Users/adwai/OneDrive/Documents/LPU/ValetIQ-ui` was separately checked out on `ui/phase-01-design-system` at `082ab75061216392e2b23e6a224e10cb523b0681`. Its only visible untracked entries were the two browser `test-results/.last-run.json` files. Its media source remains excluded by `.gitignore:95:media/` and is absent from the commit. The new frontend commit contains Crew polish and an updated runtime report. Explicit approval and evidence for the completed Data Platform, Analytics, Intelligence and dependency security work remain pending.

## Proposed follow-up inventory

```text
M docs/deployment/DEMONSTRATION_RUNBOOK.md
M docs/deployment/RELEASE_CANDIDATE_RUNBOOK.md
M docs/reports/FINAL_ACCEPTANCE_MATRIX.md
M docs/reports/ORIGINAL_AUDIT_CLOSURE.md
M docs/reports/PHASE_06_INTELLIGENCE_REPORT.md
M docs/reports/PHASE_07_RELEASE_HARDENING_REPORT.md
A docs/reports/PHASE_07_1_RELEASE_RECOVERY_REPORT.md
A docs/reports/assets/phase06/earlier-origin-model-manifest.json
A docs/reports/assets/phase06/legacy-reproduction.json
A docs/reports/assets/phase06/primary-model-manifest.json
A docs/reports/assets/phase06/simulation.json
```

The four JSON records are byte-identical archives of the existing ignored verification outputs. They preserve both held-out research origins, the superseded legacy reproduction and all 180 simulation runs. They contain manifests, scores and simulation results. Generated datasets, model weights, duplicate runs, local database files, media, credentials, caches and build outputs are excluded. The canonical synthetic input can be regenerated from the tracked generator and seed config. Existing Docker images continue to exclude research model weights.

The checkpoint contains the configured operational Alembic revisions `0003` through `0005`, PostgreSQL warehouse schema and publication code, Airflow DAG and image, requirements, API contracts, tests and verifiers. A tracked-file signature scan for common private keys and AWS, GitHub and Slack tokens returned no matches. The scan covers known patterns only. `.env`, generated databases, dependency caches, browser outputs and ignored research output directories are outside the follow-up. The committed Phase 4-to-HEAD diff flags one extra blank line at the end of the Phase 5 report. It is outside this recovery change.

## Docker and WSL

The read-only diagnostic succeeded on the active `desktop-linux` context at `npipe:////./pipe/dockerDesktopLinuxEngine`. Client and Linux server both reported Docker 29.5.3. Docker Desktop reported 4.79.0 and Compose reported v5.1.4. WSL reports `docker-desktop` as the default distribution, running on version 2. The prior missing pipe error did not recur in this diagnostic.

The existing `valetiq` backend, gateway, PostgreSQL and Redis containers were healthy. Their migration container had exited with code 0. The inventory also returned stopped earlier verification containers, running lakehouse Airflow components, a restarting lakehouse metastore, retained named and anonymous volumes, and separate `valetiq_ingress`, `valetiq_operational` and `lakehouse-network` networks. No existing stacks, resources or host settings were changed. These statuses are an inventory of existing infrastructure and have no release-candidate attribution.

## Newly executed verification

A clean disposable clone at `56c498326614738afb26a7eb204814ab8c4ea2a4` passed **29 tests in 50.75 seconds** with `python -B -m pytest -p no:cacheprovider -q backend/tests data_engineering/tests`, test mode and disposable media. These suites use local fixtures and substitutes where configured. The combined `app`, `streaming` and `airflow` Compose configuration passed `config --quiet`. The sandbox emitted a Docker config permissions warning during static validation.

The clone generated fresh synthetic data with the committed seed-42 config. The canonical 9,144-event JSONL SHA-256 matched the archived manifest at `f4309c20fd9a7eed7721b4e5261ec972c3da59dcd6a0b55cd564c34423b8c67e`. The primary refit matched the archived manifest except for start time and elapsed time. It preserved facility-mean MAE of 162.31 seconds and LightGBM MAE of 283.05 seconds. The fresh simulator matched scenario metadata, summary and all 180 per-run outputs excluding solver and execution time. The event-surge collection wait increase from 362.22 to 986.95 seconds remains in the archived output. The research processes used the dependency versions captured in the manifest. These are reproducibility checks for synthetic research and simulation.

Research policy and custody authority are unchanged. The follow-up adds evidence and documentation only. Trained models remain research-only. Optimization remains advisory and the backend transactions retain assignment and custody authority.

## Release gates

Approve the engineering base and the exact follow-up inventory before committing. Then verify from a clean checkout of the resulting engineering commit. After Antigravity supplies a separately approved, clean-build frontend checkpoint and handoff, create a third worktree to integrate the two exact commits. Run actual-service verification there with unique Compose project names and separate volumes. Preserve exact source attribution for browser, REST, emulator and physical-device evidence.

No fresh integrated actual-service, Android runtime or Power BI Desktop rendering was exercised. The standard Power BI Desktop executable path did not exist. Historical emulator results used injected GPS and gallery media. Physical camera and field GPS remain open. The prior CSV reconciliation remains historical evidence. [Acceptance matrix](FINAL_ACCEPTANCE_MATRIX.md) · [Runbook](../deployment/RELEASE_CANDIDATE_RUNBOOK.md)

## Existing consolidated checkpoint inventory

The 61 paths below are already in the engineering base commit.

```text
M	.dockerignore
M	.env.example
M	.github/workflows/ci.yml
M	README.md
M	analytics/power_bi/DAX_MEASURES.md
M	analytics/power_bi/POWER_BI_DASHBOARD_GUIDE.md
M	analytics/power_bi/export_powerbi_dataset.py
M	analytics/sql/warehouse_views.sql
M	backend/app/api/v1/analytics.py
M	backend/app/api/v1/intelligence.py
M	backend/app/api/v1/platform.py
A	backend/app/api/v1/warehouse.py
M	backend/app/services/allocation.py
M	backend/app/services/dispatch.py
A	backend/app/services/optimization_shadow.py
M	backend/requirements-inference.txt
M	backend/tests/test_ml_and_optimization.py
M	data_engineering/airflow/dags/valetiq_medallion_dag.py
A	data_engineering/tests/test_phase06.py
A	data_engineering/warehouse/export_bi.py
A	data_engineering/warehouse/publish.py
A	data_engineering/warehouse/schema.sql
A	data_engineering/warehouse/snapshot.sql
A	data_engineering/warehouse/views.sql
A	data_generation/config.analytics_demo.yaml
A	data_generation/config.intelligence_research.yaml
M	data_generation/generate_dataset.py
M	docker-compose.yml
A	docs/api/FINAL_API_REFERENCE_INDEX.md
M	docs/api/PHASE_03_FRONTEND_INTEGRATION_CONTRACT.md
A	docs/api/PHASE_05_ANALYTICS_CONTRACT.md
A	docs/api/PHASE_06_INTELLIGENCE_CONTRACT.md
A	docs/architecture/ANALYTICAL_PLATFORM_ARCHITECTURE.md
A	docs/architecture/INTELLIGENCE_FEATURE_CONTRACT.md
A	docs/architecture/decisions/0007-postgresql-analytical-publication.md
M	docs/architecture/system_architecture.md
A	docs/database/ANALYTICAL_WAREHOUSE_MODEL.md
A	docs/deployment/ANALYTICAL_STACK.md
A	docs/deployment/DEMONSTRATION_RUNBOOK.md
A	docs/deployment/INTELLIGENCE_VERIFICATION.md
M	docs/deployment/OPERATIONAL_STACK.md
A	docs/deployment/RELEASE_CANDIDATE_RUNBOOK.md
A	docs/reports/FINAL_ACCEPTANCE_MATRIX.md
A	docs/reports/ORIGINAL_AUDIT_CLOSURE.md
A	docs/reports/PHASE_05_ANALYTICAL_PLATFORM_REPORT.md
A	docs/reports/PHASE_06_INTELLIGENCE_REPORT.md
A	docs/reports/PHASE_07_RELEASE_HARDENING_REPORT.md
A	docs/reports/assets/phase07/command-daylight-mocked.png
A	docs/reports/assets/phase07/command-nighttime-mocked.png
A	docs/reports/assets/phase07/guest-onboarding-mocked.png
M	docs/reports/final_capstone_report.md
A	infrastructure/docker/airflow.Dockerfile
A	infrastructure/testing/verify_analytical_stack.py
A	infrastructure/testing/verify_intelligence_stack.py
A	machine_learning/evaluation/artifact.py
A	machine_learning/evaluation/phase06.py
M	machine_learning/inference.py
M	machine_learning/optimization/parking_optimizer.py
A	machine_learning/optimization/simulation.py
M	machine_learning/optimization/valet_dispatcher.py
A	machine_learning/point_in_time.py
```
