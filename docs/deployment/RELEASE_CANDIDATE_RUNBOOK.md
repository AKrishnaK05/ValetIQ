# ValetIQ release candidate runbook

## Source gate

Review engineering commit `56c498326614738afb26a7eb204814ab8c4ea2a4` and the proposed evidence-only follow-up before selecting the engineering parent. The observed frontend commit `082ab75061216392e2b23e6a224e10cb523b0681` still omits the required Crew media source. Wait for an explicitly approved frontend handoff. [Checkpoint inventory](../reports/PHASE_07_1_RELEASE_RECOVERY_REPORT.md)

Record the full approved engineering and frontend commit IDs, verify ancestry, inspect the merge base and overlapping paths, and review the integration patch in a third checkout. The engineering and frontend worktrees remain independent. Use a clean checkout of the reviewed integration commit for acceptance.

## Workstation and build inputs

Use Docker Compose with health-wait support, Python 3.11, Node 20 and npm, Flutter 3.41.1 and a compatible Android SDK and JDK. Use lockfile installs for both browser bundles and Crew. Provision a separate test workspace for images, dependency caches, test evidence and APKs. The earlier stream verification ran with 12 Docker vCPUs and about 8 GB Docker RAM. Minimum capacity has not been benchmarked. As a planning allowance for a full demonstration with local browsers and an emulator, allocate at least that recorded Docker budget and leave host memory available for browser and emulator processes. Use the core profile for basic operational testing.

## Deployment sequence

Set a unique Compose project name, an unused loopback gateway port, and an ignored environment file containing disposable values. Inventory existing projects, containers, volumes and networks before allocating ports. Keep the engineering test database, media, Kafka and Spark state in project-scoped volumes.

| Scope | Deployment and verification |
| --- | --- |
| Core | Start the `app` profile. Build backend and admin images, apply the migration service, then wait for PostgreSQL, Redis, FastAPI and Nginx readiness. The backend packages the Guest bundle. [Operational stack](OPERATIONAL_STACK.md) |
| Streaming | Add `streaming`, enable streaming and start the relay, broker and continuous Spark consumer. Confirm acknowledgements, checkpoint recovery and Bronze-to-Silver reconciliation. [Event streaming stack](EVENT_STREAMING_STACK.md) |
| Analytical | Add `airflow` after streaming and enable the warehouse. Verify the private metadata service and an actual Gold publication. Airflow schedules finite publication. Spark consumes independently. [Analytical stack](ANALYTICAL_STACK.md) |
| Full demonstration | Use the combined `app`, `streaming` and `airflow` profiles after reviewing the candidate's Compose config. Seed only the disposable instance and add the Intelligence and browser/device checks. [Intelligence verification](INTELLIGENCE_VERIFICATION.md) |

```powershell
python -B -m pytest -p no:cacheprovider -q backend/tests data_engineering/tests
python -B infrastructure/testing/verify_operational_stack.py --recovery
python -B infrastructure/testing/verify_streaming_stack.py
python -B infrastructure/testing/verify_analytical_stack.py --airflow
python -B infrastructure/testing/verify_intelligence_stack.py
```

Run the last two commands only after their Phase 5 and 6 files exist in the candidate commit. In each web app, run `npm ci`, `npm run build`, `npm exec -- vitest run` and the Playwright suites. Configure the real-backend suite per the frontend checkpoint and record its actual base URL and client types. For Crew, run `flutter pub get --enforce-lockfile`, `flutter analyze --no-pub`, `flutter test --no-pub` and `flutter build apk --debug --no-pub` from `frontend/valet_app`. Supply the intended API origin via the documented Dart define for runtime testing. The debug APK output is `frontend/valet_app/build/app/outputs/flutter-apk/app-debug.apk`. Record its SHA-256 and emulator or device identity per run.

## Secrets, migration and rollback

Use the production overlay and configure independent signing secrets, authenticated data services and explicit HTTPS public origins in a reviewed private environment. Use `config --quiet` so interpolated configuration stays out of logs. Review dependency advisories, image layers and base image advisories against the built candidate. Protect credentials, private media and codes in artifacts.

Back up PostgreSQL, private media and analytical state at aligned recovery points. Keep Spark checkpoint and stream storage together. Restore into separately scoped storage, validate migration state and run custody and publication reconciliation before switching connections. The original UUID SQL layout requires the separately documented conversion plan. Downgrade via restored pre-upgrade state and its compatible image versions. The [operational recovery guide](OPERATIONAL_STACK.md) gives backup and restore details.

For demonstration teardown, stop only the unique verified test project. Keep volumes for evidence and use a new project name for a fresh run. Record exact commits, environment and dependency versions, build logs, artifact hashes and remaining limitations before candidate approval.
