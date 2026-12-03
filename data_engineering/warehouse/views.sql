CREATE OR REPLACE VIEW dw.session_metrics AS
WITH lifecycle AS (
    SELECT source,session_id,business_id,
        min(occurred_at) FILTER (WHERE event_type='vehicle.requested') AS requested_at,
        min(occurred_at) FILTER (WHERE event_type='vehicle.received') AS received_at,
        min(occurred_at) FILTER (WHERE event_type='vehicle.parked') AS parked_at,
        min(occurred_at) FILTER (WHERE event_type='retrieval.requested') AS retrieval_requested_at,
        min(occurred_at) FILTER (WHERE event_type='vehicle.ready') AS ready_at,
        min(occurred_at) FILTER (WHERE event_type='vehicle.handed_over') AS handed_over_at,
        bool_or(event_type='session.cancelled') AS cancelled,
        count(*) AS event_count
    FROM dw.fact_event GROUP BY source,session_id,business_id
), milestones AS (
    SELECT s.source,s.session_id,s.business_id,s.facility_id,s.vehicle_size,s.status,
        coalesce(e.requested_at,s.requested_at) AS requested_at,
        coalesce(e.received_at,s.received_at) AS received_at,
        coalesce(e.parked_at,s.parked_at) AS parked_at,
        coalesce(e.retrieval_requested_at,s.retrieval_requested_at) AS retrieval_requested_at,
        coalesce(e.ready_at,s.ready_at) AS ready_at,
        coalesce(e.handed_over_at,s.handed_over_at) AS handed_over_at,
        coalesce(e.event_count,0) AS event_count,
        e.requested_at IS NULL AS missing_request_event
    FROM dw.fact_session s LEFT JOIN lifecycle e USING(source,session_id,business_id)
    WHERE s.source='operational'
    UNION ALL
    SELECT source,session_id,business_id,NULL::uuid,NULL::text,
        CASE WHEN cancelled THEN 'CANCELLED' WHEN handed_over_at IS NOT NULL THEN 'COMPLETED'
             ELSE 'INCOMPLETE' END,
        requested_at,received_at,parked_at,retrieval_requested_at,ready_at,handed_over_at,event_count,
        requested_at IS NULL
    FROM lifecycle WHERE source='synthetic'
)
SELECT m.*,
    (requested_at AT TIME ZONE 'UTC')::date AS request_date,
    (retrieval_requested_at AT TIME ZONE 'UTC')::date AS retrieval_date,
    CASE WHEN status='CANCELLED' THEN 'cancelled' WHEN status='COMPLETED' AND handed_over_at IS NOT NULL
         THEN 'completed' WHEN status IN ('INCOMPLETE','COMPLETED') THEN 'incomplete' ELSE 'active' END AS outcome,
    CASE WHEN handed_over_at >= requested_at THEN extract(epoch FROM handed_over_at-requested_at) END AS session_seconds,
    CASE WHEN handed_over_at >= parked_at THEN extract(epoch FROM handed_over_at-parked_at) END AS parking_seconds,
    CASE WHEN status<>'CANCELLED' AND ready_at >= retrieval_requested_at
         THEN extract(epoch FROM ready_at-retrieval_requested_at) END AS retrieval_seconds,
    (ready_at < retrieval_requested_at OR handed_over_at < requested_at OR handed_over_at < parked_at)
        IS TRUE AS invalid_duration,
    300 AS retrieval_sla_seconds
FROM milestones m;

CREATE OR REPLACE VIEW dw.daily_demand AS
SELECT source,business_id,facility_id,request_date,count(*) AS sessions,
       count(*) FILTER (WHERE outcome='completed') AS completed,
       count(*) FILTER (WHERE outcome='cancelled') AS cancelled
FROM dw.session_metrics WHERE request_date IS NOT NULL
GROUP BY source,business_id,facility_id,request_date;

CREATE OR REPLACE VIEW dw.daily_retrieval AS
SELECT source,business_id,facility_id,retrieval_date,count(*) AS requests,
       count(retrieval_seconds) AS eligible,
       avg(retrieval_seconds) AS mean_seconds,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY retrieval_seconds) AS median_seconds,
       percentile_cont(0.9) WITHIN GROUP (ORDER BY retrieval_seconds) AS p90_seconds,
       percentile_cont(0.95) WITHIN GROUP (ORDER BY retrieval_seconds) AS p95_seconds,
       count(*) FILTER (WHERE retrieval_seconds <= retrieval_sla_seconds) AS within_sla,
       count(*) FILTER (WHERE retrieval_seconds > retrieval_sla_seconds) AS delayed
FROM dw.session_metrics WHERE retrieval_date IS NOT NULL
GROUP BY source,business_id,facility_id,retrieval_date;

CREATE OR REPLACE VIEW dw.parking_intervals AS
SELECT p.*, extract(epoch FROM released_at-parked_at) AS occupied_seconds
FROM dw.fact_parking p;

CREATE OR REPLACE VIEW dw.capacity_metrics AS
SELECT observed_at,facility_id,nominal,occupied,reserved,available,blocked,
       occupied+reserved+available AS allocatable,
       occupied::numeric/nullif(occupied+reserved+available,0) AS utilization
FROM dw.fact_capacity;

CREATE OR REPLACE VIEW dw.review_metrics AS
SELECT r.*, (r.reviewed_at AT TIME ZONE 'UTC')::date AS review_date,
       s.facility_id,s.retrieval_seconds
FROM dw.fact_review r JOIN dw.session_metrics s USING(source,session_id,business_id);
