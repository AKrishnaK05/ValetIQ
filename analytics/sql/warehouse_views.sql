-- ============================================================================
-- ValetIQ Analytical Warehouse Schema (dw) & Power BI Views (PostgreSQL)
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS dw;

-- 1. Business Daily Performance Summary
CREATE OR REPLACE VIEW dw.v_daily_business_performance AS
SELECT
    k.date_key,
    k.business_id,
    k.business_name,
    k.business_type,
    k.total_requests,
    k.completed_sessions,
    ROUND((k.completed_sessions::NUMERIC / NULLIF(k.total_requests, 0)) * 100.0, 2) AS completion_rate_pct,
    k.avg_parking_minutes,
    k.avg_retrieval_minutes,
    k.review_count,
    k.avg_overall_rating,
    k.avg_wait_rating,
    k.total_revenue
FROM dw.gold_business_daily_kpis k;

-- 2. Facility Utilization & Allocation Mix
CREATE OR REPLACE VIEW dw.v_facility_utilization AS
SELECT
    f.facility_id,
    f.facility_name,
    f.capacity,
    f.parking_cost,
    COUNT(pa.assignment_id) AS total_assignments,
    SUM(CASE WHEN pa.allocation_method = 'MIP_OPTIMIZED' THEN 1 ELSE 0 END) AS mip_assignments,
    ROUND(AVG(EXTRACT(EPOCH FROM (pa.released_at - pa.assigned_at)) / 60.0), 2) AS avg_slot_hold_minutes
FROM dw.dim_parking_facility f
LEFT JOIN dw.fact_parking_assignments pa ON f.facility_id = pa.facility_id
GROUP BY f.facility_id, f.facility_name, f.capacity, f.parking_cost;

-- 3. Valet Productivity & SLA View
CREATE OR REPLACE VIEW dw.v_valet_productivity AS
SELECT
    v.valet_id,
    v.business_id,
    v.employee_name,
    v.experience_level,
    v.shift_type,
    COUNT(fr.retrieval_assignment_id) AS total_retrievals,
    ROUND(AVG(fr.total_retrieval_time_sec) / 60.0, 2) AS avg_retrieval_minutes,
    ROUND(PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY fr.total_retrieval_time_sec) / 60.0, 2) AS p95_retrieval_minutes
FROM dw.dim_valet v
LEFT JOIN dw.fact_retrievals fr ON v.valet_id = fr.valet_id
GROUP BY v.valet_id, v.business_id, v.employee_name, v.experience_level, v.shift_type;

-- 4. Customer Retention & Segmentation
CREATE OR REPLACE VIEW dw.v_customer_retention_segments AS
SELECT
    c.customer_type,
    c.customer_segment,
    COUNT(DISTINCT c.customer_id) AS customer_count,
    COUNT(fs.session_id) AS total_sessions,
    ROUND(COUNT(fs.session_id)::NUMERIC / NULLIF(COUNT(DISTINCT c.customer_id), 0), 2) AS avg_visits_per_customer
FROM dw.dim_customer c
LEFT JOIN dw.fact_valet_sessions fs ON c.customer_id = fs.customer_id
GROUP BY c.customer_type, c.customer_segment;

-- 5. Retrieval Wait Time vs Customer Satisfaction Correlation View
CREATE OR REPLACE VIEW dw.v_review_wait_time_correlation AS
SELECT
    CASE
        WHEN fs.total_retrieval_time_sec < 300 THEN '0-5 min'
        WHEN fs.total_retrieval_time_sec < 600 THEN '5-10 min'
        WHEN fs.total_retrieval_time_sec < 900 THEN '10-15 min'
        ELSE '15+ min'
    END AS retrieval_wait_bucket,
    COUNT(*) AS review_count,
    ROUND(AVG(fr.overall_rating), 2) AS avg_overall_rating,
    ROUND(AVG(fr.waiting_time_rating), 2) AS avg_waiting_time_rating,
    SUM(CASE WHEN fr.sentiment_label = 'NEGATIVE' THEN 1 ELSE 0 END) AS negative_reviews
FROM dw.fact_reviews fr
JOIN dw.fact_valet_sessions fs ON fr.session_id = fs.session_id
GROUP BY 1;
