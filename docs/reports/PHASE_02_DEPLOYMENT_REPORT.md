# Phase 2 deployment and database reliability

## Executive summary

Phase 2 establishes a dedicated Alembic deployment step, an operational Compose stack on a loopback gateway, a packaged customer QR application, and readiness backed by real PostgreSQL and Redis. It addresses D1, D2, D3, D5, S6, and the operational portions of Q1 and Q2 from the [repository audit](../audits/REPOSITORY_AUDIT.md). The [operational runbook](../deployment/OPERATIONAL_STACK.md) contains deployment, adoption, backup, and verification instructions.

## Baseline and safety

- Initial branch `refactor/valetiq-improvements` was clean at `9e20daf`. All five Phase 1 Dart files were present in Git and matched their recorded backup by SHA-256. Phase 1 image and mobile verification evidence was reviewed.
- Docker Engine 29.5.3 and Compose v5.1.4 were available. Redis 7 Alpine and PostgreSQL 15 were present. The isolated build pulled the configured PostgreSQL 15 Alpine image.
- Docker containers, volumes, ports, and networks were inventoried before changes. No existing ValetIQ PostgreSQL project was identified. The local SQLite file was read only for schema inspection. The 331,776-byte file had the QR columns but lacked the two QR unique indexes, and no old Alembic revision table appeared. Shared deployment history could not be established from the workstation.
- The original full Compose configuration parsed and the original backend suite passed 11 tests in 39.67 seconds. That suite used temporary SQLite and a test Redis substitute.
- All deployment tests used unique Compose projects, synthetic identities, and disposable database and media volumes. Cleanup excluded volume removal. Existing local SQLite, unrelated containers, volumes, historical revisions, model artifacts, and Flutter sources were preserved.

## Changes and decisions

### Database authority

Alembic uses the async application drivers. A frozen, independent operational revision `0003_operational_baseline` records its head in `valetiq_schema_version`. The original `0001` and `0002` files are unchanged, as is the historical `docs/database/schema.sql`. The latter is no longer mounted for initialization. Neither backend startup nor demo seeding performs DDL. PostgreSQL upgrades use a transaction-scoped advisory lock, and adoption verifies installed object definitions before writing the new revision.

The [schema inventory](../database/SCHEMA_INVENTORY.md) lists 19 application tables, 194 columns, 11 native PostgreSQL enum types, database and ORM defaults, relationships, indexes, predicates, and SQLite and original SQL differences. Both active assignment uniqueness rules are preserved. PostgreSQL also enforces the domain checks from the historical bootstrap schema.

| Source layout | Handling |
| --- | --- |
| Empty PostgreSQL | Frozen schema created and checked at the operational head. |
| Compatible ORM-created PostgreSQL | Explicit verification supports the unversioned layout and compatible layouts carrying the old `0001` or `0002` stamp. Known QR differences are repaired additively. Historical stamps and existing values remain in place. |
| Original UUID and JSONB SQL bootstrap | Detected and rejected before committing DDL or a revision marker. The runbook specifies a separate logical copy into a fresh database. That conversion was not performed. |
| SQLite development | Fresh SQLite and a synthetic copy of the known QR-column-without-indexes layout were tested. The migration refuses orphaned references and unsupported drift. The workstation's original developer database was not upgraded. |

### Deployment and configuration

The `app` profile starts PostgreSQL and Redis privately, runs one migration, then gates the backend and gateway on dependency health. A separate local-only seed command is optional. The gateway is bound to loopback, keeps the existing admin and API routes, proxies `/ws/` with upgrades, and uses Docker DNS for backend replacement. PostgreSQL, Redis AOF, and inspection media have distinct persistent volumes.

The production overlay requires explicit signing and service credentials, CORS configuration, and a configured HTTPS public origin. The application rejects development and placeholder signing values and checks authenticated database and Redis URLs. Secrets are injected at runtime, excluded from the Docker context, and kept out of verification output. The gateway suppresses raw URL access logging and application logs use route templates.

The customer SPA builds from its npm lockfile in a dedicated Node stage. Its assets are packaged into the existing backend serving path, so direct `/valet/<identifier>` navigation uses the same process and origin as the customer API and WebSockets. No host-generated customer assets are needed.

### Redis policy

Memory Redis is an explicit single-process development choice or an injected test substitute. The production service uses the shared server and probes it directly. Rate-limited endpoints fail safely with 503 if Redis is unavailable. The counter increment and initial expiry run atomically, and the script repairs a pre-existing counter with no TTL. Database-backed operations remain authoritative and can continue in a Redis-only outage. Realtime is best effort, and affected WebSockets close with 1013. Later Redis commands can reconnect on the same application process.

See the ADRs for [migration authority](../architecture/decisions/0001-database-migration-authority.md), [deployment topology](../architecture/decisions/0002-operational-deployment-topology.md), and [Redis failure policy](../architecture/decisions/0003-redis-failure-policy.md).

## Verification approach

The clean source inputs were exported from `git archive 9e20daf` and overlaid with the Phase 2 changes. The export included the accepted Flutter sources, lockfiles, and native runner. Existing `.env`, SQLite files, `node_modules`, web builds, and Android host configuration were absent. Separate UI changes that appeared in the main working tree during this phase were excluded and left untouched.

The verification harness builds both operational images, makes a disposable production-oriented Compose project, and uses read-only mounts for the PostgreSQL/Redis test suite. It uses the gateway for smoke and outage checks and creates additional databases only under the disposable test naming convention.

| Command or check | Evidence |
| --- | --- |
| `docker compose --env-file .env.example --profile full config --quiet` | Passed. This verifies configuration syntax. |
| Development image build, `run --rm seed`, and `up --no-build --wait` with a dedicated project | Seed, migrations, PostgreSQL, Redis, API, and gateway succeeded. Seeded `/valet/REST-A` and its customer lookup both returned 200. |
| `python -m app.database.migrate` twice and `python -m app.database.migrate check` on disposable SQLite | Both upgrades and the drift check succeeded. |
| `python -B -m pytest -p no:cacheprovider -q backend/tests` on the scoped export | 11 passed in 45.58 seconds. |
| Python AST parse on the scoped export | All 102 Python files parsed. |
| `flutter pub get --enforce-lockfile`, `flutter analyze --no-pub`, `flutter test --no-pub` on the scoped export | Lockfile accepted, no analyzer issues, 1 original widget test passed. Android debug APK build remains supported by the observed Phase 1 build. |

### Operational journey and failure recovery

The final scoped export passed `python -B infrastructure/testing/verify_operational_stack.py --recovery --chrome "<path-to-chrome>"` with exit code 0. The PostgreSQL and Redis suite reported **8 passed in 38.52 seconds**. The final run used the disposable Compose project `valetiq-verify-2c8cdc5e84`.

| Check | Observed result |
| --- | --- |
| Images and startup | Backend/customer and admin images built from the scoped source, with TypeScript and production asset compilation in their Node stages. PostgreSQL and Redis became healthy, migration exited successfully, and backend readiness and gateway health passed. The sole host port was the loopback gateway. |
| Schema tests | Concurrent fresh upgrades serialized. Repeat upgrade and ORM drift checks succeeded. Supported ORM-era variants preserved fixture records and legacy stamps. A modified partial index was rejected. An original SQL schema fixture was rejected without losing its fixture or gaining an operational stamp. |
| PostgreSQL invariants | Both partial unique indexes rejected conflicting active assignments. Rollback preserved only the original records. A second transaction skipped a locked slot using PostgreSQL locks, and releasing the assignment made the slot reusable. |
| Redis commands | Concurrent increments produced one ordered fixed-window count sequence. Counters expired, counters without a TTL were repaired, and the same client issued commands again after a pool disconnect. |
| QR, auth and realtime | Synthetic business, facility, spaces, and authorized valet were created. The generated QR used the configured HTTPS origin. Admin and customer JavaScript and CSS returned 200 through the gateway. Customer registration created a ticket, and authenticated admin and customer WebSockets received session updates. Inspection, photo upload, and confirmed parking succeeded. |
| Browser | Headless Chrome opened the customer QR deep link and rendered the venue after a true reload. The admin dashboard rendered the same ticket using the synthetic session authenticated by REST. |
| Missing or development signing secrets | Compose rejected missing JWT and OTP settings before startup. The FastAPI lifespan rejected a development signing value. The failure and smoke checks found no tested disposable signing values, service passwords, QR code, or ticket and socket credentials in the captured application and gateway logs. |
| Redis unavailable | Liveness stayed 200. Readiness returned 503 with PostgreSQL true and Redis false. Login returned 503 with `RATE_LIMIT_UNAVAILABLE`. The existing session remained readable and the live socket closed with code 1013. Restarting Redis restored readiness and successful login through the same backend container. |
| PostgreSQL unavailable | Liveness stayed 200. Readiness returned 503 with PostgreSQL false and Redis true. A database-backed session read returned a sanitized 500. Restarting PostgreSQL restored readiness and a successful read. |
| Migration fails | A disposable URL pointed to a nonexistent database. Migration exited unsuccessfully and Compose withheld backend and gateway startup. Restoring the URL allowed migration and startup to succeed. |
| Restart and replacement | A backend restart preserved the session. Recreating the isolated containers without removing volumes preserved the session and identical uploaded photo bytes. |
| Backup and restore | `pg_dump -Fc` and `pg_restore --exit-on-error --no-owner` into a second disposable database preserved the fixture session and passed the migration drift check. Media backup restoration was not exercised. |

## File and Git summary

- **Database** Changed `backend/alembic.ini`, `backend/alembic/env.py`, the seeder, and the Alembic version floor. Added the operational revision, migration entrypoint, frozen schema, and schema verifier. Added three PostgreSQL/Redis integration test files and reset the existing test Redis override after each use.
- **Backend reliability** Updated `backend/app/main.py`, `api/ws.py`, `api/v1/businesses.py`, `core/config.py`, `core/middleware.py`, `core/rate_limit.py`, `core/redis_client.py`, and `services/event_bus.py`.
- **Infrastructure** Updated `docker-compose.yml`, `.env.example`, `.dockerignore`, the backend Dockerfile, Nginx config, local PowerShell launcher, and GitHub Actions. Added the production Compose overlay and the two operational verification scripts.
- **Documentation** Updated the README and architecture overview. Added three ADRs, the schema inventory, deployment runbook, and this report.

The Phase 2 working diff contains 22 modified tracked files and 16 new files. Tracked diffs account for 576 insertions and 336 deletions, excluding new files and concurrent UI work. The scoped `git diff --check` passed. The final workspace was on `ui/phase-01-design-system` at the same commit `9e20daf` after a branch change during the session. Phase 2 did not switch branches. The Git index is empty. No Phase 2 tracked files were removed, staged, committed, pushed, or merged. The new CI job ran through its entrypoint locally. GitHub Actions has not run for the uncommitted changes.

**Suggested commit message** `Establish Alembic deployment and verify the operational stack`

## Remaining limits and Phase 3 readiness

The scoped acceptance checks passed for a fresh operational deployment and the tested adoption paths. The original SQL layout has a verified refusal and a documented conversion plan. It has no verified upgrade result.

Unknown historical schemas and the original UUID SQL layout require a separately approved, reconciled data-copy exercise on a restored source database. No existing PostgreSQL migration history was overwritten. Public TLS, managed-service routing, production-only identity provisioning, and device networking remain unverified. The loopback media route still has the original static-read behavior and must remain private before Phase 3. Redis Pub/Sub does not replay missed frames. Kafka, Spark, Airflow processing, BI, and model work are outside this deployment.

Phase 3 can build on the isolated migrated PostgreSQL and Redis setup. Confirm the shared-facility access policy, media access and retention design, and physical handover authorization before changing those flows or exposing the application.
