# ValetIQ release candidate runbook

## Source gate

RC1 integrates approved engineering commit `d68f354fe82a61c9242a7457db4889e377d573ed` and approved frontend commit `55d08fca94e1e0a8f835bd0e0edf2824bb31cfe1`. The frontend checkpoint tracks the Crew media acquisition source. Use the tested source checkpoint identified in the [Gate 2 report](../reports/FINAL_INTEGRATION_GATE_02_REPORT.md).

Run release commands from the permanent checkout on the consolidated `main` branch. The academic release tag `v1.0.0-rc1` identifies commit `fd83056c50bb9aafad9de9f933036fab8a522a76`. The Gate 2 report records the historical verification worktree. [Academic release tag](https://github.com/AKrishnaK05/ValetIQ/tree/v1.0.0-rc1)

The published hosted CI run passed all six automatic jobs. The streaming and analytical jobs require manual dispatch and were skipped. Their controlled local integration results are recorded in the Gate 2 report. [GitHub Actions run](https://github.com/AKrishnaK05/ValetIQ/actions/runs/47513684261)

## Workstation and build inputs

Use Docker Compose with health-wait support, Python 3.11, a Node 20 patch at or above 20.19.0 and npm, Flutter 3.41.1 and a compatible Android SDK and JDK. Use lockfile installs for both browser bundles and Crew. Provision a separate test workspace for images, dependency caches, test evidence and APKs. The earlier stream verification ran with 12 Docker vCPUs and about 8 GB Docker RAM. Minimum capacity has not been benchmarked. As a planning allowance for a full demonstration with local browsers and an emulator, allocate at least that recorded Docker budget and leave host memory available for browser and emulator processes. Use the core profile for basic operational testing.

## Deployment sequence

Use the manual operation guide to create the ignored `.env.manual` on first setup. For a retained demo, use `start-demo.ps1`, `check-demo.ps1` and `stop-demo.ps1` from the checkout root. These scripts reuse the existing project and retain its volumes. [Manual operation guide](MANUAL_OPERATION_GUIDE.md)

Set a unique Compose project name, an unused loopback gateway port, and an ignored environment file containing disposable values. Inventory existing projects, containers, volumes and networks before allocating ports. Keep the engineering test database, media, Kafka and Spark state in project-scoped volumes.

| Scope | Deployment and verification |
| --- | --- |
| Core | Start the `app` profile. Build backend and admin images, apply the migration service, then wait for PostgreSQL, Redis, FastAPI and Nginx readiness. The backend packages the Guest bundle. [Operational stack](OPERATIONAL_STACK.md) |
| Streaming | Add `streaming`, enable streaming and start the relay, broker and continuous Spark consumer. Confirm acknowledgements, checkpoint recovery and Bronze-to-Silver reconciliation. [Event streaming stack](EVENT_STREAMING_STACK.md) |
| Analytical | Add `airflow` after streaming and enable the warehouse. Verify the private metadata service and an actual Gold publication. Airflow schedules finite publication. Spark consumes independently. [Analytical stack](ANALYTICAL_STACK.md) |
| Full demonstration | Use the combined `app`, `streaming` and `airflow` profiles after reviewing the candidate's Compose config. Seed only the disposable instance and add the Intelligence and browser/device checks. [Intelligence verification](INTELLIGENCE_VERIFICATION.md) |

### Private demonstration commands

Set unused loopback ports and unique project naming in a clean checkout. The shell-local signing and service passwords below are randomly generated for this disposable project. Keep the shell active through the demo so Compose can reuse them.

~~~powershell
$env:COMPOSE_PROJECT_NAME = 'valetiq-demo-' + [guid]::NewGuid().ToString('N').Substring(0,8)
$env:GATEWAY_PORT = '25173'
$env:AIRFLOW_PORT = '28081'
$env:PUBLIC_BASE_URL = "http://127.0.0.1:$env:GATEWAY_PORT"
$env:STREAMING_ENABLED = 'true'
$env:WAREHOUSE_ENABLED = 'true'
$env:SECRET_KEY = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$env:OTP_HMAC_SECRET = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
$env:REDIS_PASSWORD = [guid]::NewGuid().ToString('N')
$env:AIRFLOW_DB_PASSWORD = [guid]::NewGuid().ToString('N')
$env:AIRFLOW_WEB_SECRET = [guid]::NewGuid().ToString('N')
$compose = @('--env-file', '.env.example', '--profile', 'app', '--profile', 'streaming', '--profile', 'airflow')
docker compose @compose config --quiet
docker compose @compose up -d --build --wait --wait-timeout 360
docker compose @compose --profile seed run --rm --no-deps seed
Invoke-RestMethod "http://127.0.0.1:$env:GATEWAY_PORT/health/ready"
Invoke-RestMethod "http://127.0.0.1:$env:AIRFLOW_PORT/health"
docker compose @compose exec -T airflow airflow dags unpause valetiq_medallion_pipeline
~~~

Check each command's exit code and the health responses before proceeding. On a cold start, check scheduler and UI health independently. The initial RC run required an isolated Airflow restart. After the demo review reaches Silver, trigger the DAG and verify its successful Gold publication before opening the analytical pages.

~~~powershell
docker compose @compose exec -T airflow airflow dags trigger valetiq_medallion_pipeline -r gate2-demo
docker compose @compose ps -a
~~~

### Regression commands

```powershell
python -B -m pytest -p no:cacheprovider -q backend/tests data_engineering/tests
python -B infrastructure/testing/verify_operational_stack.py --recovery
python -B infrastructure/testing/verify_streaming_stack.py
python -B infrastructure/testing/verify_analytical_stack.py --airflow
python -B infrastructure/testing/verify_intelligence_stack.py
```

In each web app, run `npm ci`, `npm run build`, `npm exec -- vitest run` and the Playwright suites. Run mocked Command Playwright with `npx --no-install playwright test --grep-invert "Integration Gate 1"`. To run the live Command suite, set `VALETIQ_LIVE_BASE_URL` to the seeded loopback gateway and run `npx --no-install playwright test e2e/gate1_real_backend.spec.ts`. This suite uses browser controls for Command and Guest, plus HTTP calls for Crew. Use the demonstration runbook for independent Android UI acceptance. After publishing a demonstration review, run the actual tenant-switch regression with `npx --no-install playwright test e2e/gate2_tenant_analytics.spec.ts`. This creates a synthetic empty venue on the disposable stack and delays actual server responses between two venue scopes. Screenshot output is under the Playwright test-results directory and the handover code is masked. For Crew, run `flutter pub get --enforce-lockfile`, `flutter analyze --no-pub`, `flutter test --no-pub` and `flutter build apk --debug --no-pub` from `frontend/valet_app`. Supply the versioned API base via `--dart-define=VALETIQ_API_BASE_URL=http://127.0.0.1:<gateway-port>/api/v1` for loopback Android testing and map that port with `adb reverse`. The debug APK output is `frontend/valet_app/build/app/outputs/flutter-apk/app-debug.apk`. Record its SHA-256 and emulator or device identity per run.

## Secrets, migration and rollback

Use the production overlay and configure independent signing secrets, authenticated data services and explicit HTTPS public origins in a reviewed private environment. Use `config --quiet` so interpolated configuration stays out of logs. Review dependency advisories, image layers and base image advisories against the built candidate. Protect credentials, private media and codes in artifacts.

Back up PostgreSQL, private media and analytical state at aligned recovery points. Keep Spark checkpoint and stream storage together. Restore into separately scoped storage, validate migration state and run custody and publication reconciliation before switching connections. The original UUID SQL layout requires the separately documented conversion plan. Downgrade via restored pre-upgrade state and its compatible image versions. The [operational recovery guide](OPERATIONAL_STACK.md) gives backup and restore details.

For demonstration teardown, stop only the unique verified test project. Keep volumes for evidence and use a new project name for a fresh run. Record exact commits, environment and dependency versions, build logs, artifact hashes and remaining limitations before candidate approval.
