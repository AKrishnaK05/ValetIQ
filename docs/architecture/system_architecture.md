# ValetIQ — System & Component Architecture

## Planes of Operation

The planes below describe the capstone design. The [operational deployment](../deployment/OPERATIONAL_STACK.md) documents the verified admin, QR, API, PostgreSQL and Redis path. Streaming and downstream analytics remain separate deployment work.

1. **Customer & Operational Channels:** WhatsApp Cloud API / Mock Simulator, Flutter Valet App, React Admin Dashboard.
2. **Modular FastAPI Backend (`backend/`):**
   - `auth`, `tenancy`, `facilities`, `customers_vehicles`, `sessions`, `allocation_engine`, `dispatch_engine`, `retrieval_handover`, `whatsapp`, `notifications`, `payments_reviews`, `realtime`.
3. **OLTP & Real-Time State:** PostgreSQL 15+ (primary operational store + `outbox_events`), Redis 7 (locks, WhatsApp FSM, rate limits, WebSocket Pub/Sub, reminder scheduling), Local/Azure Blob Media Storage.
4. **Intelligence & Optimization (`machine_learning/`):** Decoupled service with `150ms` timeout and deterministic greedy/nearest fallbacks.
5. **Data Engineering & BI (`data_engineering/`, `analytics/`):** Outbox Relay -> Apache Kafka -> Spark Structured Streaming -> Bronze/Silver/Gold Data Lake -> PySpark Batch & Airflow -> Star Schema Warehouse -> Power BI.
