"""Run online migrations through the same async drivers as the API."""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

import sqlalchemy as sa
from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine

import app.models  # noqa: F401  Register runtime metadata for Alembic's drift check.
from app.core.config import get_settings
from app.database.schema_validation import LEGACY_VERSION_TABLE, VERSION_TABLE, verify_schema
from app.database.session import Base

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name, disable_existing_loggers=False)


def _include_object(obj, name, type_, reflected, compare_to):
    return not (type_ == "table" and name == LEGACY_VERSION_TABLE)


def _run(connection: sa.Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        version_table=VERSION_TABLE,
        include_object=_include_object,
        compare_server_default=False,  # The baseline retains two QR compatibility defaults.
        transactional_ddl=True,
    )
    with context.begin_transaction():
        context.run_migrations()
        if config.attributes.get("verify_schema"):
            verify_schema(connection, phase3=True)


async def _run_online() -> None:
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, poolclass=pool.NullPool, hide_parameters=True)
    try:
        async with engine.connect() as connection:
            async with connection.begin():
                if connection.dialect.name == "postgresql":
                    await connection.execute(sa.text("SET LOCAL lock_timeout = '15s'"))
                    # One database-scoped lock for the entire migration, including adoption.
                    await connection.execute(sa.text("SELECT pg_advisory_xact_lock(1620133551)"))
                elif connection.dialect.name == "sqlite":
                    await connection.exec_driver_sql("BEGIN IMMEDIATE")
                else:
                    raise RuntimeError("ValetIQ migrations support PostgreSQL and development SQLite.")
                await connection.run_sync(_run)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    raise RuntimeError("The operational baseline requires an online schema check.")
asyncio.run(_run_online())
