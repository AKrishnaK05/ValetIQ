"""Compare the installed OLTP schema with the frozen operational baseline."""

from __future__ import annotations

import re

import sqlalchemy as sa
from alembic.migration import MigrationContext

from app.database.schema_0003 import schema

VERSION_TABLE = "valetiq_schema_version"
LEGACY_VERSION_TABLE = "alembic_version"
LEGACY_REVISIONS = {"0001_initial_schema", "0002_qr_customer_web_app"}
QR_COLUMNS = {
    "businesses": {"qr_token", "qr_active"},
    "vehicles": {"vehicle_color"},
    "valet_sessions": {"customer_token", "request_channel"},
}
QR_INDEXES = {"ix_businesses_qr_token", "ix_valet_sessions_customer_token"}

# Preserve the validation rules previously installed by the PostgreSQL SQL bootstrap.
# The legacy sentiment check is represented by the native sentimentlabel enum.
POSTGRES_CHECKS = {
    "parking_facilities": {"ck_facilities_capacity": "total_capacity > 0"},
    "business_facility_links": {
        "ck_links_distance": "distance_meters >= 0",
        "ck_links_walk": "walking_time_sec >= 0",
        "ck_links_drive": "driving_time_sec >= 0",
    },
    "valet_staff": {
        "ck_valets_experience": "experience_level IN ('JUNIOR', 'MID', 'SENIOR')",
        "ck_valets_assignment_count": "active_assignment_count >= 0",
    },
    "vehicle_inspections": {"ck_inspections_fuel": "fuel_level_pct >= 0 AND fuel_level_pct <= 100"},
    "retrieval_reminders": {"ck_reminders_status": "status IN ('SCHEDULED', 'SENT', 'CANCELLED')"},
    "reviews": {
        f"ck_reviews_{key}": f"{key} >= 1 AND {key} <= 5"
        for key in (
            "overall_rating", "waiting_time_rating", "staff_behavior_rating",
            "vehicle_handling_rating", "communication_rating",
        )
    },
    "valet_tips": {"ck_tips_positive_amount": "amount > 0"},
}


class SchemaMismatch(RuntimeError):
    """Raise before adopting an unknown or drifted schema."""


def _expression(sql: str | None) -> str:
    """Normalize catalog rendering of the baseline's fixed predicates and defaults."""
    if sql is None:
        return ""
    sql = re.sub(
        r"'(?:''|[^'])*'|::(?:character varying|double precision|[a-z_][a-z_0-9]*)(?:\[\])?|[\s()]",
        lambda token: token.group() if token.group().startswith("'") else "",
        str(sql),
    )
    # PostgreSQL renders IN as = ANY (ARRAY[...]).
    sql = re.sub(r"=ANYARRAY\[([^\]]*)\]$", r"IN\1", sql)
    return sql


def _fk(columns, schema_name, table, targets, options, default_schema) -> tuple:
    return (
        tuple(columns), schema_name or default_schema, table, tuple(targets),
        (options.get("ondelete") or "NO ACTION").upper(),
        (options.get("onupdate") or "NO ACTION").upper(),
        bool(options.get("deferrable")), options.get("initially") or "IMMEDIATE",
    )


def _verify_keys(inspector, table: sa.Table, issues: list[str]) -> None:
    name = table.name
    pk = inspector.get_pk_constraint(name)
    if tuple(pk["constrained_columns"]) != tuple(table.primary_key.columns.keys()):
        issues.append(f"{name}: primary key differs")
    uniques = {tuple(row["column_names"]) for row in inspector.get_unique_constraints(name)}
    expected_uniques = {
        tuple(item.columns.keys()) for item in table.constraints if isinstance(item, sa.UniqueConstraint)
    }
    if uniques != expected_uniques:
        issues.append(f"{name}: unique constraints differ")
    default_schema = inspector.default_schema_name
    actual_fks = {
        _fk(row["constrained_columns"], row["referred_schema"], row["referred_table"],
            row["referred_columns"], row["options"], default_schema)
        for row in inspector.get_foreign_keys(name)
    }
    expected_fks = {
        _fk(item.columns.keys(), item.referred_table.schema, item.referred_table.name,
            [element.column.name for element in item.elements],
            {"ondelete": item.ondelete, "onupdate": item.onupdate}, default_schema)
        for item in table.foreign_key_constraints
    }
    if actual_fks != expected_fks:
        issues.append(f"{name}: foreign keys differ")


def _verify_indexes(inspector, table: sa.Table, dialect: str, adopting: bool, issues: list[str]) -> None:
    actual = {
        item["name"]: item for item in inspector.get_indexes(table.name)
        if not item.get("duplicates_constraint")
    }
    expected = {item.name: item for item in table.indexes}
    for name in sorted(actual.keys() | expected.keys()):
        index = expected.get(name)
        installed = actual.get(name)
        if installed is None and adopting and name in QR_INDEXES:
            continue
        if index is None or installed is None:
            issues.append(f"{table.name}.{name}: unexpected or missing index")
            continue
        actual_options = installed.get("dialect_options", {})
        if (
            list(index.columns.keys()) != installed["column_names"]
            or bool(index.unique) != bool(installed["unique"])
            or installed.get("column_sorting")
            or actual_options.get("postgresql_using", "btree") != "btree"
            or _expression(index.dialect_options[dialect].get("where"))
            != _expression(actual_options.get(f"{dialect}_where"))
        ):
            issues.append(f"{table.name}.{name}: index definition differs")


def verify_schema(connection: sa.Connection, *, adopting: bool = False, phase3: bool = False,
                  phase4: bool = False) -> None:
    """Fail closed on drift. Only known additive QR differences can be repaired."""
    from app.database.schema_0004 import schema as phase3_schema
    from app.database.schema_0005 import schema as phase4_schema

    expected_schema = phase4_schema if phase4 else phase3_schema if phase3 else schema
    inspector = sa.inspect(connection)
    dialect = connection.dialect.name
    reflected_tables = set(inspector.get_table_names()) - {VERSION_TABLE, LEGACY_VERSION_TABLE}
    missing = sorted(expected_schema.tables.keys() - reflected_tables)
    extra = sorted(reflected_tables - expected_schema.tables.keys())
    if missing or extra:
        raise SchemaMismatch(f"OLTP tables differ (missing: {missing}, unexpected: {extra}).")

    issues = []
    migrator = MigrationContext.configure(connection).impl
    enums = {item["name"]: item["labels"] for item in inspector.get_enums()} if dialect == "postgresql" else {}
    for table in expected_schema.sorted_tables:
        name = table.name
        actual = {item["name"]: item for item in inspector.get_columns(name)}
        for extra_column in sorted(actual.keys() - table.c.keys()):
            issues.append(f"{name}.{extra_column}: unexpected column")
        for column in table.columns:
            label = f"{name}.{column.name}"
            installed = actual.get(column.name)
            optional_qr = column.name in QR_COLUMNS.get(name, set())
            if installed is None:
                if not (adopting and optional_qr):
                    issues.append(f"{label}: missing column")
                continue
            if column.nullable != installed["nullable"]:
                issues.append(f"{label}: nullability differs")
            probe = sa.Column(column.name, installed["type"])
            if migrator.compare_type(probe, column):
                issues.append(f"{label}: type differs")
            if dialect == "postgresql" and isinstance(column.type, sa.Enum):
                if enums.get(column.type.name) != column.type.enums:
                    issues.append(f"{label}: enum labels differ")
            wanted_default = column.server_default.arg if column.server_default else None
            current_default = installed["default"]
            if (adopting or dialect == "sqlite") and optional_qr and current_default is None:
                continue
            wanted = _expression(wanted_default)
            current = _expression(current_default).strip("'")
            if dialect == "sqlite" and wanted == "true":
                wanted = "1"
            if wanted != current:
                issues.append(f"{label}: server default differs")
        _verify_keys(inspector, table, issues)
        _verify_indexes(inspector, table, dialect, adopting, issues)
        expected_checks = POSTGRES_CHECKS.get(name, {}) if dialect == "postgresql" else {}
        checks = {item["name"]: item for item in inspector.get_check_constraints(name)}
        for check in checks.keys() | expected_checks.keys():
            if check not in checks and adopting:
                continue
            if check not in checks or check not in expected_checks or (
                _expression(checks[check]["sqltext"]) != _expression(expected_checks[check])
            ):
                issues.append(f"{name}.{check}: check constraint differs")

    if dialect == "postgresql":
        invalid_objects = connection.execute(sa.text("""
            SELECT count(*) FROM pg_catalog.pg_constraint
            WHERE connamespace = current_schema()::regnamespace AND NOT convalidated
        """)).scalar_one()
        invalid_objects += connection.execute(sa.text("""
            SELECT count(*) FROM pg_catalog.pg_index i
            JOIN pg_catalog.pg_class t ON t.oid = i.indrelid
            WHERE t.relnamespace = current_schema()::regnamespace AND NOT i.indisvalid
        """)).scalar_one()
        if invalid_objects:
            issues.append("schema contains unvalidated constraints or invalid indexes")
    if issues:
        raise SchemaMismatch("OLTP schema does not match the operational baseline: " + "; ".join(issues))
