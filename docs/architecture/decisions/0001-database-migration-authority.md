# Database migration authority

**Status** Accepted for the operational deployment.

The previous Compose file initialized PostgreSQL using a standalone SQL script. That script uses UUIDs, JSONB, different enum names, and `pricing_config`. The original Alembic root imported mutable ORM metadata, so running that graph could create QR fields in revision `0001` and fail when `0002` tried to add the same fields. SQLite startup and the demo seeder were additional schema writers.

The dedicated migration task uses Alembic with the same async PostgreSQL driver as the application. The `0003_operational_baseline` revision starts an independent operational lineage and records it in `valetiq_schema_version`. Its immutable table declarations use the ORM-compatible representation and retain the domain checks from the original PostgreSQL SQL, including both active assignment indexes. This establishes a usable baseline without assuming anything about previous deployments. The original revision files and any existing `alembic_version` records remain available as historical evidence.

The baseline creates an empty schema or adopts a verified ORM-era layout. Adoption checks table shape, types, defaults, keys, index predicates and enum labels before permitting documented QR repairs and PostgreSQL check creation. It rejects unknown revisions, the original UUID bootstrap layout, and drift. PostgreSQL serializes upgrades with a database-scoped transaction advisory lock. SQLite uses an immediate transaction and checks foreign key consistency before adoption. Repeating the deployment entrypoint verifies the installed head again. The migration command does not seed accounts.

Use an independent, disposable database for upgrade rehearsal. Downgrades are unsupported. Restore a pre-upgrade backup into a separate database for rollback. See the [deployment runbook](../../deployment/OPERATIONAL_STACK.md) and the [schema inventory](../../database/SCHEMA_INVENTORY.md).
