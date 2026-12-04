# ValetIQ demonstration cheat sheet

Open PowerShell after Docker Desktop reports a running Linux engine. The first-time setup and seeded account procedure are in the [manual guide](MANUAL_OPERATION_GUIDE.md).

```powershell
Set-Location -LiteralPath 'C:\Users\adwai\OneDrive\Documents\LPU\ValetIQ-release'
$stack = @('--env-file','.env.manual','--profile','app','--profile','streaming','--profile','airflow')
docker version
docker compose @stack config --quiet
# Run build only on first setup or after source changes.
docker compose @stack build backend admin_dashboard relay spark_stream airflow
docker compose @stack up -d --no-build --wait --wait-timeout 360 admin_dashboard relay spark_stream airflow
# Seed once on a fresh project, after migration exits 0.
# docker compose @stack --profile seed run --rm --no-deps seed
docker compose @stack ps -a
Invoke-RestMethod 'http://127.0.0.1:25173/health/ready'
Invoke-RestMethod 'http://127.0.0.1:28081/health'
```

| Surface | Location |
| --- | --- |
| Command | `http://127.0.0.1:25173/` |
| Guest | `http://127.0.0.1:25173/valet/REST-A` or the active link in **QR Management** |
| Airflow | `http://127.0.0.1:28081/` |
| Crew | API base `http://127.0.0.1:25173/api/v1` via `adb -s emulator-5554 reverse tcp:25173 tcp:25173` |

1. Open Command as platform admin, then use a separate session for the business admin. Show facilities, workforce and live operations.
2. Open Guest from the QR link and register a unique synthetic plate. Match the ticket in Command.
3. In Crew accept collection, inspect, upload a labeled emulator gallery photo, confirm receipt and park at the allocated bay.
4. In Guest request retrieval. In Crew accept retrieval, start and mark ready. Enter the Guest code privately in Crew and confirm completed custody.
5. Submit the five Guest ratings. Trace the IDs through outbox, Kafka and Spark. Trigger Airflow after Silver catches up. Show Analytics, Feedback, Observatory and advisory Intelligence.

```powershell
docker compose @stack logs --tail 40 relay spark_stream
docker compose @stack exec -T airflow airflow dags unpause valetiq_medallion_pipeline
$Run = 'demo-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
docker compose @stack exec -T airflow airflow dags trigger valetiq_medallion_pipeline -r $Run
docker compose @stack exec -T airflow airflow dags list-runs -d valetiq_medallion_pipeline -o table
```

Allow the nominal 5-second Spark trigger and 15-second Observatory refresh, then wait for Airflow success. Scheduled Gold publication is every 15 minutes UTC. For failures run `docker compose @stack ps -a` and `docker compose @stack logs --tail 60 <service>`. Check readiness and the ADB reverse mapping before retrying a client.

```powershell
docker compose @stack stop --timeout 60
docker compose @stack ps -a
adb -s emulator-5554 shell am force-stop com.valetiq.valetiq_valet_app
adb -s emulator-5554 emu kill
```

Confirm the emulator serial and that it is dedicated to this demo. This shutdown keeps the project data. If ADB is not on PATH use the full SDK path from the manual guide.
