# ValetIQ Power BI Dashboard Implementation Guide

## 1. Data Source Connection (Zero Cloud Cost)
1. Run `python analytics/power_bi/export_powerbi_dataset.py` to generate all star-schema and ML forecast CSVs in `analytics/power_bi/datasets/`.
2. Open **Power BI Desktop** -> **Get Data** -> **Text/CSV** (or Folder) and load:
   - Dimensions: `dim_business.csv`, `dim_parking_facility.csv`, `dim_valet.csv`, `dim_date.csv`, `dim_time.csv`
   - Facts: `fact_valet_sessions.csv`, `fact_retrievals.csv`, `fact_reviews.csv`, `fact_payments.csv`
   - ML & NLP Marts: `bi_ml_demand_forecasts.csv`, `bi_wait_vs_satisfaction.csv`, `bi_sentiment_by_business_type.csv`, `bi_feedback_themes.csv`
3. *(Optional Live DB)* Load `analytics/sql/warehouse_views.sql` into Docker PostgreSQL and connect Power BI via **PostgreSQL DirectQuery** for real-time refresh.

## 2. Recommended 4-Page Report Layout
- **Page 1 — Executive & Live Operations Overview:** KPI cards (`Total Valet Requests`, `Completion Rate %`, `Avg Retrieval Time`, `Customer Avg Rating`), requests by hour (`dim_time`), peak vs. off-peak split, and facility utilization bar chart.
- **Page 2 — Historical Performance & Valet Productivity:** Daily vehicles served trend (`gold_business_daily_kpis`), valet leaderboard (`dim_valet` vs `Avg Retrieval Time`), and business-type stay duration comparison (Hotels vs Restaurants vs Event Venues).
- **Page 3 — Predictive Demand & Staffing Optimization:** Actual vs. LightGBM `predicted_next_60m` overlay chart (`bi_ml_demand_forecasts`), recommended valet staffing heatmap by hour & day-of-week, and MIP vs Greedy cost/ETA reduction KPIs from `evaluation_report.json`.
- **Page 4 — Customer Feedback & NLP Satisfaction Analytics:** `bi_wait_vs_satisfaction` curve proving retrieval SLA impact on ratings, sentiment stacked bar by `business_type`, and `bi_feedback_themes` complaint/praise breakdown.
