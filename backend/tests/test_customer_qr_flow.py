"""End-to-End Tests for QR-Based Customer Web App Flow & Admin QR Management."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.core.customer_access import ticket_digest
from app.models.operations import NotificationLog, ValetSession


async def _login(client, email: str, password: str) -> str:
    res = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


@pytest.mark.anyio
async def test_qr_management_and_customer_e2e_journey(test_env):
    client = test_env["client"]
    SessionMaker = test_env["SessionMaker"]
    biz_id = test_env["biz_a_id"]

    admin_token = await _login(client, "admina@valetiq.com", "Admin@123")
    valet_token = await _login(client, "valet1@valetiq.com", "Valet@123")
    admin_hdr = {"Authorization": f"Bearer {admin_token}"}
    valet_hdr = {"Authorization": f"Bearer {valet_token}"}

    # 1. Admin fetches QR info
    qr_res = await client.get(f"/api/v1/businesses/{biz_id}/qr", headers=admin_hdr)
    assert qr_res.status_code == 200, qr_res.text
    qr_data = qr_res.json()
    assert qr_data["qr_active"] is True
    assert "/valet/" in qr_data["qr_url"]
    first_qr_token = qr_data["qr_token"]

    # 2. Customer resolves business via QR token
    biz_res = await client.get(f"/api/customer/business/{first_qr_token}")
    assert biz_res.status_code == 200, biz_res.text
    assert biz_res.json()["business_code"] == "BIZ-A"

    # 3. Admin deactivates QR -> customer lookup fails
    deact = await client.patch(
        f"/api/v1/businesses/{biz_id}/qr/status",
        headers=admin_hdr,
        json={"qr_active": False},
    )
    assert deact.status_code == 200
    assert deact.json()["qr_active"] is False

    fail_res = await client.get(f"/api/customer/business/{first_qr_token}")
    assert fail_res.status_code == 404

    # Re-activate and regenerate QR -> old token invalidated
    await client.patch(
        f"/api/v1/businesses/{biz_id}/qr/status",
        headers=admin_hdr,
        json={"qr_active": True},
    )
    regen = await client.post(f"/api/v1/businesses/{biz_id}/qr/regenerate", headers=admin_hdr)
    assert regen.status_code == 200
    new_qr_token = regen.json()["qr_token"]
    assert new_qr_token != first_qr_token

    old_fail = await client.get(f"/api/customer/business/{first_qr_token}")
    assert old_fail.status_code == 404

    new_ok = await client.get(f"/api/customer/business/{new_qr_token}")
    assert new_ok.status_code == 200

    # 4. Customer submits valet request without phone number (account-free)
    req_res = await client.post(
        "/api/customer/requests",
        json={
            "business_identifier": new_qr_token,
            "registration_number": "DL09QR1234",
            "vehicle_type": "SUV",
            "vehicle_model": "Tata Safari",
            "vehicle_color": "Midnight Black",
            "customer_name": "QR Guest",
        },
    )
    assert req_res.status_code == 201, req_res.text
    ticket = req_res.json()
    c_token = ticket["customer_token"]
    customer = {"Authorization": f"Bearer {c_token}"}
    assert ticket["ticket_code"].startswith("VIQ-")
    assert ticket["request_channel"] == "QR_WEB"
    assert ticket["vehicle"]["vehicle_color"] == "Midnight Black"
    assert ticket["session_status"] in ("REQUESTED", "COLLECTION_ASSIGNED")

    # 5. Ticket enumeration protection: guessing ticket_code or random token fails
    enum_res = await client.get("/api/customer/ticket", headers={"Authorization": f"Bearer {ticket['ticket_code']}"})
    assert enum_res.status_code == 401

    # Fetch session_id from DB for valet actions & verify IN_APP notification channel
    async with SessionMaker() as db:
        sess = (
            await db.execute(select(ValetSession).where(ValetSession.customer_token == ticket_digest(c_token)))
        ).scalar_one()
        session_id = sess.session_id
        notif = (
            await db.execute(
                select(NotificationLog).where(NotificationLog.session_id == session_id)
            )
        ).scalars().first()
        assert notif is not None
        assert notif.channel == "IN_APP"

    # 6. Valet collects & confirms parked
    c_res = await client.post(
        f"/api/v1/sessions/{session_id}/collect",
        headers=valet_hdr,
        json={"fuel_level_pct": 80, "odometer_km": 12400, "existing_damage_flag": False},
    )
    assert c_res.status_code == 200, c_res.text

    p_res = await client.post(
        f"/api/v1/sessions/{session_id}/confirm-parked",
        headers=valet_hdr,
        json={},
    )
    assert p_res.status_code == 200, p_res.text

    status_res = await client.get("/api/customer/ticket/status", headers=customer)
    assert status_res.status_code == 200
    assert status_res.json()["session_status"] == "PARKED"
    assert status_res.json()["parking_location"] is not None

    # 7. Customer requests retrieval (and duplicate retrieval is blocked)
    ret_res = await client.post("/api/customer/ticket/retrieve", headers=customer)
    assert ret_res.status_code == 200, ret_res.text
    assert ret_res.json()["session_status"] in ("RETRIEVAL_REQUESTED", "RETRIEVAL_ASSIGNED")

    dup_ret = await client.post("/api/customer/ticket/retrieve", headers=customer)
    assert dup_ret.status_code == 409

    # 8. Valet advances retrieval to READY_FOR_PICKUP
    for stage in ("RETRIEVING", "ON_THE_WAY", "READY_FOR_PICKUP"):
        st_res = await client.post(
            f"/api/v1/sessions/{session_id}/retrieval-progress",
            headers=valet_hdr,
            json={"stage": stage},
        )
        assert st_res.status_code == 200, st_res.text

    ready_status = (await client.get("/api/customer/ticket/status", headers=customer)).json()
    assert ready_status["session_status"] == "READY_FOR_PICKUP"
    assert ready_status["handover_verification"]["otp_required"] is True
    retired = await client.post(f"/api/customer/tickets/{c_token}/verify-otp", headers=customer, json={"otp": "000000"})
    assert retired.status_code == 403
    assert "otp_code" not in ready_status["handover_verification"]
    otp_code = (await client.get("/api/customer/ticket/handover-code", headers=customer)).json()["otp"]
    assert otp_code and len(otp_code) == 6

    # 9. Wrong OTP fails and decrements remaining attempts; right OTP completes handover
    bad_otp = await client.post(
        f"/api/v1/sessions/{session_id}/verify-handover",
        headers=valet_hdr,
        json={"otp": "000000" if otp_code != "000000" else "999999"},
    )
    assert bad_otp.status_code == 400

    ok_otp = await client.post(
        f"/api/v1/sessions/{session_id}/verify-handover",
        headers=valet_hdr,
        json={"otp": otp_code},
    )
    assert ok_otp.status_code == 200, ok_otp.text
    assert ok_otp.json()["session_status"] == "COMPLETED"

    # 10. Customer submits review (and duplicate review is blocked)
    rev_res = await client.post(
        "/api/customer/ticket/review",
        headers=customer,
        json={
            "overall_rating": 5,
            "waiting_time_rating": 5,
            "staff_behavior_rating": 5,
            "vehicle_handling_rating": 5,
            "communication_rating": 5,
            "written_feedback": "Fast QR web valet experience!",
        },
    )
    assert rev_res.status_code == 201, rev_res.text

    dup_rev = await client.post(
        "/api/customer/ticket/review",
        headers=customer,
        json={
            "overall_rating": 4,
            "waiting_time_rating": 4,
            "staff_behavior_rating": 4,
            "vehicle_handling_rating": 4,
            "communication_rating": 4,
        },
    )
    assert dup_rev.status_code == 409

    # 11. Admin Desk direct request, edit vehicle details, and cancel session
    desk_res = await client.post(
        "/api/v1/sessions",
        headers=admin_hdr,
        json={
            "business_id": biz_id,
            "registration_number": "DL10AD0001",
            "vehicle_model": "Maruti Swift",
            "vehicle_type": "HATCHBACK",
            "vehicle_size": "COMPACT",
            "vehicle_color": "Red",
            "customer_name": "Walk-in Guest",
        },
    )
    assert desk_res.status_code == 201, desk_res.text
    desk_session_id = desk_res.json()["session_id"]
    assert desk_res.json()["request_channel"] == "ADMIN_DESK"

    edit_res = await client.patch(
        f"/api/v1/sessions/{desk_session_id}",
        headers=admin_hdr,
        json={"vehicle_model": "Maruti Baleno", "vehicle_color": "Blue"},
    )
    assert edit_res.status_code == 200, edit_res.text
    assert edit_res.json()["vehicle_model"] == "Maruti Baleno"
    assert edit_res.json()["vehicle_color"] == "Blue"

    cancel_res = await client.post(
        f"/api/v1/sessions/{desk_session_id}/cancel",
        headers=admin_hdr,
        json={"reason": "Guest changed plans"},
    )
    assert cancel_res.status_code == 200, cancel_res.text
    assert cancel_res.json()["session_status"] == "CANCELLED"
