# ValetIQ warehouse DAX measures

Create these individually in the Import model. The table and column names match the Phase 5 export.

```dax
Total Sessions = COALESCE(COUNTROWS(sessions), 0)

Completed Sessions =
CALCULATE([Total Sessions], sessions[outcome] = "completed")

Cancelled Sessions =
CALCULATE([Total Sessions], sessions[outcome] = "cancelled")

Completion Rate = DIVIDE([Completed Sessions], [Total Sessions])

Retrieval Requests =
CALCULATE(
    COUNT(sessions[retrieval_requested_at]),
    USERELATIONSHIP(Dates[Date], sessions[retrieval_date])
)

Eligible Retrievals =
CALCULATE(
    COUNT(sessions[retrieval_seconds]),
    USERELATIONSHIP(Dates[Date], sessions[retrieval_date])
)

Average Retrieval Seconds =
CALCULATE(
    AVERAGE(sessions[retrieval_seconds]),
    USERELATIONSHIP(Dates[Date], sessions[retrieval_date])
)

Median Retrieval Seconds =
CALCULATE(
    MEDIAN(sessions[retrieval_seconds]),
    USERELATIONSHIP(Dates[Date], sessions[retrieval_date])
)

P95 Retrieval Seconds =
CALCULATE(
    PERCENTILEX.INC(
        FILTER(sessions, NOT ISBLANK(sessions[retrieval_seconds])),
        sessions[retrieval_seconds], 0.95
    ),
    USERELATIONSHIP(Dates[Date], sessions[retrieval_date])
)

Retrievals Within SLA =
CALCULATE(
    COUNTROWS(FILTER(sessions,
        NOT ISBLANK(sessions[retrieval_seconds]) &&
        sessions[retrieval_seconds] <= sessions[retrieval_sla_seconds])),
    USERELATIONSHIP(Dates[Date], sessions[retrieval_date])
)

Retrieval SLA Compliance =
DIVIDE(COALESCE([Retrievals Within SLA], 0), [Eligible Retrievals])

Delayed Retrievals =
COALESCE([Eligible Retrievals], 0) - COALESCE([Retrievals Within SLA], 0)

Latest Occupied Capacity =
SUMX(VALUES(facilities[facility_id]),
    VAR Sample = CALCULATE(MAX(capacity[observed_at]))
    RETURN CALCULATE(SUM(capacity[occupied]), capacity[observed_at] = Sample)
)

Latest Allocatable Capacity =
SUMX(VALUES(facilities[facility_id]),
    VAR Sample = CALCULATE(MAX(capacity[observed_at]))
    RETURN CALCULATE(SUM(capacity[allocatable]), capacity[observed_at] = Sample)
)

Available Capacity =
SUMX(VALUES(facilities[facility_id]),
    VAR Sample = CALCULATE(MAX(capacity[observed_at]))
    RETURN CALCULATE(SUM(capacity[available]), capacity[observed_at] = Sample)
)

Parking Utilization = DIVIDE([Latest Occupied Capacity], [Latest Allocatable Capacity])

Valet Task Volume = COALESCE(COUNTROWS(workforce), 0)

Completed Valet Tasks = COALESCE(COUNT(workforce[completed_at]), 0)

Average Valet Task Seconds = AVERAGE(workforce[task_seconds])

Review Count = COALESCE(COUNTROWS(reviews), 0)

Customer Satisfaction = AVERAGE(reviews[overall_rating])

Previous Month Sessions =
CALCULATE([Total Sessions], DATEADD(Dates[Date], -1, MONTH))

Sessions Month-over-Month Change =
DIVIDE([Total Sessions] - [Previous Month Sessions], [Previous Month Sessions])
```

Add individual average ratings by applying AVERAGE to each of the four remaining raw rating columns. Build each rating distribution by placing its 1–5 value on the category axis and Review Count on the measure axis. Use mutually comparable UTC month filters for the period comparison.

## SQL check

Use the corresponding UTC date window on the report. For the one-journey verifier, expect one session, one completion, no cancellations, one eligible retrieval, two task assignments, and one overall rating of 5. The true duration comes from the actual run.

```sql
SELECT count(*) AS sessions,
       count(*) FILTER (WHERE outcome='completed') AS completed,
       count(*) FILTER (WHERE outcome='cancelled') AS cancelled
FROM dw.session_metrics
WHERE source='operational' AND request_date = (now() AT TIME ZONE 'UTC')::date;

SELECT count(retrieval_seconds) AS eligible, avg(retrieval_seconds) AS mean_seconds,
       percentile_cont(0.95) WITHIN GROUP (ORDER BY retrieval_seconds) AS p95_seconds,
       count(*) FILTER (WHERE retrieval_seconds<=retrieval_sla_seconds)::numeric
           /nullif(count(retrieval_seconds),0) AS compliance
FROM dw.session_metrics
WHERE source='operational' AND retrieval_date = (now() AT TIME ZONE 'UTC')::date;

WITH latest AS (
    SELECT DISTINCT ON (facility_id) *
    FROM dw.capacity_metrics ORDER BY facility_id,observed_at DESC
)
SELECT sum(available), sum(occupied)::numeric/nullif(sum(allocatable),0) AS utilization
FROM latest;
```
