"""Tests for Early Retrieval Reminder Cancellation, OTP Lockout, Admin Overrides, Reviews & Tips."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.operations import AuditLog, NotificationLog, RetrievalReminder
from .conftest import login_as


@pytest.mark.anyio
async def test_early_retrieval_otp_lockout_admin_override_review_and_tip(test_env):
    client = test_env["client"]
    SessionMaker = test_env["SessionMaker"]
    biz_a = test_env["biz_a_id"]

    valet1_token = await login_as(client, "valet1@valetiq.com", "Valet@123")
    admin_token = await login_as(client, "admina@valetiq.com", "Admin@123")
    h_v1 = {"Authorization": f"Bearer {valet1_token}"}
    h_admin = {"Authorization": f"Bearer {admin_token}"}

    # 1. Create -> Collect -> Park
    s_resp = await client.post(
        "/api/v1/sessions",
        headers=h_admin,
        json={
            "business_id": biz_a,
            "customer_phone": "+919777000001",
            "registration_number": "KA03AA1111",
            "vehicle_model": "Maruti Swift",
            "vehicle_size": "COMPACT",
        },
    )
    s_id = s_resp.json()["session_id"]
    guest = {"Authorization": f"Bearer {s_resp.json()['customer_token']}"}

    await client.post(f"/api/v1/sessions/{s_id}/collect", json={"fuel_level_pct": 65}, headers=h_v1)
    await client.post(f"/api/v1/sessions/{s_id}/confirm-parked", json={}, headers=h_v1)

    # Verify a reminder was scheduled
    async with SessionMaker() as db:
        rem = (await db.execute(select(RetrievalReminder).where(RetrievalReminder.session_id == s_id))).scalar_one()
        assert rem.status == "SCHEDULED"

    # 2. Admin triggers retrieval immediately (simulating offline customer) -> reminder MUST be cancelled!
    adm_ret = await client.post(
        f"/api/v1/sessions/{s_id}/admin-retrieve",
        json={"reason": "Customer phone battery dead at reception"},
        headers=h_admin,
    )
    assert adm_ret.status_code == 200
    assert adm_ret.json()["session_status"] == "RETRIEVAL_ASSIGNED"

    async with SessionMaker() as db:
        rem_after = (await db.execute(select(RetrievalReminder).where(RetrievalReminder.session_id == s_id))).scalar_one()
        assert rem_after.status == "CANCELLED"

    # 3. Advance to READY_FOR_PICKUP -> test wrong OTP attempts lockout -> Admin PIN emergency handover
    assigned_vid = adm_ret.json()["assigned_valet"]["valet_id"]
    valet2_token = await login_as(client, "valet2@valetiq.com", "Valet@123")
    ret_h = h_v1 if assigned_vid == test_env["v1_id"] else {"Authorization": f"Bearer {valet2_token}"}

    started = await client.post(f"/api/v1/sessions/{s_id}/retrieval-progress", json={"stage": "RETRIEVING"}, headers=ret_h)
    assert started.status_code == 200
    ready = await client.post(f"/api/v1/sessions/{s_id}/retrieval-progress", json={"stage": "READY_FOR_PICKUP"}, headers=ret_h)
    assert ready.status_code == 200
    otp = (await client.get("/api/customer/ticket/handover-code", headers=guest)).json()["otp"]
    wrong = "000000" if otp != "000000" else "999999"

    for _ in range(5):
        bad_otp = await client.post(
            f"/api/v1/sessions/{s_id}/verify-handover",
            json={"otp": wrong},
            headers=ret_h,
        )
        assert bad_otp.status_code == 400

    # 6th attempt -> locked (409)
    locked = await client.post(
        f"/api/v1/sessions/{s_id}/verify-handover",
        json={"otp": wrong},
        headers=ret_h,
    )
    assert locked.status_code == 409

    # Wrong Admin PIN fails with 403
    bad_pin = await client.post(
        f"/api/v1/sessions/{s_id}/admin-override-handover",
        json={"admin_pin": "0000", "override_reason": "Emergency handover"},
        headers=h_admin,
    )
    assert bad_pin.status_code == 403

    # Correct Admin PIN (4321) succeeds
    ok_override = await client.post(
        f"/api/v1/sessions/{s_id}/admin-override-handover",
        json={"admin_pin": "4321", "override_reason": "Verified customer physical ID at desk"},
        headers=h_admin,
    )
    assert ok_override.status_code == 200
    assert ok_override.json()["session_status"] == "COMPLETED"

    # Duplicate handover attempt blocked (409)
    dup_handover = await client.post(
        f"/api/v1/sessions/{s_id}/admin-override-handover",
        json={"admin_pin": "4321", "override_reason": "Retry"},
        headers=h_admin,
    )
    assert dup_handover.status_code == 409

    # 4. Submit Review (prevent duplicates) + Optional Online Valet Tip
    rev = await client.post(
        f"/api/v1/sessions/{s_id}/review",
        headers=guest,
        json={
            "overall_rating": 5,
            "waiting_time_rating": 5,
            "staff_behavior_rating": 5,
            "vehicle_handling_rating": 5,
            "communication_rating": 5,
            "written_feedback": "Super helpful admin & valet!",
        },
    )
    assert rev.status_code == 201

    dup_rev = await client.post(
        f"/api/v1/sessions/{s_id}/review",
        headers=guest,
        json={
            "overall_rating": 4,
            "waiting_time_rating": 4,
            "staff_behavior_rating": 4,
            "vehicle_handling_rating": 4,
            "communication_rating": 4,
        },
    )
    assert dup_rev.status_code == 409

    tip = await client.post(
        f"/api/v1/sessions/{s_id}/tip",
        headers=guest,
        json={"amount": 100.0, "payment_method": "UPI"},
    )
    assert tip.status_code == 201
    assert tip.json()["amount"] == 100.0

    hist = await client.get("/api/v1/analytics/historical", headers=h_admin)
    assert hist.status_code == 200
    assert hist.json()["tip_count"] == 1
    assert hist.json()["total_tips_inr"] == 100.0

    async with SessionMaker() as db:
        audits = (await db.execute(select(AuditLog).where(AuditLog.session_id == s_id))).scalars().all()
        actions = {a.action for a in audits}
        assert "ADMIN_OVERRIDE_HANDOVER" in actions
        assert "VALET_TIP_SUBMITTED" in actions
