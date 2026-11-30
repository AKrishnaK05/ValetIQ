"""Tests for JWT Authentication, Refresh, RBAC, and Multi-Tenant Isolation."""

from __future__ import annotations

import pytest
from .conftest import login_as


@pytest.mark.anyio
async def test_auth_login_refresh_and_rbac(test_env):
    client = test_env["client"]

    # Bad credentials fail
    bad = await client.post("/api/v1/auth/login", json={"email": "admina@valetiq.com", "password": "wrong"})
    assert bad.status_code == 401

    # Valid login + refresh
    login_resp = await client.post("/api/v1/auth/login", json={"email": "admina@valetiq.com", "password": "Admin@123"})
    assert login_resp.status_code == 200
    tokens = login_resp.json()
    assert tokens["role"] == "BUSINESS_ADMIN"

    ref_resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ref_resp.status_code == 200
    assert "access_token" in ref_resp.json()

    # Tenant Isolation: Admin A cannot access Business B's QR or analytics
    headers_a = {"Authorization": f"Bearer {tokens['access_token']}"}
    cross_qr = await client.get(f"/api/v1/businesses/{test_env['biz_b_id']}/qr", headers=headers_a)
    assert cross_qr.status_code == 403

    cross_analytics = await client.get(
        f"/api/v1/analytics/live-summary?business_id={test_env['biz_b_id']}",
        headers=headers_a,
    )
    assert cross_analytics.status_code == 403

    # RBAC: Valet cannot access admin analytics or create businesses
    valet_token = await login_as(client, "valet1@valetiq.com", "Valet@123")
    headers_v = {"Authorization": f"Bearer {valet_token}"}
    v_analytics = await client.get("/api/v1/analytics/live-summary", headers=headers_v)
    assert v_analytics.status_code == 403

    v_biz = await client.post(
        "/api/v1/businesses",
        json={"business_code": "NEW", "business_name": "X", "business_type": "CAFE", "address": "Y"},
        headers=headers_v,
    )
    assert v_biz.status_code == 403
