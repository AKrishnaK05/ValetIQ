"""Fixtures restricted to disposable PostgreSQL and Redis deployments."""

from __future__ import annotations

import os
import secrets
import subprocess
import sys

import pytest
from sqlalchemy.engine import URL, make_url

from app.core.config import get_settings


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def integration_settings():
    if os.environ.get("VALETIQ_INTEGRATION") != "1":
        pytest.skip("Requires the disposable operational verification stack.")
    settings = get_settings()
    url = make_url(settings.DATABASE_URL)
    if url.drivername != "postgresql+asyncpg" or not (url.database or "").startswith("valetiq_test_"):
        pytest.fail("Integration tests require a dedicated valetiq_test_* PostgreSQL database.")
    if settings.REDIS_MODE != "server":
        pytest.fail("Integration tests require real Redis.")
    return settings


@pytest.fixture
async def isolated_database(integration_settings):
    import asyncpg

    base_url = make_url(integration_settings.DATABASE_URL)
    name = f"valetiq_test_case_{secrets.token_hex(6)}"
    control = base_url.set(drivername="postgresql", database="postgres")
    connection = await asyncpg.connect(control.render_as_string(hide_password=False))
    try:
        # Only this newly generated database is used by the test.
        await connection.execute(f'CREATE DATABASE "{name}"')
    finally:
        await connection.close()
    yield base_url.set(database=name)


@pytest.fixture
def migration():
    def run(url: URL, action: str = "upgrade", *, revision: str | None = None):
        command = [sys.executable, "-B", "-m", "app.database.migrate", action]
        if revision is not None:
            from app.database.migrate import alembic_config

            command = [sys.executable, "-B", "-m", "alembic", "-c", alembic_config().config_file_name,
                       "upgrade", revision]
        return subprocess.run(
            command,
            env={**os.environ, "DATABASE_URL": url.render_as_string(hide_password=False)},
            capture_output=True,
            text=True,
            timeout=45,
        )

    return run
