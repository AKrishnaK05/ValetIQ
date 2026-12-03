# Phase 5 analytics API

The existing live and legacy historical endpoints retain their contracts. Use the new warehouse endpoints for published historical analytics. All clocks and windows are UTC.

Each warehouse request reads a single PostgreSQL publication through a repeatable-read transaction.

## GET /api/v1/analytics/warehouse

Requires a bearer token for a business administrator or platform administrator. A business admin is scoped to their authenticated business and receives 403 for another business. A platform admin can scope to a venue or omit the venue filter.

| Parameter | Meaning |
| --- | --- |
| `start_date`, `end_date` | ISO dates. Start inclusive, end exclusive, 1–366 days. Default end is tomorrow UTC and default start is 30 days before end. |
| `business_id`, `facility_id` | Optional UUIDs. A valid facility without in-scope records produces empty results. Sessions, reviews and workforce use the session's latest assigned facility. Parking usage uses each assignment's actual facility. |
| `source` | `operational` by default. `synthetic` is an explicit platform-admin-only research selection. |

| Response field | Definition |
| --- | --- |
| `source`, `business_id`, `facility_id`, `start_at`, `end_at` | Effective filters. NULL scope means platform access without that filter. |
| `published_at`, `quality_status` | Last successful Gold transaction and status. Degraded results remain readable. |
| `arrivals_hourly[]` | Nonempty UTC hours with `period`, `sessions`, `completed`, `cancelled`. The cohort is request time. |
| `retrieval` | `demand`, `eligible`, `outstanding`, `mean_seconds`, `median_seconds`, `p90_seconds`, `p95_seconds`, `delayed`, `sla_compliance`. Uses retrieval-request time. Outstanding means an active session without a vehicle-ready timestamp. Completion is observed vehicle-ready time. Cancelled or incomplete timings are excluded from the performance denominator. SLA is a 0–1 fraction with `retrieval_sla_seconds` of 300. |
| `retrieval_daily[]` | UTC `date`, `demand`, `eligible`, `delayed`, and eligible-weighted `sla_compliance`. |
| `workforce[]` | `task_type`, `assigned`, `completed`, `mean_task_seconds` grouped by assignment type and assigned time. |
| `staffing[]` | Current published `availability` and `staff_count` by status, with no historical or facility assignment inferred. Null when querying a facility or synthetic source. |
| `reviews` | `review_count` and means for `overall`, `waiting_time`, `staff_behavior`, `vehicle_handling`, `communication` by review time. |
| `reviews_daily[]` | UTC `date`, `review_count`, and mean `overall` rating. |
| `parking[]` | `facility_id`, overlapping `assignments`, and `observed_occupied_space_seconds` clipped to the window. |
| `network_capacity[]` | Latest sample in the window per facility, with `observed_at`, `facility_id`, nominal and occupancy state counts, `allocatable`, and a 0–1 `utilization`. Only returned to a platform admin without a business filter because these are shared physical totals. |

Undefined rates and averages are null. An empty authorized count is zero. Arrays omit hours or groups without observations. Workforce, staffing, reviews, review trends, parking and network capacity are null for synthetic requests. SQL numeric durations and rates are serialized as numbers.

## GET /api/v1/analytics/reviews

Uses the same bearer authorization and date filters. Source is operational and dates use review time. Results contain `review_id`, `session_id`, `business_id`, nullable `facility_id`, `reviewed_at`, five rating fields from 1 to 5 and nullable `retrieval_seconds`. Raw written feedback, sentiment, guest credentials and contact details are omitted.

Pass `limit` from 1 to 100 (default 50) and `offset` from 0 to 100000 (default 0). The response contains `items`, `next_offset` (null at the end), `limit`, `offset`, `start_at`, `end_at`, `source`, `published_at`, and `quality_status`. Order is review time descending, then review UUID descending. A publication can occur between pages. Restart paging if `published_at` changes.

## Errors and monitoring

Unauthenticated requests receive 401. Incorrect roles, cross-business filters, and prohibited synthetic access receive 403. Invalid dates, bounds, UUIDs and enum values receive 422. Before the first publication or when warehouse access is disabled, the API returns 503 with code `ANALYTICS_UNAVAILABLE`.

The platform-admin-only Phase 4 health response adds `warehouse` with status `not_configured`, `unavailable`, `healthy` or `degraded`. When initialized, `published` identifies the run and timestamp and `last_run` includes outcome, bounded diagnostic codes, dataset and source topic, quality counts, and reconciliation inventory. A run age above 45 minutes or quality findings degrade health. Airflow-specific task and scheduler state are available in the private Airflow UI.

Example research response fragments for two observed requests, one eligible retrieval:

```json
{
  "source": "synthetic",
  "retrieval_sla_seconds": 300,
  "retrieval": {
    "demand": 2,
    "eligible": 1,
    "outstanding": 0,
    "mean_seconds": 240,
    "median_seconds": 240,
    "p90_seconds": 240,
    "p95_seconds": 240,
    "delayed": 0,
    "sla_compliance": 1
  },
  "reviews": null,
  "workforce": null
}
```
