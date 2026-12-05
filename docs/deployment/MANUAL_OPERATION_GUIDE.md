# ValetIQ manual operation guide

Use Windows PowerShell in the permanent ValetIQ checkout. The first startup creates a private demonstration project. Daily startup reuses that project's configuration and volumes. The owner performs the custody demonstration using three clients. [Gate 2 verification](../reports/FINAL_INTEGRATION_GATE_02_REPORT.md)

## 1. Prepare the workstation

| Tool | Configuration used for RC1 |
| --- | --- |
| Windows and Docker | Docker Desktop 4.79.0 with the WSL 2 backend and Linux containers. Engine 29.5.3 and Compose v5.1.4 were observed. Compose must support `up --wait` and profiles. |
| Browser and Git | Chrome was used for verification. Git is needed to inspect the checkout. |
| Android | Flutter 3.41.1 with Dart 3.11.0, Android SDK Platform 36, platform-tools (ADB), Android Emulator and an API 36 Google APIs AVD. Keep CPU virtualization enabled. Use the Android Studio bundled JDK supported by the locked Flutter/Gradle toolchain. Run `flutter doctor -v` to confirm the JDK and SDK paths. Crew targets Java 17 bytecode. |
| Optional host tools | Node 20.19.0 or later in the Node 20 line and npm for local web development. Python 3.11 for repository verification scripts. Docker builds provide their own Node and Python, so neither host tool is needed to start the stack. |

The full-stack minimum was never benchmarked. For the complete walkthrough, plan for the tested class of workstation, with about 16 GB host RAM, 6 physical cores / 12 logical processors and about 8 GB available to Docker. Leave memory for Chrome and the emulator. Check disk space before a first build and retain headroom for image layers, Android SDK/AVD data, Kafka and backups. The operational-only profile uses fewer resources.

Start **Docker Desktop** from the Start menu and wait for the engine. In Docker Desktop settings confirm **Use the WSL 2 based engine**. If WSL is missing, run `wsl --install --no-distribution` in Administrator PowerShell and reboot if Windows asks. A separate Ubuntu distribution is optional.

```powershell
Set-Location -LiteralPath 'C:\Users\adwai\OneDrive\Documents\LPU\ValetIQ'
git status --short --branch
wsl --status
wsl --list --verbose
docker version
docker info --format '{{.OSType}} {{.Architecture}} {{.NCPU}} {{.MemTotal}}'
docker compose version
Get-NetTCPConnection -State Listen -LocalPort 25173,28081 -ErrorAction SilentlyContinue
```

Read both Client and Server sections in `docker version`. The engine should report Linux. Check that the port query returns no listeners before starting a fresh project. The guide uses Command/Guest on 25173 and Airflow on 28081. PostgreSQL, Redis and Kafka use private Compose networks. Airflow port 8080 is already used by the lakehouse on this workstation. Initial image builds need access to Docker Hub, npm, PyPI, Debian repositories and Maven Central. Flutter may download SDK or Gradle dependencies on its first build.

## 2. First startup

### Create a private configuration once

The example below creates the ignored `.env.manual` with a new project name and independent random signing and service secrets. Keep that file to restart the same database. Never print its contents during the demonstration. If the port check found a conflict, change the relevant port variable before creating the file.

```powershell
if (Test-Path -LiteralPath '.env.manual') { throw 'Reuse .env.manual for daily startup.' }
$gateway = 25173
$airflow = 28081
$origin = "http://127.0.0.1:$gateway"
$project = 'valetiq-manual-' + [guid]::NewGuid().ToString('N').Substring(0,8)
@(
  "COMPOSE_PROJECT_NAME=$project"
  'APP_ENV=development'
  "GATEWAY_PORT=$gateway"
  "AIRFLOW_PORT=$airflow"
  "PUBLIC_BASE_URL=$origin"
  ('CORS_ORIGINS=["{0}"]' -f $origin)
  'STREAMING_ENABLED=true'
  'WAREHOUSE_ENABLED=true'
  'KAFKA_EVENT_TOPIC=valetiq.operations.events'
  'POSTGRES_USER=valetiq_user'
  'POSTGRES_DB=valetiq'
  ('SECRET_KEY=' + [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N'))
  ('OTP_HMAC_SECRET=' + [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N'))
  ('POSTGRES_PASSWORD=' + [guid]::NewGuid().ToString('N'))
  ('REDIS_PASSWORD=' + [guid]::NewGuid().ToString('N'))
  ('AIRFLOW_DB_PASSWORD=' + [guid]::NewGuid().ToString('N'))
  ('AIRFLOW_WEB_SECRET=' + [guid]::NewGuid().ToString('N'))
) | Set-Content -LiteralPath '.env.manual' -Encoding ascii
git check-ignore .env.manual
```

Compose derives the database and Redis URLs using private service names. Keep the base development Compose file and use an isolated local demonstration only. In a fresh PowerShell, avoid inherited ValetIQ environment overrides. Compose gives shell variables precedence over the file. In particular, leave `DATABASE_URL`, `REDIS_URL`, `OUTBOX_PG_DSN`, `COMPOSE_PROJECT_NAME` and the port variables unset in the shell unless intentionally overriding them.

### Build, migrate, seed and start

Run the following in order, checking each command before continuing.

```powershell
$stack = @('--env-file','.env.manual','--profile','app','--profile','streaming','--profile','airflow')
docker compose @stack config --quiet
docker compose @stack build backend admin_dashboard relay spark_stream airflow
docker compose @stack up -d --no-build --wait --wait-timeout 180 admin_dashboard
docker compose @stack ps -a migrate backend admin_dashboard postgres redis
docker compose @stack --profile seed run --rm --no-deps seed
docker compose @stack up -d --no-build --wait --wait-timeout 180 relay spark_stream
docker compose @stack up -d --no-build --wait --wait-timeout 360 airflow
docker compose @stack ps -a
Invoke-RestMethod 'http://127.0.0.1:25173/health/ready'
Invoke-RestMethod 'http://127.0.0.1:28081/health'
docker compose @stack exec -T airflow airflow dags list-import-errors -o json
docker compose @stack exec -T airflow airflow dags unpause valetiq_medallion_pipeline
```

1. `config --quiet` checks the fully resolved Compose definition without printing secret values. `build` prepares FastAPI with the Guest production bundle, Command with Nginx, the relay, Spark and Airflow.
2. Starting `admin_dashboard` brings up PostgreSQL and Redis. The one-shot `migrate` service applies Alembic and exits successfully before FastAPI starts. Nginx starts after backend readiness. Confirm `migrate` exited with code 0. `seed` loads the disposable demo venue, its two facilities and 50 spaces, one platform administrator, one venue administrator and three valets. The seed is repeatable and checks whether the demo already exists.
3. Starting `relay` and `spark_stream` brings up Kafka and its one-shot `kafka_topics` initializer. Expect the initializer to exit 0 and the two consumers to remain running.
4. Airflow starts with its own private PostgreSQL metadata service. The Gold warehouse uses the `dw` schema in the operational PostgreSQL service. Its tables and first usable snapshot are created by the publisher after events reach Silver. Airflow can report healthy before data is available.
5. Gateway readiness should show `ready`, `database` and `redis` as true. Inspect the Airflow health JSON for healthy scheduler and metadata database, and expect an empty DAG import error list. Unpausing allows the 15-minute UTC schedule. Trigger a manual run after completing the first session to avoid waiting for the schedule.

### Daily startup and rebuild

After first startup, use the root scripts for daily operation. They reuse the existing images and project configuration. Shutdown stops the demo services and retains the volumes. The check verifies container state, gateway routes, Airflow scheduler and DAG availability. Confirm fresh stream progress and publication in Observatory before presenting analytics.

```powershell
.\start-demo.ps1
.\check-demo.ps1
# After the demonstration
.\stop-demo.ps1
```

To use the installed Crew APK on an already booted emulator, add `-AndroidSerial emulator-5554 -RestoreAdbReverse -LaunchCrew` to startup. Use `-Avd <name>` in place of the serial to start a configured emulator.

In a fresh PowerShell, change into the release directory and define `$stack` as above. Reuse `.env.manual` and the same project name. Start the same services without building or seeding.

```powershell
docker compose @stack config --quiet
docker compose @stack up -d --no-build --wait --wait-timeout 360 admin_dashboard relay spark_stream airflow
docker compose @stack ps -a
Invoke-RestMethod 'http://127.0.0.1:25173/health/ready'
Invoke-RestMethod 'http://127.0.0.1:28081/health'
```

After a reviewed source change, first take a backup if the data matters. Run the first startup's `build` command, then the daily `up` command. Compose recreates services when needed and runs the migration dependency. Volumes stay attached. Rebuild Crew separately after Android source or API URL changes.

## 3. Open the clients

| Client | Address or login |
| --- | --- |
| Command | `http://127.0.0.1:25173/`. Use `superadmin@valetiq.com` for platform views and `admin@restauranta.com` for venue-scoped views. |
| Guest / demo entrance | `http://127.0.0.1:25173/valet/REST-A`. Command > **QR Management** shows the active venue URL and downloadable QR. Use the displayed URL in a separate browser profile. A QR with a loopback address can be opened on the host only. |
| Airflow | `http://127.0.0.1:28081/`. Standalone generates its own `admin` password. Read it privately with `docker compose @stack exec -T airflow cat /opt/airflow/standalone_admin_password.txt`. |
| Crew | Debug app on the emulator. Seeded usernames are `valet1@restauranta.com` through `valet3@restauranta.com`. Use the staff identity chosen by dispatch. |

The seeded admin and Crew demo passwords are defined in [the development seeder](../../backend/app/database/seed.py). Read them privately from the `password_hash=hash_password(...)` lines and enter them in the sign-in forms. Seeding requires development mode. Keep those public demonstration fixtures on the local isolated project. Airflow and service secrets are independent of the demo accounts.

### Build and install Crew

In Android Studio SDK Manager install platform-tools and Android Emulator. Use Device Manager to create an API 36 AVD if none exists. In the commands below, adjust the SDK path and AVD name to match `-list-avds`.

```powershell
flutter --version
flutter doctor -v
$Sdk = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
$Adb = Join-Path $Sdk 'platform-tools\adb.exe'
$Emulator = Join-Path $Sdk 'emulator\emulator.exe'
& $Emulator -list-avds
Start-Process -FilePath $Emulator -ArgumentList '-avd','Medium_Phone_API_36.1'
& $Adb devices -l
$Serial = 'emulator-5554'
& $Adb -s $Serial shell getprop sys.boot_completed
& $Adb -s $Serial reverse tcp:25173 tcp:25173

Push-Location frontend/valet_app
flutter pub get --enforce-lockfile
flutter build apk --debug --no-pub --dart-define=VALETIQ_API_BASE_URL=http://127.0.0.1:25173/api/v1
& $Adb -s $Serial install -r 'build/app/outputs/flutter-apk/app-debug.apk'
Pop-Location
& $Adb -s $Serial shell am start -n com.valetiq.valetiq_valet_app/.MainActivity
```

Wait for the selected device to show `device` and boot completion to return `1`. Android loopback connects to the host gateway through `adb reverse`. Reapply the mapping after restarting the AVD. Leave the `/api/v1` suffix in Crew. If the gateway port changes, change the build define, reverse mapping, browser URLs and public QR origin together.

## 4. Run the walkthrough

| Step | Operator action and expected result |
| --- | --- |
| 1–3 | Sign in to Command as platform administrator. Open **Data Platform** and select **Saffron Bistro**. Use a second browser context for the business administrator. Show **Parking Facilities** and **Workforce**, then leave **Live Operations** or **Vehicle Sessions** open. The business account has venue scope and does not have platform-wide health access. |
| 4–5 | In a Guest browser context, open the active entrance URL. Click **Request Valet Parking**, enter a unique synthetic registration and vehicle model, and click **Confirm & Request Valet**. Keep the tab open. Guest shows a digital pass and Command shows the same plate. Note the session ID through the database query below. |
| 6–8 | In Crew, sign in as the assigned valet, confirm **Available** if needed, and click **Accept Collection Task**. Choose a fuel level and record visible damage if applicable. Use **Gallery** to pick a labeled synthetic inspection image and confirm the upload message. To prepare the emulator gallery, transfer a locally created image with `adb push` as shown below. Grant location permission when requested and identify any injected location as simulated. |
| 9 | Click **Confirm Receipt & Allocate Bay** and confirm physical keys in the simulated flow. Follow the assigned facility, zone, row and bay, then click **Confirm Vehicle Parked** and confirm. Private inspection previews should render for authorized staff. Guest should update to **Vehicle Safely Parked**. |
| 10–12 | In Guest click **Retrieve My Vehicle**, then **Confirm Pickup Request**. In Crew accept the retrieval task, start retrieval, and mark ready. Guest presents the code only after readiness. Enter it in Crew and choose **Verify Code & Complete Handover**. Keep the code off the projector and out of screenshots. Both clients should show completion, and Command's ledger should show **COMPLETED**. |
| 13 | In Guest submit overall, waiting time, staff behavior, vehicle handling and communication ratings. The current warehouse exposes the five ratings. |
| 14–17 | Check the session's outbox receipts, Spark processing and Gold publication using the commands below. Wait for Bronze and Silver before manually triggering Airflow. Wait for the DAG run to succeed. |
| 18–21 | In Command choose the same venue and a UTC date window that includes the demo. Open **Business Analytics**, **Customer Feedback**, **Data Platform**, and **Intelligence**. Show observed retrieval time and the new review, the current warehouse publication and health, and advisory estimates. Linked travel in Command is a point estimate when available. Guest shows its approximate operational ticket ETA or an updating state. Demand can be unavailable with insufficient history. Research models stay offline and shadow recommendations have no custody authority. |

The supported cadence is a nominal five-second Spark micro-batch, 15-second Observatory polling and a 15-minute UTC Airflow schedule when unpaused. The publication task retries up to twice with a two-minute delay. These are configuration intervals. Startup, broker lag and processing can add delay. Use Guest or Crew refresh if the connection was interrupted.

```powershell
# Use your own labeled synthetic PNG/JPEG, never a customer photo for rehearsal.
$File = 'C:\path\to\simulated-inspection.png'
& $Adb -s $Serial push $File /sdcard/Pictures/valetiq-simulated-inspection.png
& $Adb -s $Serial shell am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///sdcard/Pictures/valetiq-simulated-inspection.png
# Optional simulated location. Longitude comes before latitude.
& $Adb -s $Serial emu geo fix 77.2170 28.6320
```

### Trace this session and publish

The following read-only checks use the database inside Docker. The UUID and plate are demonstration identifiers. Wait for the final review before reconciling.

```powershell
docker compose @stack exec -T postgres psql -U valetiq_user -d valetiq -c "SELECT s.session_id,v.registration_number,s.session_status FROM valet_sessions s JOIN vehicles v USING(vehicle_id) ORDER BY s.request_timestamp DESC LIMIT 8"
$Session = Read-Host 'Paste the session UUID for your synthetic plate'
if ($Session -notmatch '^[0-9a-fA-F-]{36}$') { throw 'Check the session UUID.' }
docker compose @stack exec -T postgres psql -U valetiq_user -d valetiq -c "SELECT event_id,event_type,kafka_partition,kafka_offset FROM outbox_events WHERE aggregate_id='$Session' ORDER BY created_at,event_id"
docker compose @stack logs --tail 30 relay spark_stream
docker compose @stack exec -T relay python -c "import sqlite3,sys; c=sqlite3.connect('file:/stream/events.sqlite?mode=ro',uri=True); print(*c.execute('SELECT s.event_id,s.event_type,s.is_synthetic,b.disposition FROM silver s JOIN bronze b USING(topic,partition_id,kafka_offset) WHERE s.aggregate_id=? ORDER BY s.kafka_offset',(sys.argv[1],)),sep=chr(10))" $Session
$Run = 'manual-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
docker compose @stack exec -T airflow airflow dags trigger valetiq_medallion_pipeline -r $Run
docker compose @stack exec -T airflow airflow dags list-runs -d valetiq_medallion_pipeline -o table
docker compose @stack exec -T postgres psql -U valetiq_user -d valetiq -c "SELECT event_id,event_type,source FROM dw.fact_event WHERE session_id='$Session' ORDER BY kafka_offset; SELECT run_id,outcome,finished_at FROM dw.run ORDER BY started_at DESC LIMIT 3"
```

Match the IDs and event types rather than assuming a fixed count. A non-null offset is the relay's recorded broker acknowledgement. A matching Bronze delivery and Silver identity followed by an operational Gold row shows the processing path. Redelivery can create duplicate raw records while Silver retains one logical event. Keep the same topic and stream volumes after restarts. For optional standalone CSV export use [the analytical runbook](ANALYTICAL_STACK.md).

## 5. Find and recover faults

Use `docker compose @stack ps -a` first. Read logs in a private terminal, since development service output may contain credentials or demo records. Stop following logs with Ctrl+C. Service restarts in this table are scoped to `.env.manual`.

| Symptom | Diagnose and recover |
| --- | --- |
| Docker engine unavailable | Run `docker version`, `docker context ls`, and `wsl --list --verbose`. Start Docker Desktop and wait for its Linux server. Use `docker --context desktop-linux version` to check that context. If it works and the default is wrong, use `docker context use desktop-linux`. Leave shared WSL and Docker running for other projects. |
| Port occupied | Run `Get-NetTCPConnection -State Listen -LocalPort 25173,28081 -ErrorAction SilentlyContinue` then `Get-Process -Id <OwningProcess>`. Pick a free port, update the ignored configuration and the URLs. Do not kill another project's process. |
| Container exits or is unhealthy | Run `docker compose @stack logs --tail 80 <service>`. Look at prerequisites in `ps -a`. After correcting configuration, run `docker compose @stack up -d --no-build <service>`. For a running failed process with unchanged settings, use `restart <service>`. |
| Migration exits nonzero | Run `docker compose @stack logs --tail 80 migrate postgres`. Check the retained project and matching database settings. After correcting the cause, rerun `docker compose @stack up -d --no-build --wait admin_dashboard`. Do not seed or stamp over a failed migration. Legacy SQL schema adoption requires the documented copy-and-verify path. |
| Redis unavailable | Check `docker compose @stack logs --tail 50 redis backend` and `/health/ready`. Restart Redis with `docker compose @stack restart redis`. Wait for readiness. Sign-in may return 503 until Redis returns. |
| Command or Guest fails to load | Check `Invoke-WebRequest -UseBasicParsing 'http://127.0.0.1:25173/valet/REST-A'`, gateway readiness, and `docker compose @stack logs --tail 80 admin_dashboard backend`. A failed migration prevents backend startup. A healthy gateway with missing asset files calls for rebuilding `backend admin_dashboard` and bringing them up. |
| Emulator or APK connection fails | Check `& $Adb devices -l`, boot completion, `& $Adb -s $Serial reverse --list` and the `/api/v1` base. Reapply the mapping. For an installation error check the build output, free AVD storage and device ABI. If signatures differ, use the same debug key or a separate clean demo AVD. Avoid uninstalling a profile with data you intend to keep. |
| WebSocket disconnects | Try refresh, then sign in again if expired. The client obtains a fresh one-use socket ticket. Confirm Redis readiness, gateway upgrade routing and the Android reverse mapping. Check gateway/backend logs without publishing tokens or ticket headers. |
| Kafka backlog | Review Observatory pending/oldest counts and `docker compose @stack logs --tail 60 kafka kafka_topics relay`. Confirm `kafka_topics` exited 0. Bring back the broker and relay with `docker compose @stack up -d --no-build --wait kafka relay`. Existing outbox records retry. Do not delete the topic or outbox. |
| Spark stops processing | Run `docker compose @stack logs --tail 80 spark_stream`. Compare broker health, topic name and stream volume. Once Kafka is healthy, use `docker compose @stack restart spark_stream`. Preserve the checkpoint and sink together. A stale worker snapshot may appear as unknown. |
| Airflow DAG fails | Check Airflow `/health`, `docker compose @stack exec -T airflow airflow dags list-import-errors -o json` and the task log for `validate_and_publish`. If the scheduler/webserver is unhealthy after cold startup, use `docker compose @stack restart airflow`, then recheck. For a failed task, correct the source error, then retry it in Airflow or trigger a new run. |
| Warehouse stale or results missing | Confirm that the matching events reached Silver, then check `dw.run` and the Airflow run. A failed publication preserves the last usable snapshot. Trigger a new publish after resolving the cause. Check Command venue, source, facility and UTC date filters. The end date is exclusive. No eligible observed retrieval is shown as unavailable. Empty Silver on first boot requires an operational event before publication. |

## 6. Stop, reset and back up

### Preserve data

Close Guest and sign out of Crew and Command. Let any intended publication finish before stopping the stack. Use these commands from the release directory with `$stack` prepared.

```powershell
docker compose @stack stop --timeout 60
docker compose @stack ps -a
& $Adb -s $Serial shell am force-stop com.valetiq.valetiq_valet_app
& $Adb -s $Serial reverse --remove tcp:25173
& $Adb -s $Serial emu kill
```

Only issue `emu kill` for the dedicated demonstration AVD after confirming its serial. A normal daily restart uses the same environment and the daily `up` command. To reset the demo safely, preserve `.env.manual` under another ignored name such as `.env.manual.previous` and create a fresh one with a new project name. The old containers and volumes remain available. `down -v` deletes the selected project's named volume data. That destructive operation is unnecessary for a reset and was not used for this handoff.

### Backup and restore

Stop the writers while keeping PostgreSQL up. Avoid redirecting a binary dump through PowerShell. Use `pg_dump -Fc -f` inside the container and copy the resulting file.

```powershell
docker compose @stack stop --timeout 60 admin_dashboard backend relay spark_stream airflow
docker compose @stack exec -T postgres pg_dump -U valetiq_user -d valetiq -Fc -f /tmp/valetiq-manual.dump
$Backup = Join-Path $env:LOCALAPPDATA ('ValetIQ-backup-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $Backup | Out-Null
docker compose @stack cp postgres:/tmp/valetiq-manual.dump $Backup
docker compose @stack cp backend:/app/uploads (Join-Path $Backup 'uploads')
docker compose @stack cp spark_stream:/stream (Join-Path $Backup 'stream')
```

Keep the backups private. The database file includes custody, outbox and Gold on this topology. The stream copy must include the checkpoint and SQLite sink from the same stopped state. This is not a complete broker or Airflow metadata backup. Use storage-specific snapshots if those also need to be recovered. For an isolated rehearsal with PostgreSQL running, restore to a uniquely named empty database. These commands leave the active database in place.

```powershell
$RestoreDb = 'valetiq_restore_' + [guid]::NewGuid().ToString('N').Substring(0,8)
docker compose @stack cp (Join-Path $Backup 'valetiq-manual.dump') postgres:/tmp/valetiq-restore.dump
docker compose @stack exec -T postgres createdb -U valetiq_user $RestoreDb
docker compose @stack exec -T postgres pg_restore -U valetiq_user --exit-on-error --no-owner -d $RestoreDb /tmp/valetiq-restore.dump
docker compose @stack exec -T postgres psql -U valetiq_user -d $RestoreDb -c "SELECT version_num FROM valetiq_schema_version; SELECT count(*) FROM valet_sessions"
```

Check the restored schema and confirm a known session before considering any cutover. Restore matching private media separately. Do not resume the relay or Spark against a mismatched topic and checkpoint. [Database recovery](OPERATIONAL_STACK.md#state-backup-and-recovery) / [Stream recovery](EVENT_STREAMING_STACK.md#controlled-replay)

## Known limits

RC1 was verified for a single-workstation, controlled academic demonstration. The API 36 emulator used a labeled gallery image and injected GPS. Physical cameras, field GPS, cellular connectivity, production capacity and full container OS advisory coverage remain outside the verified scope. The warehouse may initially show unavailable until its first publication. Older benchmark numbers and research-model results are kept in the historical reports. [Acceptance matrix](../reports/FINAL_ACCEPTANCE_MATRIX.md)

Hosted GitHub Actions passed all six automatic jobs. Streaming and analytical CI require manual dispatch and were skipped in that run. The local integration results are recorded in the Gate 2 report. [GitHub Actions run](https://github.com/AKrishnaK05/ValetIQ/actions/runs/47513684261) · [Gate 2 report](../reports/FINAL_INTEGRATION_GATE_02_REPORT.md)
