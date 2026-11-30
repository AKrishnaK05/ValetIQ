"""Production Hardening Tests: Probes, Metrics, Security Headers, Rate Limiting, Safety Guards & ML Dispatch."""

from __future__ import annotations

import pytest
from app.core.config import Settings
from .conftest import login_as


@pytest.mark.anyio
async def test_health_probes_security_headers_and_metrics(test_env):
    client = test_env["client"]

    live = await client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"
    # Verify security headers & correlation ID
    assert live.headers.get("X-Content-Type-Options") == "nosniff"
    assert live.headers.get("X-Frame-Options") == "DENY"
    assert live.headers.get("X-Request-ID")

    ready = await client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["ready"] is True
    assert ready.json()["database"] is True
    assert ready.json()["redis"] is True

    m = await client.get("/metrics")
    assert m.status_code == 200
    assert m.json()["total_requests"] >= 2


@pytest.mark.anyio
async def test_login_rate_limiting_returns_429(test_env):
    client = test_env["client"]
    # Threshold is 20/min; 21st request from same IP must return 429
    for _ in range(20):
        r = await client.post("/api/v1/auth/login", json={"email": "admina@valetiq.com", "password": "wrong"})
        assert r.status_code == 401

    throttled = await client.post("/api/v1/auth/login", json={"email": "admina@valetiq.com", "password": "wrong"})
    assert throttled.status_code == 429
    assert throttled.headers.get("Retry-After") == "60"


def test_production_secret_safety_guard():
    # Default dev secrets must be blocked if APP_ENV=production
    bad_cfg = Settings(_env_file=None, APP_ENV="production")
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        bad_cfg.validate_production_safety()

    bad_cors = Settings(
        _env_file=None,
        APP_ENV="production",
        SECRET_KEY="A" * 48,
        OTP_HMAC_SECRET="B" * 32,
        CORS_ORIGINS=["*"],
    )
    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        bad_cors.validate_production_safety()

    ok_cfg = Settings(
        _env_file=None,
        APP_ENV="production",
        SECRET_KEY="A" * 48,
        OTP_HMAC_SECRET="B" * 32,
        CORS_ORIGINS=["https://admin.valetiq.com"],
    )
    ok_cfg.validate_production_safety()


@pytest.mark.anyio
async def test_ml_assisted_allocation_and_dispatch(test_env):
    client = test_env["client"]
    valet_tok = await login_as(client, "valet1@valetiq.com", "Valet@123")
    h_v = {"Authorization": f"Bearer {valet_tok}"}
    admin = {"Authorization": f"Bearer {await login_as(client, 'admina@valetiq.com', 'Admin@123')}"}

    s = await client.post(
        "/api/v1/sessions",
        headers=admin,
        json={
            "business_id": test_env["biz_a_id"],
            "customer_phone": "+919111222333",
            "registration_number": "PB08ML01",
            "vehicle_model": "Honda City",
            "vehicle_size": "STANDARD",
        },
    )
    assert s.status_code == 201
    s_id = s.json()["session_id"]

    col = await client.post(f"/api/v1/sessions/{s_id}/collect", json={"fuel_level_pct": 80}, headers=h_v)
    assert col.status_code == 200
    assert col.json()["session_status"] == "PARKING_ASSIGNED"
    await client.post(f"/api/v1/sessions/{s_id}/confirm-parked", json={}, headers=h_v)

    guest = {"Authorization": f"Bearer {s.json()['customer_token']}"}
    ret = await client.post(f"/api/v1/sessions/{s_id}/request-retrieval", headers=guest)
    assert ret.status_code == 200
    assert ret.json()["estimated_retrieval_eta_sec"] > 0
