"""Exercise clean migration and the accepted ORM-era adoption paths."""

from __future__ import annotations

import asyncio
from pathlib import Path
from datetime import datetime, timezone
from hashlib import sha256
import os

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import create_async_engine

from app.database.schema_0003 import schema as phase2_schema
from app.models import Business
from app.models.enums import BusinessType

HEAD = "0004_security_boundaries"
LEGACY_BASE = "0001_initial_schema"
LEGACY_QR = "0002_qr_customer_web_app"

pytestmark = pytest.mark.anyio


async def test_empty_postgres_repeat_and_drift(isolated_database, migration):
    results = await asyncio.gather(*(asyncio.to_thread(migration, isolated_database) for _ in range(2)))
    for result in results:
        assert result.returncode == 0, result.stderr
    for action in ("upgrade", "check"):
        result = migration(isolated_database, action)
        assert result.returncode == 0, result.stderr

    engine = create_async_engine(isolated_database)
    try:
        async with engine.begin() as connection:
            assert await connection.scalar(sa.text("SELECT version_num FROM valetiq_schema_version")) == HEAD
            # Keep the name and uniqueness but change the protected set of statuses.
            await connection.execute(sa.text("DROP INDEX uq_active_space_assignment"))
            await connection.execute(sa.text("""
                CREATE UNIQUE INDEX uq_active_space_assignment ON parking_assignments(space_id)
                WHERE status = 'RESERVED'
            """))
        rejected = migration(isolated_database)
        assert rejected.returncode == 1
        assert "uq_active_space_assignment: index definition differs" in rejected.stderr
    finally:
        await engine.dispose()


@pytest.mark.parametrize("legacy_revision", [None, LEGACY_BASE, LEGACY_QR])
async def test_postgres_adopts_verified_orm_schema(isolated_database, migration, legacy_revision):
    engine = create_async_engine(isolated_database)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(phase2_schema.create_all)
            await connection.execute(sa.insert(Business.__table__).values(
                business_id="fixture-business", business_code="ADOPT-FIXTURE",
                business_name="Preserved Business", address="Synthetic address", business_type=BusinessType.CAFE,
                qr_token="synthetic-existing-qr",
            ))
            if legacy_revision is not None:
                await connection.execute(sa.text("CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)"))
                await connection.execute(sa.text("INSERT INTO alembic_version VALUES (:revision)"), {"revision": legacy_revision})
            if legacy_revision == LEGACY_BASE:
                # Exercise the 0001 pre-QR layout, including its pre-existing customer rows.
                await connection.execute(sa.text("ALTER TABLE businesses DROP COLUMN qr_token, DROP COLUMN qr_active"))
                await connection.execute(sa.text("ALTER TABLE vehicles DROP COLUMN vehicle_color"))
                await connection.execute(sa.text("ALTER TABLE valet_sessions DROP COLUMN customer_token, DROP COLUMN request_channel"))

        result = migration(isolated_database)
        assert result.returncode == 0, result.stderr
        checked = migration(isolated_database, "check")
        assert checked.returncode == 0, checked.stderr
        async with engine.connect() as connection:
            assert await connection.scalar(sa.text("SELECT version_num FROM valetiq_schema_version")) == HEAD
            if legacy_revision is not None:
                assert await connection.scalar(sa.text("SELECT version_num FROM alembic_version")) == legacy_revision
            business = (await connection.execute(sa.text(
                "SELECT business_id, business_name, qr_token, qr_active FROM businesses"
            ))).one()
            expected_token = None if legacy_revision == LEGACY_BASE else "synthetic-existing-qr"
            assert tuple(business) == ("fixture-business", "Preserved Business", expected_token, True)
    finally:
        await engine.dispose()


async def test_legacy_sql_is_detected_and_left_intact(isolated_database, migration):
    import asyncpg

    source = Path(os.environ["VALETIQ_LEGACY_SCHEMA"])
    dsn = isolated_database.set(drivername="postgresql").render_as_string(hide_password=False)
    connection = await asyncpg.connect(dsn)
    try:
        await connection.execute(source.read_text(encoding="utf-8"))
        await connection.execute("""
            INSERT INTO businesses (business_code, business_name, business_type, address, latitude, longitude)
            VALUES ('SQL-OLD', 'Legacy Business', 'CAFE', 'Synthetic address', 0, 0)
        """)
        outcome = migration(isolated_database)
        assert outcome.returncode == 1
        assert "Original schema.sql layout detected" in outcome.stderr
        assert await connection.fetchval("SELECT count(*) FROM businesses WHERE business_code = 'SQL-OLD'") == 1
        assert await connection.fetchval("SELECT pg_typeof(business_id)::text FROM businesses") == "uuid"
        assert await connection.fetchval("SELECT to_regclass('valetiq_schema_version')") is None
    finally:
        await connection.close()


async def test_forward_security_migration_from_phase2_preserves_custody(isolated_database, migration):
    start = migration(isolated_database, revision="0003_operational_baseline")
    assert start.returncode == 0, start.stderr
    engine = create_async_engine(isolated_database)
    raw_token = "synthetic-prior-ticket"
    now = datetime.now(timezone.utc)
    try:
        async with engine.begin() as db:
            await db.execute(sa.insert(Business.__table__).values(
                business_id="legacy-venue", business_code="P3-LEGACY", business_name="Legacy Venue",
                address="Synthetic address", business_type=BusinessType.CAFE,
            ))
            await db.execute(phase2_schema.tables["customers"].insert().values(
                customer_id="legacy-guest", phone_number="+15550104242", registration_date=now,
                customer_type="WALK_IN", customer_segment="STANDARD", is_synthetic=True,
            ))
            await db.execute(phase2_schema.tables["vehicles"].insert().values(
                vehicle_id="legacy-car", customer_id="legacy-guest", registration_number="SYNTHOLD",
                vehicle_model="Synthetic", vehicle_type="SEDAN", vehicle_size="STANDARD",
                fuel_type="PETROL", created_at=now,
            ))
            await db.execute(phase2_schema.tables["valet_sessions"].insert().values(
                session_id="prior-session", ticket_code="VIQ-LEGACY", customer_token=raw_token,
                customer_id="legacy-guest", vehicle_id="legacy-car", business_id="legacy-venue",
                session_status="READY_FOR_PICKUP", request_timestamp=now, is_synthetic=True,
                otp_hash="legacy-verifier", otp_expires_at=now, otp_attempts=0,
            ))
            await db.execute(phase2_schema.tables["notification_logs"].insert().values(
                notification_id="legacy-notice", session_id="prior-session", channel="IN_APP",
                template_name="HANDOVER_OTP", delivery_status="SENT", sent_at=now,
                payload={"otp": "000000", "ticket_code": "VIQ-LEGACY"},
            ))
        result = migration(isolated_database)
        assert result.returncode == 0, result.stderr
        async with engine.connect() as db:
            stored = (await db.execute(sa.text(
                "SELECT customer_token, customer_id, otp_hash, session_status FROM valet_sessions WHERE session_id = 'prior-session'"
            ))).one()
            assert tuple(stored) == (sha256(raw_token.encode()).hexdigest(), "legacy-guest", None, "READY_FOR_PICKUP")
            assert await db.scalar(sa.text("SELECT payload FROM notification_logs WHERE notification_id = 'legacy-notice'")) == {
                "ticket_code": "VIQ-LEGACY",
            }
            assert await db.scalar(sa.text("SELECT version_num FROM valetiq_schema_version")) == HEAD
    finally:
        await engine.dispose()


async def test_sqlite_adopts_startup_era_qr_columns(tmp_path, monkeypatch, migration):
    monkeypatch.setenv("APP_ENV", "development")
    url = URL.create("sqlite+aiosqlite", database=str(tmp_path / "sqlite-adoption.db"))
    engine = create_async_engine(url)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(phase2_schema.create_all)
            await connection.execute(sa.insert(Business.__table__).values(
                business_id="sqlite-preserved", business_code="SQLITE-OLD",
                business_name="SQLite Business", address="Synthetic address", business_type=BusinessType.CAFE,
                qr_token="synthetic-sqlite-qr",
            ))
            for name in ("ix_businesses_qr_token", "ix_valet_sessions_customer_token"):
                await connection.execute(sa.text(f"DROP INDEX {name}"))
            await connection.execute(sa.text("ALTER TABLE businesses DROP COLUMN qr_active"))
            await connection.execute(sa.text("ALTER TABLE businesses ADD COLUMN qr_active BOOLEAN NOT NULL DEFAULT 1"))
            await connection.execute(sa.text("ALTER TABLE valet_sessions DROP COLUMN request_channel"))
            await connection.execute(sa.text(
                "ALTER TABLE valet_sessions ADD COLUMN request_channel VARCHAR(24) NOT NULL DEFAULT 'QR_WEB'"
            ))
        result = migration(url)
        assert result.returncode == 0, result.stderr
        async with engine.connect() as connection:
            assert await connection.scalar(sa.text("SELECT version_num FROM valetiq_schema_version")) == HEAD
            value = await connection.scalar(sa.text(
                "SELECT qr_token FROM businesses WHERE business_id = 'sqlite-preserved'"
            ))
            assert value == "synthetic-sqlite-qr"
            indexes = await connection.run_sync(lambda conn: sa.inspect(conn).get_indexes("businesses"))
            assert any(item["unique"] for item in indexes if item["name"] == "ix_businesses_qr_token")
    finally:
        await engine.dispose()
