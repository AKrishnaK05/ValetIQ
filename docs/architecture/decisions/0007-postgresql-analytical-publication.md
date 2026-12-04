# ADR 0007 Â· PostgreSQL analytical publication

Status: accepted for the local Phase 5 deployment.

Use the Phase 4 SQLite store as canonical Bronze and Silver. Publish projections and facts in an isolated PostgreSQL schema with one transaction covering the checkpoint and all data changes. Use SQL serving and a versioned CSV export. The original decision used the export for desktop reporting. Project closure keeps CSV export and built-in Command analytics as the supported reporting surfaces. Keep research Parquet outside the operational warehouse publication workflow.

This retains Phase 4 recovery and deduplication and gives a straightforward failure boundary with existing SQL skills and services. The trade-offs are a shared PostgreSQL instance, repeatable projection scans, and local SQLite single-writer constraints. Monitor publication duration and lock time before splitting the database or adopting an object-store table format. See the [analytical platform architecture](../ANALYTICAL_PLATFORM_ARCHITECTURE.md).
