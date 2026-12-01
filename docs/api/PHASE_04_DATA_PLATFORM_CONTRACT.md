# Phase 4 Data Platform contract

`GET /api/v1/platform/health` uses a normal staff bearer credential and requires `SUPER_ADMIN`. Unauthenticated or invalid credentials receive 401, and an authenticated non-platform role receives 403. Fields are global and the route emits no customer, tenant, payload or credential data.

## Response version 1

| Location | Meaning |
| --- | --- |
| `version` | Integer, currently 1 |
| `observed_at` | UTC observation time |
| `database`, `redis`, `kafka` | Dependency states. Kafka reflects recent topic leadership metadata observed by the relay. |
| `outbox.pending` | All unpublished, nonterminal rows, including claimed and scheduled rows |
| `outbox.terminal` | Unpublished rows with a terminal validation failure |
| `outbox.retry_count` | Lifetime sum of stored failed attempts across retained rows, including terminal attempts |
| `outbox.legacy_unconfirmed` | Historic publication markers without broker receipts |
| `outbox.last_confirmed_publication_at` | UTC timestamp of the latest receipt recorded in PostgreSQL, or null |
| `outbox.oldest_pending_age_seconds` | Oldest currently pending row age at observation, or null |
| `relay`, `spark` | Component status snapshots. Optional diagnostic fields are omitted before measurement. |
| `spark.batch` | Last completed sink batch's received, validated, quarantined, duplicates and offset replays, with batch ID and processing duration in seconds. An initial empty batch can report zero counters. |
| `spark.batch.operational_validated`, `spark.batch.synthetic_validated` | New logical records accepted in that batch for each source |
| `spark.input_rows`, `spark.processed_rows_per_second` | Input size and processing rate for the most recent Spark progress interval, or null before progress is available |
| `spark.batch.last_operational_ingested_at` | Last arrival into operational Silver, UTC or null |
| `spark.batch.latest_operational_event_timestamp` | Maximum operational Silver business-event time, UTC or null. Synthetic traffic does not advance it. |
| `spark.offsets` | Spark's last progress start, end and latest offset maps. Spark exposes them as JSON strings where available. |

States include `healthy`, `starting`, `degraded`, `unavailable`, `unknown` and `not_configured`. A missing or stale worker snapshot produces `unknown` after 60 seconds. An unconfigured analytical profile returns `not_configured` for relay, Kafka and Spark. Development memory mode returns `not_configured` for the Redis server. A database/authentication outage may prevent an authenticated response entirely. Existing `/health/ready` remains the operational readiness endpoint and reflects database/Redis readiness.

This example represents a disconnected analytical profile with committed events waiting for delivery.

```json
{
  "version": 1,
  "observed_at": "2025-01-15T13:20:00Z",
  "database": "healthy",
  "redis": "healthy",
  "kafka": "not_configured",
  "relay": {"status": "not_configured"},
  "spark": {"status": "not_configured"},
  "outbox": {
    "pending": 12,
    "terminal": 0,
    "retry_count": 0,
    "legacy_unconfirmed": 0,
    "last_confirmed_publication_at": null,
    "oldest_pending_age_seconds": 14.2
  }
}
```

Use a slower polling cadence such as 15 seconds. Show statuses and their observation times directly. Use null or omitted metrics as unavailable values. Label batch counts with their batch ID and keep them separate from outbox totals. Compute freshness as observation time minus the latest operational timestamp, and distinguish it from processing duration and checkpoint progress.
