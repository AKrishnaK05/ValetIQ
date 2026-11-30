"""Install the frozen operational schema or adopt a verified ORM-era database.

Revision ID: 0003_operational_baseline
This independent lineage leaves the two original revisions and their prior
version table untouched. See the database migration authority ADR.
"""

from alembic import op
import sqlalchemy as sa

from app.database.schema_0003 import schema
from app.database.schema_validation import (
    LEGACY_REVISIONS,
    LEGACY_VERSION_TABLE,
    POSTGRES_CHECKS,
    QR_COLUMNS,
    QR_INDEXES,
    VERSION_TABLE,
    SchemaMismatch,
    verify_schema,
)

revision = "0003_operational_baseline"
down_revision = None
branch_labels = None
depends_on = None


def _validate_legacy_history(connection, tables: set[str]) -> None:
    if LEGACY_VERSION_TABLE not in tables:
        return
    version_columns = sa.inspect(connection).get_columns(LEGACY_VERSION_TABLE)
    if [item["name"] for item in version_columns] != ["version_num"]:
        raise SchemaMismatch("The legacy Alembic history table has an unknown layout.")
    versions = connection.execute(sa.text("SELECT version_num FROM alembic_version")).scalars().all()
    if len(versions) > 1 or set(versions) - LEGACY_REVISIONS:
        raise SchemaMismatch("The legacy Alembic history contains an unknown revision.")
    if versions and not (tables - {VERSION_TABLE, LEGACY_VERSION_TABLE}):
        raise SchemaMismatch("The legacy history is stamped but the corresponding OLTP tables are missing.")


def _add_qr_fields(connection) -> None:
    inspector = sa.inspect(connection)
    for name, qr_columns in QR_COLUMNS.items():
        actual = {item["name"]: item for item in inspector.get_columns(name)}
        for column in schema.tables[name].columns:
            if column.name not in qr_columns:
                continue
            default = column.server_default.arg if column.server_default else None
            if column.name not in actual:
                op.add_column(
                    name, sa.Column(column.name, column.type, nullable=column.nullable, server_default=default)
                )
            elif default is not None and actual[column.name]["default"] is None and connection.dialect.name == "postgresql":
                op.alter_column(name, column.name, server_default=default)
        actual_indexes = {item["name"] for item in inspector.get_indexes(name)}
        for index in sorted(schema.tables[name].indexes, key=lambda item: item.name):
            if index.name in QR_INDEXES and index.name not in actual_indexes:
                op.create_index(index.name, name, list(index.columns.keys()), unique=True)


def upgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    tables = set(inspector.get_table_names())
    if connection.dialect.name == "postgresql" and inspector.default_schema_name != "public":
        raise SchemaMismatch("The operational baseline requires public as the PostgreSQL default schema.")
    _validate_legacy_history(connection, tables)
    adopting = bool(tables - {VERSION_TABLE, LEGACY_VERSION_TABLE})
    if adopting:
        if "businesses" in tables:
            businesses = {item["name"]: item["type"] for item in inspector.get_columns("businesses")}
            if "pricing_config" in businesses or isinstance(businesses.get("business_id"), sa.Uuid):
                raise SchemaMismatch(
                    "Original schema.sql layout detected. Restore a backup to an isolated database and "
                    "follow the logical migration plan in docs/deployment/OPERATIONAL_STACK.md."
                )
        verify_schema(connection, adopting=True)
        if connection.dialect.name == "sqlite" and connection.exec_driver_sql("PRAGMA foreign_key_check").first():
            raise SchemaMismatch("The SQLite database contains orphaned references. Repair a backup copy first.")
        _add_qr_fields(connection)
    else:
        schema.create_all(connection, checkfirst=False)

    if connection.dialect.name == "postgresql":
        for table, checks in POSTGRES_CHECKS.items():
            present = {item["name"] for item in inspector.get_check_constraints(table)} if adopting else set()
            for name, expression in checks.items():
                if name not in present:
                    op.create_check_constraint(name, table, expression)
    verify_schema(connection)


def downgrade() -> None:
    raise RuntimeError("Downgrade is unsupported. Use a pre-upgrade backup and restore it to a separate database.")
