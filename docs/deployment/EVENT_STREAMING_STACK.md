# Deploy and verify the event streaming stack

Run these commands from the permanent ValetIQ checkout described in the [manual operation guide](MANUAL_OPERATION_GUIDE.md). The local multi-service demonstration needs Docker Desktop in Linux-container mode, space for the Kafka and Spark images and their volumes, and enough memory for a 1 GiB Spark driver, 512 MiB broker heap and the existing app stack. Allow about 5 GiB total Docker memory as a starting point. Build requires access to Docker Hub, Debian mirrors, PyPI and Maven Central. Images use Apache Kafka 3.7.2 in KRaft mode, CPython 3.11.13, Debian OpenJDK 17, PySpark 3.5.5 and the Spark Kafka 3.5.5 connector for Scala 2.12. The connector and transitive JARs are installed at image-build time. The runtime does not download packages on the private service network. SQLite is included with Python and requires a local POSIX volume.

## Startup and shutdown

Start the operational stack with the app profile.

```sh
docker compose --env-file .env.example --profile app up -d --build
```

Add these settings to a copy of the intended project's environment file. Keep its existing database URL and secrets.

```dotenv
STREAMING_ENABLED=true
KAFKA_EVENT_TOPIC=valetiq.operations.events
```

Use that environment to start and inspect the streaming services.

```sh
docker compose --env-file .env.streaming --profile app --profile streaming up -d --build
docker compose --env-file .env.streaming --profile app --profile streaming ps -a
docker compose --env-file .env.streaming --profile app --profile streaming logs --tail 60 relay spark_stream
```

Provision `OUTBOX_PG_DSN` explicitly for external PostgreSQL or independently configured application database URLs. In a hardened deployment, grant a dedicated relay role only required read and update access to the outbox. Set streaming health configuration on the API deployment that mounts the worker status volume read-only. Keep Kafka and its controller on private networks.

The application keeps accepting writes while these analytical services are stopped.

```sh
docker compose --env-file .env.streaming --profile app --profile streaming stop spark_stream relay kafka
```

Restart with `up -d` on the same project and environment. Reuse the broker and stream volumes. The authenticated Data Platform route and service logs show heartbeat state, quarantine counts, offset progress and freshness. Use the relay container's read-only stream volume to inspect quarantined metadata.

```sh
docker compose --env-file .env.streaming --profile app --profile streaming exec -T relay python -c "import sqlite3; db=sqlite3.connect('file:/stream/events.sqlite?mode=ro',uri=True); print(db.execute('SELECT reason,count(*) FROM quarantine GROUP BY reason').fetchall())"
```

## Controlled replay

Use a separate private topic with the `valetiq.replay.` prefix and a new volume for each unrelated destination. The example uses `valetiq.replay.demo`.

```sh
docker compose --env-file .env.streaming --profile app --profile streaming run --rm --no-deps kafka_topics --bootstrap-server kafka:9092 --create --if-not-exists --topic valetiq.replay.demo --partitions 3 --replication-factor 1 --config retention.ms=86400000
docker compose --env-file .env.streaming --profile app --profile streaming exec -T relay python -m data_engineering.kafka.replay_sample --bronze /stream/events.sqlite --limit 50
docker compose --env-file .env.streaming --profile app --profile streaming exec -T relay python -m data_engineering.kafka.replay_sample --bronze /stream/events.sqlite --limit 50 --publish-to valetiq.replay.demo
docker compose --env-file .env.streaming --profile app --profile streaming run --rm --no-deps -e KAFKA_EVENT_TOPIC=valetiq.replay.demo -e STREAM_DATA_DIR=/replay -e STREAM_STATUS_DIR=/replay -v valetiq-replay-demo:/replay spark_stream --mode available-now
```

The replay utility also accepts reviewed canonical `--jsonl` and dry-run export from a selected `--unconfirmed-outbox SESSION_UUID`. Correct rejected Kafka records only after authorized inspection of their original offset within retention. Prepare canonical JSONL without sensitive data, preserve original logical IDs where known, and validate in dry run before publishing. Reconcile the isolated output before any rollout. Analytical replay has no connection to API custody transitions.

For a checkpoint incident, stop Spark, retain a snapshot of the volume, compare the checkpoint with the broker's retained offsets and confirm topic identity. Restore the prior checkpoint and storage together or catch up from retained events or Bronze in a separate replay volume. Do not delete live offsets or recreate a topic under its old identity to repair a retention gap.

## Disposable verification

```sh
python -m pip install "httpx>=0.27" "websockets>=15"
python -B infrastructure/testing/verify_streaming_stack.py
```

The verifier chooses an isolated Compose project, gateway port, test database and topic, and leaves its volumes available for inspection. It builds the images, runs the PostgreSQL and Redis regression suite, completes a real QR lifecycle during a Kafka outage, reconciles the lifecycle events after recovery, and measures two deterministic synthetic bursts. The second burst runs while Spark is stopped and verifies checkpoint recovery after replacement. The verifier also checks Bronze replay through available-now and verifies broker offsets after replacement. The same verifier is a manually enabled CI job.
