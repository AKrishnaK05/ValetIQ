# Analytical warehouse model

Gold lives in PostgreSQL schema `dw`. The publication stores typed facts; SQL views derive aggregations without joining multiple one-to-many facts. Operational and synthetic events are separate source populations. The export includes only operational rows. The synthetic cohort supports session and retrieval research via `dw.session_metrics`; the legacy Parquet generator and ML artifacts remain separate.

## Dimensions

| Dimension | Key and treatment |
| --- | --- |
| Business | Operational UUID on `dim_business`. Type 1 name and type. Synthetic business UUID remains opaque. |
| Facility | Physical facility UUID on `dim_facility`. Type 1 descriptive attributes and current nominal capacity. Use capacity samples for historical denominators. |
| Space | UUID on `dim_space`, linked to physical facility. Zone and vehicle compatibility are Type 1. |
| Staff | Staff UUID plus business ownership check on `dim_staff`. Type 1 availability. No names or attendance inference. |
| Date and time | UTC calendar and hour derived from timestamps. The BI calendar is built as a contiguous independent date table. |
| Category, status and source | Stable categorical values on the facts. Unknown category, facility, or timestamp is SQL NULL. No invented dimension members or Type 2 claims. |

## Fact grains

| Table or view | Grain and key | Meaning, source and update behavior |
| --- | --- | --- |
| `fact_event` | One canonical Silver event per event UUID | Event tally is additive. Stores event type, schema version, source, session/business IDs and original Kafka coordinate. New arrivals are inserted once. An operational event without a matching session and tenant blocks publication. |
| `fact_session`, `session_metrics` | One row per source and session UUID | Snapshot holds current status, latest assigned facility, category and operational milestones. The view uses earliest canonical occurrence per milestone with an operational timestamp fallback. Synthetic rows derive from Silver only. Lifecycle correction from newly ingested events is reflected in the next publication. |
| `fact_parking`, `parking_intervals` | One row per parking assignment UUID | Operational interval with physical space and venue. Reserved from assignment to park confirmation or release; occupied from park confirmation to release, an exclusive endpoint. Already-parked manual moves use the new assignment start if its confirmation is absent. Intervals are additive as clipped space-seconds. Open intervals have NULL release. Overlapping assignments for one space block publication. |
| `fact_capacity`, `capacity_metrics` | One latest sample per physical facility per UTC hour | Nominal capacity and counts of physical spaces by state. Upsert the current hour only. Historical snapshots reflect observation when a run occurred. Missed hours stay empty. State counts are additive across facilities at one observation bucket and semi-additive over time. |
| `fact_workforce` | One row per workforce assignment UUID | Operational assignment, tenant-checked staff ID, task kind, status and timing. Assigned/completed counts are additive across task rows; mean observed task duration uses started-to-completed seconds. No worked-hour denominator or rankings. |
| `fact_review`, `review_metrics` | One per review UUID and at most one per operational session | Five immutable ratings, each 1–5, reported by review time. Join to the unique session row to associate observed retrieval wait. Report counts and rating means separately. No written feedback or sentiment inference in this projection. |

## Metric rules

- Total sessions use request time. Completed and cancelled are distinct outcomes, and active and incomplete sessions remain visible. A completed session missing milestone evidence receives a quality warning.
- Observed session duration is request to handover. Parking duration is confirmed parking to handover. This is the time the stall remained committed under the existing custody workflow. Physical occupancy analysis uses individual assignment intervals instead.
- Eligible retrieval is request to ready, both observed, nonnegative, and the session is uncancelled. The retrieval demand denominator counts requests and can exceed the eligible count, such as an override handover with no ready timestamp. Time is seconds. SLA is at most 300 seconds. Median, P90 and P95 are continuous percentiles and are evaluated from eligible rows within the requested UTC retrieval-start cohort. SLA compliance is eligible within SLA divided by eligible. A missing timing population yields NULL.
- Occupied, reserved, blocked and available are mutually exclusive. Allocatable is occupied + reserved + available. Utilization is occupied divided by allocatable. Nominal is independently configured capacity. Shared physical spaces appear once in network totals. Venue time-window usage clips intervals to the window and observation time. Facility or staff history before the first warehouse sample cannot be inferred from current settings.
- Activity and rating metrics are dated by assignment or review time, respectively. Review averages are calculated from raw scores. Per-venue segmentation uses tenant IDs and facility metadata does not confer access to other venues.

The date filter must select the matching business process timestamp. Daily views retain counts and raw facts for recomputing period-level percentiles and ratios. Never average daily percentiles, ratings without their counts, or pre-aggregated percentages.

## Phase 6 handoff

Preserve both occurrence and recording times, and distinguish stream arrival and warehouse publication time. Use only values known at the decision time when deriving ML features. Current Type 1 dimensions and retrospective session facts cannot reconstruct historical decision context by themselves. Keep research and operational cohorts separate and revise the legacy synthetic training feature definitions in Phase 6.
