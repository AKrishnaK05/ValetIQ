-- Read-only verification queries for the published Phase 5 analytical views.
-- The publication runtime installs the schema and views from data_engineering/warehouse.
SELECT run_id, finished_at, outcome FROM dw.run ORDER BY started_at DESC LIMIT 10;

SELECT request_date, business_id, sum(sessions) AS sessions, sum(completed) AS completed
FROM dw.daily_demand WHERE source='operational' GROUP BY request_date, business_id;

SELECT retrieval_date, business_id, count(retrieval_seconds) AS eligible,
       percentile_cont(0.95) WITHIN GROUP (ORDER BY retrieval_seconds) AS p95_seconds
FROM dw.session_metrics WHERE source='operational' AND retrieval_date IS NOT NULL
GROUP BY retrieval_date, business_id;

SELECT DISTINCT ON (facility_id) * FROM dw.capacity_metrics ORDER BY facility_id,observed_at DESC;
