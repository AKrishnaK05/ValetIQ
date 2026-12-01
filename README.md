# ValetIQ — Intelligent Valet Parking & Operations Platform

**ValetIQ** is an intelligent valet orchestration platform designed for businesses without sufficient adjacent parking (restaurants, hotels, cafés, hospitals, event venues, shopping malls, and commercial buildings).

> **Design Philosophy:** *Simple customer experience, intelligent backend operations.*  
> Customers interact via a **QR-based mobile web app** (`frontend/customer_web/`, no app download or account required), while valet staff use a **Flutter mobile app**, business administrators use a **React + TypeScript dashboard**, and operations are powered by **FastAPI, PostgreSQL, Redis, Kafka, Spark, Airflow, ML forecasting/prediction models, OR-Tools optimization, and Power BI**.

---

## Project Architecture Overview

1. **Customer Channel:** QR-Based Mobile Web App (`frontend/customer_web/`) + In-App WebSocket/Polling Live Updates.
2. **Operational Execution:** Flutter Valet App (`frontend/valet_app/`) & React Admin Dashboard (`frontend/admin_dashboard/`).
3. **Central Backend:** Modular FastAPI + SQLAlchemy + PostgreSQL + Redis + WebSockets (`backend/`).
4. **Synthetic Data Simulator:** Discrete-event 18-month valet operations generator (`data_generation/`).
5. **Data Engineering:** Transactional Outbox -> Kafka -> Spark Structured Streaming -> Bronze/Silver/Gold Lake -> PySpark Batch -> Star Schema Warehouse -> Airflow (`data_engineering/`).
6. **Intelligence & BI:** Demand Forecasting, Retrieval ETA Prediction, Departure Probability, MIP Parking Allocation, Bipartite Valet Assignment (`machine_learning/`), and Power BI (`analytics/`).

---

## Repository Structure

```text
valetiq/
├── backend/              # FastAPI operational backend, models, schemas, services, tests
├── frontend/
│   ├── customer_web/     # Mobile-first React + TypeScript QR customer web app
│   ├── valet_app/        # Flutter mobile application for valet staff
│   └── admin_dashboard/  # React + TypeScript web dashboard for business/platform admins
├── data/                 # Synthetic, Bronze/raw, Silver/processed, Gold/warehouse, dictionary
├── data_generation/      # Discrete-event simulator, validators, calibration configs
├── data_engineering/     # Kafka producers/consumers, Spark jobs, Airflow DAGs
├── machine_learning/     # Demand, retrieval, departure models & OR-Tools optimization
├── analytics/            # Warehouse SQL views & Power BI dashboard artifacts
├── infrastructure/       # Dockerfiles & cloud deployment scripts
└── docs/                 # SRS, architecture, database schema, API & event contracts
```

---

## Development Progress

- [x] **Phase 1: Requirements & Architecture** — SRS, system/component architecture, OLTP + Star Schema database design, REST/WebSocket & Kafka event contracts ([docs/](docs/)).
- [x] **Phase 2: Synthetic Dataset Generation** — Reproducible 18-month discrete-event simulator (`120,928` sessions, `1,343,903` operational events, zero slot overlaps) exported to CSV & Parquet ([data_generation/](data_generation/), [DATA_DICTIONARY.md](data/data_dictionary/DATA_DICTIONARY.md)).
- [x] **Phase 3: Backend Development** — FastAPI modular backend, SQLAlchemy OLTP schema, JWT/RBAC + tenant isolation, atomic slot-locking, baseline allocation & dispatch, CSPRNG OTP + Admin PIN overrides, active-transit GPS, reviews & tips, WebSockets, and Pytest suite ([backend/](backend/)).
- [x] **Phase 4: QR-Based Customer Web App** — Account-free mobile-first React + TypeScript web app (`frontend/customer_web/`) served at `/valet/{identifier}`, CSPRNG customer session tokens, real-time WebSocket + polling status updates, on-demand retrieval, OTP handover verification, and 5-dimension reviews.
- [x] **Phase 5: Valet Mobile App & Admin Dashboard** — React + TypeScript Admin Operations Dashboard (`frontend/admin_dashboard/`) with WebSocket live ops, facility occupancy, active-transit GPS monitor, & Admin PIN overrides; Flutter Valet Mobile App (`frontend/valet_app/`) with assignment queue, inspection, slot guidance, OTP verification, & active-transit GPS.
- [x] **Phase 6: Data Engineering Platform** — Transactional Outbox Relay, Spark Structured Streaming (`streaming_events.py`), PySpark Bronze → Silver → Gold Medallion Lakehouse (`1,343,903` events deduplicated to `1,339,111`), 7-Dimension + 5-Fact Star Schema Warehouse, ML Feature Marts, Data Quality Gate, Airflow DAG, and Docker Compose stack ([data_engineering/](data_engineering/), [docker-compose.yml](docker-compose.yml)).
- [x] **Phase 7: Machine Learning & Optimization** — LightGBM Demand Forecasting (30/60/120m), Retrieval ETA + P90 Quantile Prediction (`0.72 min` MAE vs `2.11 min` baseline), Departure Likelihood Classifiers (`0.84` ROC-AUC), HiGHS MIP Parking Optimizer (`-5.5%` batch cost), Bipartite Valet Dispatcher (`-19.2%` p95 ETA), and FastAPI `/ml/*` + `/optimize/*` endpoints ([machine_learning/](machine_learning/)).
- [x] **Phase 8: Power BI Analytics** — PostgreSQL `dw` warehouse views, DAX KPI measures, NLP customer feedback & wait-vs-satisfaction analytics (`46,783` reviews), and Power BI dataset exporter ([analytics/](analytics/)).
- [x] **Phase 9: Testing, Dockerization & Local Deployment** — Multi-container Dockerfiles (`backend`, `admin_dashboard` + Nginx), Compose profiles (`app`, `streaming`, `data`, `airflow`, `full`), security & concurrent slot-locking stress tests (`7/7` Pytest passed), API latency benchmark (`p95 < 29 ms`), and final capstone report ([infrastructure/](infrastructure/), [final_capstone_report.md](docs/reports/final_capstone_report.md)).

## Quick Start (Local Development)

The security-hardened backend uses the [Phase 3 frontend contract](docs/api/PHASE_03_FRONTEND_INTEGRATION_CONTRACT.md). Use the disposable verification client for the complete custody journey until the separate frontend cutover is verified.

Use Python 3.11, Node.js 20 with npm, and Flutter 3.41.1 for the Android demo. See the [operational deployment runbook](docs/deployment/OPERATIONAL_STACK.md) for Compose, migration and backup instructions.

1. **Backend & Seed Data:**
   ```powershell
   python -m pip install -r backend/requirements.txt -r backend/requirements-inference.txt
   cd backend
   $env:APP_ENV = 'development'
   $env:DATABASE_URL = 'sqlite+aiosqlite:///./valetiq_local.db'
   $env:REDIS_MODE = 'memory'
   python -m app.database.migrate
   python -m app.database.seed
   python -m uvicorn app.main:app --reload --port 8000 --no-access-log --log-level warning
   ```
   - OpenAPI Docs: `http://localhost:8000/docs`
   - Build the customer app with `npm run build` in `frontend/customer_web` before starting the backend if you want FastAPI to serve `http://localhost:8000/valet/REST-A`.

2. **Customer Web App Dev Server (Optional, React + TypeScript):**
   ```powershell
   cd frontend/customer_web
   npm ci
   npm run dev
   ```
   - Open `http://localhost:5174/valet/REST-A`

3. **Admin Dashboard (React + TypeScript):**
   ```powershell
   cd frontend/admin_dashboard
   npm ci
   npm run dev
   ```
   - Open `http://localhost:5173` (`admin@restauranta.com` / `Admin@123`)

4. **Valet Mobile App (Flutter, Android debug):**
   ```powershell
   cd frontend/valet_app
   flutter pub get --enforce-lockfile
   flutter devices
   flutter run -d <device-id>
   ```
   - Run the backend on `0.0.0.0:8000` for LAN access. Enter `http://10.0.2.2:8000/api/v1` for the Android emulator or `http://<host-LAN-IP>:8000/api/v1` on a phone on the same network. Use the development seed accounts.

5. **Operational Docker stack (PostgreSQL, Redis, API, admin and QR):**
   ```powershell
   docker compose -p valetiq-local --env-file .env.example --profile app build backend admin_dashboard
   docker compose -p valetiq-local --env-file .env.example --profile app run --rm seed
   docker compose -p valetiq-local --env-file .env.example --profile app up --no-build --wait
   ```

   Open `http://127.0.0.1:5173/` for admin and `http://127.0.0.1:5173/valet/REST-A` for the seeded customer flow. Seeding is optional and development-only. The production-oriented overlay requires explicit credentials and an HTTPS public origin. The optional data infrastructure profiles are separate from the verified operational stack. See the [runbook](docs/deployment/OPERATIONAL_STACK.md) and the [Phase 2 report](docs/reports/PHASE_02_DEPLOYMENT_REPORT.md).

---

## Team Ownership

| Member | Ownership |
| :--- | :--- |
| **Project Lead** | Architecture, Synthetic Data, Data Engineering, ML & Optimization, Integration |
| **Madhav** | FastAPI Backend, PostgreSQL, REST/WS APIs, Core Business Logic |
| **Ananjay** | WhatsApp Integration & Conversation Flows, Valet Flutter App |
| **Aadhil** | React Admin Dashboard, Business Analytics, Power BI |
| **Azbin** | UI/UX, Wireframes, Design Support |
| **Nitin** | QA, Pytest & API Testing, Load Testing, Bug Tracking |
| **Emad** | Literature Survey, Research, Data Dictionary, Documentation |
## Phase 4 event streaming

Operational PostgreSQL can deliver committed lifecycle events through an optional Kafka and Spark stack. See the [streaming deployment guide](docs/deployment/EVENT_STREAMING_STACK.md), [architecture and event inventory](docs/architecture/EVENT_STREAMING_ARCHITECTURE.md), and [Data Platform API contract](docs/api/PHASE_04_DATA_PLATFORM_CONTRACT.md).
