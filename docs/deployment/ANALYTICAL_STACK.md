# Operate the analytical stack

Start the Phase 4 app and streaming services before analytics. Use an environment file matching your private local PostgreSQL and Redis instances. Existing `.env` values written for a host process must use the Compose service DNS names when running in containers.

```powershell
$env:STREAMING_ENABLED = 'true'
$env:WAREHOUSE_ENABLED = 'true'
docker compose --profile app --profile streaming up -d --build admin_dashboard relay spark_stream
docker compose --profile app --profile streaming --profile airflow up -d --build airflow
```

On a fresh stream store, the first event creates the SQLite tables. Trigger an operational request or wait for the normal stream. Airflow 2.9.2 uses Python 3.11, LocalExecutor, separate PostgreSQL metadata and a persistent Airflow home for logs. The localhost UI defaults to port 8080. Retrieve the standalone-generated admin password from `standalone_admin_password.txt` inside the Airflow container in a private terminal. Open the UI and unpause `valetiq_medallion_pipeline`. For a non-disposable deployment configure a unique metadata password and web secret in the ignored environment file. Use the UI and CLI only over localhost.

The DAG schedules finite publication every 15 minutes in UTC. Logical intervals schedule a processing opportunity. The canonical ingestion cursor, rather than the logical date, determines eligible events. Catch-up is disabled, runs are serialized, and the publication task retries twice with a two-minute delay. Failed runs are visible in Airflow logs and the warehouse run ledger. The default stack has no external failure notification integration. The scheduler heartbeat is checked inside Compose. Spark remains a continuous independent consumer.

To publish immediately without the scheduler, or to explicitly backfill the retained canonical topic:

```powershell
docker compose --profile app --profile streaming exec -T relay python -m data_engineering.warehouse.publish
docker compose --profile app --profile streaming exec -T relay python -m data_engineering.warehouse.publish --backfill
```

The UI also accepts a manual trigger with `{"backfill":true}`. Backfill scans retained Silver and idempotently merges event UUIDs. It does not rewind the ingestion cursor or synthesize historical capacity samples. Replays on isolated topics remain isolated. Never point a live warehouse at a test or replay topic. The latest run and published freshness are available from the platform health API.

Use a disposable stack for verification:

```powershell
python -B infrastructure/testing/verify_analytical_stack.py --airflow
```

The verifier creates a unique project with independent databases and volume names. It takes down its containers and retains volumes. The default does not delete application or verification storage. Back up the Phase 4 stream and checkpoint together and use PostgreSQL backups to preserve published state and capacity samples. Restore related state together to the extent possible, compare cursor anchors and run reconciliation before resuming publication.

## Optional CSV export

Export the latest committed operational snapshot using the existing publisher-side export command. Its legacy module name remains part of the integrated source.

```powershell
$stack = @('--env-file','.env.manual','--profile','app','--profile','streaming','--profile','airflow')
$export = Join-Path $env:LOCALAPPDATA ('ValetIQ-export-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $export | Out-Null
docker compose @stack exec -T relay python -m data_engineering.warehouse.export_bi /tmp/valetiq-csv
docker compose @stack cp relay:/tmp/valetiq-csv/. $export
```

Open `current.json` for the publication ID, timestamp and generation directory. Use the CSVs from that one directory together. They include sessions, reviews, workforce, parking, capacity, dimensions and quality checks. Command remains the supported interactive reporting surface.

## Reproduce the synthetic demo

Use a new Compose project and a dedicated topic. The small configuration uses seed 42 and seven simulated days. The generator creates its usual research Parquet files and a canonical `stream_events.v1.jsonl` export. Stream only the canonical JSONL.

```powershell
$demo = Join-Path (Get-Location) 'data/warehouse/research-demo'
python -B data_generation/generate_dataset.py --config data_generation/config.analytics_demo.yaml --output-dir $demo
$env:KAFKA_EVENT_TOPIC = 'valetiq.replay.analytics-demo'
docker compose -p valetiq-research-demo --env-file .env.example --profile streaming up -d --build relay spark_stream
docker compose -p valetiq-research-demo --env-file .env.example --profile streaming run --rm --no-deps -v "${demo}:/research:ro" relay python -m data_engineering.kafka.replay_sample --jsonl /research/stream_events.v1.jsonl --limit 1000 --publish-to valetiq.replay.analytics-demo
docker compose -p valetiq-research-demo --env-file .env.example --profile streaming exec -T relay python -m data_engineering.warehouse.publish
docker compose -p valetiq-research-demo --env-file .env.example --profile streaming exec postgres psql -U valetiq_user -d valetiq -c "SELECT source, outcome, count(*) FROM dw.session_metrics GROUP BY 1,2 ORDER BY 1,2"
```

Allow Spark to drain the broker before the last two commands. Repeat publication until the synthetic Bronze/Silver inventory stabilizes at 648 received and 647 validated events. Expect 62 completed and two incomplete synthetic sessions. The simulator's cancelled sessions only emit request events, which gives Gold no cancellation event to classify. The operational cohort is empty in this project. Reset the shell's `KAFKA_EVENT_TOPIC` before starting the regular platform. Preserve project volumes when stopping the demo.
