# ValetIQ operational deployment

Use the `app` profile for PostgreSQL, Redis, migrations, API, admin, and customer QR. The gateway is the only published application service and binds to `127.0.0.1`. Set `GATEWAY_PORT` in an ignored environment file to select a different port. PostgreSQL and Redis are reachable only inside the operational network. The default profile can run those two services without publishing them.

## Local development

Use Python 3.11, Node 20/npm, and Docker Compose with `--wait`. The [README](../../README.md) has the separate host-only SQLite and Vite workflow. It targets `backend/valetiq_local.db` explicitly and uses memory Redis for one-process development. For a LAN phone in a controlled development network, bind the host API to the chosen LAN interface and set `PUBLIC_BASE_URL` to the reachable development origin. Do not use an emulator or loopback address in a QR intended for a separate device.

From the repository root, use a new project name the first time:

```powershell
docker compose -p valetiq-local --env-file .env.example --profile app config --quiet
docker compose -p valetiq-local --env-file .env.example --profile app build backend admin_dashboard
docker compose -p valetiq-local --env-file .env.example --profile app run --rm seed
docker compose -p valetiq-local --env-file .env.example --profile app up --no-build --wait
docker compose -p valetiq-local --env-file .env.example --profile app ps -a
```

Seeding is optional, inserts only development demo data, and runs after an upgraded database. The web apps are available at `http://127.0.0.1:5173/` and, after demo seeding, `http://127.0.0.1:5173/valet/REST-A`. The backend versioned API is under `/api/v1`, customer calls under `/api/customer`, and realtime under `/ws/`. Open `/health/live` and `/health/ready` at the gateway. The readiness JSON exposes only the database and Redis booleans and combined state. Backend metrics stay on the internal network. Existing development media links use `/uploads/`.

`docker compose -p valetiq-local --env-file .env.example --profile app stop` stops the services and leaves data in place. Keep the same project name for a normal restart. Changing it creates distinct project-scoped volumes.

## Production-oriented configuration

Use an ignored `.env.production` or secrets injected by the deployment environment. Treat credentials and Docker access as privileged. Config validation should use `config --quiet`.

| Setting | Provisioning |
| --- | --- |
| `APP_ENV` | The production overlay sets `production`. |
| `SECRET_KEY`, `OTP_HMAC_SECRET` | Generate independent signing secrets. Use 32 random bytes or more for each and encode as hex. The application rejects missing, placeholder, and development signing secrets. |
| `POSTGRES_USER`, `POSTGRES_DB`, `POSTGRES_PASSWORD`, `DATABASE_URL` | Provision PostgreSQL database and credentials. Use `postgresql+asyncpg://<user>:<encoded-password>@postgres:5432/<database>` for the bundled service. Keep the URL and server settings consistent. |
| `REDIS_PASSWORD`, `REDIS_URL` | Generate a dedicated password. Use `redis://:<encoded-password>@redis:6379/0` for the bundled server, or `rediss://` at a provisioned TLS Redis endpoint. Compose always sets server mode and enables shared rate limiting. |
| `PUBLIC_BASE_URL`, `CORS_ORIGINS` | Use the intended HTTPS origin, with no path. Set CORS as a JSON array of explicit HTTPS origins. Same-origin clients use relative REST and WebSocket paths. |
| `ENABLE_BACKGROUND_WORKERS`, `REMINDER_POLL_INTERVAL_SEC` | Leave reminders disabled until needed. If enabled, use a single worker process pending durable work claims. The setting does not affect schema migrations. |
| `NOTIFICATION_CHANNEL`, `LOCAL_MEDIA_DIR` | Preserve the in-app channel. Compose stores media at `/app/uploads` on the named media volume. A host-only API can set its local media path explicitly. |

Use URL-encoded credentials in connection URLs when credentials contain reserved characters. The bundled container receives the unencoded value. Using random hex avoids encoding ambiguities. The bootstrap password on an existing PostgreSQL volume only changes through a deliberate database credential rotation. Editing `POSTGRES_PASSWORD` in a file does not rotate an existing role.

```powershell
docker compose -p valetiq-ops --env-file .env.production -f docker-compose.yml -f docker-compose.production.yml --profile app config --quiet
docker compose -p valetiq-ops --env-file .env.production -f docker-compose.yml -f docker-compose.production.yml --profile app build backend admin_dashboard
docker compose -p valetiq-ops --env-file .env.production -f docker-compose.yml -f docker-compose.production.yml --profile app up --no-build --wait
```

The one-shot migration starts after PostgreSQL health. The backend starts after successful migration and healthy Redis, then readiness gates the gateway. Skip demo seeding in production. Use a separate controlled identity provisioning process. The bundled database role owns the database and is suitable for the isolated deployment exercise. For externally operated PostgreSQL, provision distinct migration and application roles, configure a controlled migration job under the migration role, and limit runtime grants before exposure. A managed PostgreSQL or Redis endpoint also requires explicit private routing because the bundled application network has no external route.

Terminate TLS at a trusted host or managed ingress forwarding to the loopback gateway. Configure WebSocket upgrade, trusted client IP and scheme forwarding, and token-safe logging on that ingress. Verify the public QR origin against the TLS endpoint before distribution. The loopback stack is ready for deployment testing. Public HTTPS, externally managed identity provisioning, and inspection-media authorization remain separate gates. Keep the deployment private while the Phase 3 findings remain open.

## Database upgrade and adoption

Use `python -m app.database.migrate` for online upgrades and `python -m app.database.migrate check` for schema and ORM drift. Set the correct `DATABASE_URL` explicitly. The production resource must be backed up and rehearsed on a restore before migration. The API and seed commands do not create or upgrade tables.

| Starting point | Supported path |
| --- | --- |
| Empty PostgreSQL 15 database | The migration creates all required OLTP tables, keys, indexes, enum types, and domain checks. Repeated execution validates the head. |
| ORM-created PostgreSQL, unversioned or stamped `0001_initial_schema` / `0002_qr_customer_web_app` | Verify a restored copy using the migration command. It fills missing QR columns or unique indexes and adds canonical database checks. It preserves existing IDs, rows, QR values, and old revision records. Mismatched types, constraints, unsupported stamps, or invalid data stop the operation. |
| Original PostgreSQL `docs/database/schema.sql` layout | In-place adoption is unsupported. The migration detects the native UUID or old pricing column and exits. See the copy-and-verify plan below. |
| Existing SQLite dev database | Stop writers and take a SQLite backup. Run the migration against a copy first. The known ORM-era shape, including QR columns added without QR indexes, can be adopted after verification. Foreign-key violations or duplicate existing non-null QR values prevent adoption. SQLite remains a development target. |

**Original SQL bootstrap copy-and-verify plan.** Preserve the original volume, take a logical dump, and restore it into an isolated source database. Create a separate empty target via Alembic. Load all 19 tables in dependency order, preserving IDs, foreign-key relationships, timestamps, and existing values. Map UUIDs to their text form, native legacy enums through their labels to canonical enums, JSONB to JSON, and `businesses.pricing_config` to `pricing_configuration`. Check inherited text password hashes against the target length before loading. Supply the additive GPS flag with false and new QR tokens as null where missing. Classify the request channel from known provenance when available. Compare row counts and key sets, check FK references and indexes, and run authentication and session smoke tests against the target before scheduling cutover. This conversion is a planned procedure. Verification covers detection and rollback.

Downgrades are unsupported. Restore the pre-upgrade database backup to a separate database and switch connections only after verifying the restored copy. The [schema inventory](../database/SCHEMA_INVENTORY.md) documents the differences across PostgreSQL and SQLite variants.

## State, backup, and recovery

The `postgres_data` volume holds operational records, including the durable outbox. The `media_data` volume holds photos and other uploaded files, and `redis_data` holds Redis AOF files. Give each production environment its own project name and volumes. Database and media backups need aligned recovery points so restored inspection rows can resolve their corresponding files.

For a disposable stack, use `pg_dump -Fc` from the PostgreSQL container and transfer the resulting file with `docker compose cp`. Restore with `pg_restore --exit-on-error --no-owner -d <new-empty-database>`. Keep backup files encrypted and access-restricted. Verify the restored database with the drift command and check a known session. Snapshot media separately with the process quiesced or with a storage-specific consistent snapshot. Redis is a rate-limit and ephemeral messaging dependency. Restoring old counters is an operations decision, while missed Pub/Sub frames are recovered through current REST state.

During a dependency outage, liveness remains 200. Readiness is 503 when a required dependency fails. Redis-protected requests fail closed with 503. Database-only reads can continue during a Redis outage. Later calls reconnect when Redis returns, and PostgreSQL pooled connections are checked before reuse. Database-backed API calls can return a sanitized 500 during a PostgreSQL outage. Nginx may return 502 briefly during backend replacement.

## Disposable verification

Run with Docker, Python 3.11, `httpx`, and `websockets>=15`.

```powershell
python -B infrastructure/testing/verify_operational_stack.py --recovery
```

Add `--chrome "<path-to-chrome>"` for browser navigation, reload, and rendered admin ticket checks. The verifier generates a unique project name, one-use configuration, a loopback port, and synthetic identities. It creates dedicated test databases and volumes. Recovery exercises only that project. Its cleanup stops and removes its test containers and leaves volumes in place. Reports should contain status and aggregate test results only.

The optional `streaming`, `data`, `airflow`, and `full` profiles remain separate development infrastructure. Validation of Compose syntax does not establish Kafka, Spark, Airflow, warehouse, or Power BI integration.
