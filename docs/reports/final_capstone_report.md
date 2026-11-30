# ValetIQ — Final Capstone Technical Report

## 1. Executive Summary
**ValetIQ** is an end-to-end **Intelligent Valet Parking & Multi-Facility Operations Platform** built across 9 engineering phases. Unlike parking reservation apps, ValetIQ orchestrates real-time vehicle custody transfer, remote shared-facility slot allocation, dynamic valet dispatch, zero-app WhatsApp customer interaction, data lakehouse streaming/batch pipelines, machine learning forecasting/prediction, mathematical optimization, and Power BI analytics.

## 2. Architecture & Implemented Subsystems
1. **Operational Backend (`backend/`):** Modular FastAPI + SQLAlchemy 2.x + PostgreSQL/SQLite + Redis + WebSockets, enforcing RBAC, tenant isolation, atomic slot locking (`uq_active_space_assignment`), CSPRNG HMAC-hashed OTP handover, Admin PIN emergency overrides, active-transit-only GPS, reviews, and online valet tipping.
2. **Zero-App Customer Experience (`whatsapp/`):** Dual `MockWhatsAppAdapter` (+ browser simulator at `/simulator`) and `MetaCloudAdapter` connected to a Redis conversational FSM supporting QR onboarding, saved-vehicle lists, unrestricted retrieval, scheduled/cancelled reminders, OTP delivery, reviews, and valet tips.
3. **Staff & Admin Applications (`frontend/`):**
   - `frontend/valet_app/` (Flutter): Assignment queue, inspection checklist, slot guidance, OTP verification, and active-transit GPS loop.
   - `frontend/admin_dashboard/` (React + TypeScript + Vite): Live WebSocket operations board, facility occupancy bars, workforce GPS monitor, offline retrieval & PIN handover overrides, and analytics.
4. **Synthetic Operational Simulator (`data_generation/`):** Seeded chronological discrete-event simulator (`seed=42`, 548 days) generating **15 validated datasets** (`35` businesses, `55` remote facilities, `3,519` spaces, `216` valets, `8,000` customers, `10,000` vehicles, `120,928` sessions, `46,783` reviews, `1,343,903` events) with `0` slot overlaps, `0` temporal violations, and `-0.8427` retrieval wait vs. satisfaction correlation.
5. **Data Engineering Lakehouse (`data_engineering/`):** Transactional Outbox Relay -> Kafka/File Stream -> Spark Structured Streaming -> PySpark Medallion Lake (`Bronze -> Silver -> Gold`) -> 7-Dimension / 5-Fact Star Schema Warehouse (`all_checks_passed: true`; deduplicated `1,343,903 -> 1,339,111` events) + Airflow DAG.
6. **Machine Learning & Optimization (`machine_learning/`):**
   - **Model 1 (Demand Forecasting):** LightGBM 120m WAPE `0.8658` vs. `1.3258` Seasonal Naive (`76,440` held-out test rows).
   - **Model 2 (Retrieval ETA + P90):** LightGBM MAE `0.7174 min` vs. `2.1099 min` baseline (`19,265` test rows; `89.26%` P90 empirical coverage).
   - **Model 3 (Departure Likelihood):** LightGBM ROC-AUC `0.8408` at 60m (`48,243` test rows).
   - **Optimization:** HiGHS MIP parking allocation reduced batch cost by `5.5%`; Bipartite Hungarian valet dispatch reduced avg retrieval ETA by `5.85%` and p95 ETA from `1,165.24s -> 941.81s`.
7. **Business Intelligence & NLP (`analytics/`):** PostgreSQL `dw` views, DAX measures, Power BI dataset exports (`bi_ml_demand_forecasts.csv` with `76,440` rows), and NLP review insights (`46,783` reviews; `4.80★` for 0–5m waits vs `3.41★` for 15m+ waits).
8. **Verification & Containerization (`infrastructure/`):**
   - Pytest Suite: **`7/7` passed** (Auth/RBAC, 12-step lifecycle, concurrent slot-locking stress test, OTP/overrides, WhatsApp E2E, ML/optimization APIs, upload security).
   - Load Benchmark: `POST /sessions` p95 `28.31 ms` (`38.78 req/s`); `POST /ml/predict/retrieval-time` p95 `17.27 ms`.
   - Frontend Checks: React `tsc -b && vite build` passed; Flutter `analyze` (`0` issues) & `test` (`1/1` passed).
