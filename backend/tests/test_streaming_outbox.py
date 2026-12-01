"""Application transaction and platform authorization checks."""
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.models.operations import OutboxEvent
from app.services.event_bus import record_domain_event
from .conftest import login_as


@pytest.mark.anyio
async def test_outbox_transaction_rollback_and_commit(test_env):
    session = str(uuid4())
    async with test_env["SessionMaker"]() as writer:
        await record_domain_event(
            writer, aggregate_type="valet_session", aggregate_id=session, session_id=session,
            business_id=str(uuid4()), event_type="vehicle.requested", payload={"channel": "QR_WEB"},
        )
        await writer.flush()
        await writer.rollback()
    async with test_env["SessionMaker"]() as reader:
        assert await reader.scalar(select(OutboxEvent).where(OutboxEvent.aggregate_id == session)) is None
        event = await record_domain_event(
            reader, aggregate_type="valet_session", aggregate_id=session, session_id=session,
            business_id=str(uuid4()), event_type="vehicle.requested",
            payload={"channel": "QR_WEB", "customer_token": "private"},
        )
        await reader.commit()
        event_id = event.event_id
    async with test_env["SessionMaker"]() as reader:
        event = await reader.get(OutboxEvent, event_id)
        assert event.payload["payload"] == {"channel": "QR_WEB"}
        assert event.published_at is None


@pytest.mark.anyio
async def test_platform_metrics_are_global_and_status_reports_configuration(test_env, monkeypatch, tmp_path):
    client = test_env["client"]
    path = "/api/v1/platform/health"
    assert (await client.get(path)).status_code == 401
    tenant = await login_as(client, "admina@valetiq.com", "Admin@123")
    assert (await client.get(path, headers={"Authorization": f"Bearer {tenant}"})).status_code == 403

    platform = await login_as(client, "super@valetiq.com", "Super@123")
    headers = {"Authorization": f"Bearer {platform}"}
    monkeypatch.setattr(get_settings(), "REDIS_MODE", "memory")
    monkeypatch.delenv("STREAMING_ENABLED", raising=False)
    health = await client.get(path, headers=headers)
    assert health.status_code == 200
    assert health.json()["redis"] == "not_configured"
    assert health.json()["kafka"] == "not_configured"
    assert health.json()["outbox"]["last_confirmed_publication_at"] is None

    monkeypatch.setenv("STREAMING_ENABLED", "true")
    monkeypatch.setenv("STREAM_STATUS_DIR", str(tmp_path))
    health = (await client.get(path, headers=headers)).json()
    assert health["kafka"] == "unknown"
    assert health["spark"] == {"status": "unknown"}
