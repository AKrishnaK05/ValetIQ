# Analytical platform architecture

Operational commands commit their records and outbox rows together in PostgreSQL. Kafka publishes each acknowledged event to the private operational topic. The continuous Spark 3.5.5 consumer commits Bronze, canonical Silver, and quarantine to the existing local SQLite volume. A scheduled finite publisher takes a stable Silver read and a repeatable operational projection, applies warehouse updates and quality checks in one PostgreSQL transaction, and exposes the last committed Gold version through SQL, the analytics API, and Power BI exports.

```mermaid
flowchart LR
    PG["PostgreSQL operational tables and outbox"] --> Kafka --> Spark
    Spark --> Bronze["SQLite Bronze"]
    Bronze --> Silver["SQLite canonical Silver"]
    Bronze --> Quarantine["Quarantine"]
    Airflow --> Publish["Validate and publish"]
    Silver --> Publish
    PG -->|Allowlisted projections| Publish
    Publish --> Gold["PostgreSQL Gold"]
    Gold --> API["Tenant-scoped analytics API"]
    Gold --> BI["Power BI CSV generation"]
```

| Layer | Owner and storage |
| --- | --- |
| Operational state | Backend and Alembic migrations own the PostgreSQL public schema. Only operational commands write domain records. |
| Delivery and stream state | Kafka owns delivery offsets. Spark owns its checkpoint volume. The stream writer owns the SQLite Bronze, Silver and quarantine tables. |
| Gold and serving | The warehouse publisher owns the isolated PostgreSQL schema `dw`. It uses the existing local PostgreSQL instance to avoid another database service and cross-database publication coordination. |
| Orchestration | Airflow owns a separate PostgreSQL metadata instance and its task logs. Its worker mounts the stream volume read-only. |
| BI | A read-only export transaction generates CSV tables and a publication manifest. Power BI Desktop imports the files. The platform API authorizes interactive tenant queries server-side. |

PostgreSQL transaction visibility gives atomic publication of facts, dimensions, the Silver checkpoint and the successful run record. Ordinary SQL views calculate aggregates from committed facts. Repeatable-read export gives each BI generation one publication snapshot. Directory names are immutable and the manifest is atomically replaced after all files are closed. An interrupted export can leave an unpublished directory that is safe to ignore. Keep the pointer stable while Power BI reads its separate queries.

SQLite protects Phase 4 deduplication and works well as a local single-writer stream store. Gold uses PostgreSQL for typed facts, SQL percentiles, indexes and concurrent reads. Parquet remains appropriate for reproducible research and offline bulk export. Plain Parquet has no Delta transaction log. The existing MinIO service is optional and has no role in this workflow. Adopting Delta Lake would require transactional tables, compatible connectors and a serving connector with a demonstrated recovery path. Revisit object storage and physical analytics database isolation if SQLite lock time, scanning load or disk growth warrant it.

## Bronze and Silver

Bronze stores validated or safely representable raw bytes alongside the source topic, partition, offset, broker timestamp, UTC ingestion timestamp, digest and disposition. The primary key is the Kafka coordinate. SQLite has a logical topic/partition key and no date-partitioned files. Broker topic retention is seven days in the default Compose stack. The SQLite volume has no automatic purge. Capture a consistent SQLite backup together with the Spark checkpoint using the Phase 4 runbook. For malformed or privacy-unsafe records, Bronze stores the fingerprint and quarantine reason. Original rejected bytes expire with Kafka retention.

Silver holds one v1 event per stable event UUID with canonical UTC event and recording timestamps, business and session UUIDs, source flags, allowlisted payload and first Bronze coordinate. The first valid representation of an ID is immutable. Identical duplicates are counted in Bronze and a conflicting representation is quarantined. Replay on an isolated topic or volume keeps the original event UUID. Publishing the warehouse is pinned to one canonical topic. A controlled warehouse backfill rereads that topic and preserves origin classification and the existing incremental cursor. Verification uses an explicitly disposable deployment and topic. Generated research events retain synthetic origin even on that topic. Live runs and verification runs use physically separate PostgreSQL and SQLite volumes.

Stable time windows use occurrence time. New ingestion rows are selected by SQLite insertion order, with a cursor anchor checked against the event ID. Keep the canonical store append-only. Replacing the store, vacuuming tables whose rowids can change, and truncating checkpoints require an explicit restore or rebuild plan. UTC occurrence time never serves as an ingestion cutoff. Late arrivals can change SQL results for previously published dates without a daily partition rewrite.

## Extraction and security

Use allowlisted projections of businesses, facilities, spaces, active venue-facility links, staff availability, sessions with vehicle-size category, parking assignments, workforce assignments and five rating fields. The capstone publisher scans the operational projections in one repeatable-read transaction and applies change-only upserts where rows are mutable. This covers sources without reliable modification stamps. Bulk history and quality scans share I/O with the operational instance. Run one publisher at a time and revisit read replicas or incremental extraction once measurements justify it.

Gold excludes customer identifiers, names, contact details, plates, media paths, credentials, free text, and separately stored NLP predictions. Staff identifiers are opaque and the BI export excludes the staff dimension. The local stack uses the bundled database role. For a shared deployment, separate publisher and API grants, revoke default schema access, use protected exports, and enforce BI row-level security or publish physically tenant-specific extracts. The aggregate physical capacity page is a platform-admin deliverable.

## Recovery

Back up PostgreSQL `dw` along with the operational schema. The retained Silver store can rebuild event-derived Gold under the same topic; it cannot regenerate historical capacity snapshots lost from PostgreSQL. An interrupted publication transaction rolls back; a later run marks the previous unfinished run as interrupted. If PostgreSQL itself is down, the local schema and APIs are unavailable until recovery. This local design provides transactional safety and no independent warehouse failover. Keep Kafka, Spark, and PostgreSQL private. Only the HTTP gateway and the optional Airflow UI bind to localhost.
