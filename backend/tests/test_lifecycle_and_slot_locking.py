"""End-to-End Lifecycle, Atomic Slot Exclusion, Facility Spillover, GPS Transit & Re-dispatch Tests."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models.operations import NotificationLog, OutboxEvent
from .conftest import login_as


@pytest.mark.anyio
async def test_full_lifecycle_gps_and_slot_exclusivity(test_env):
    client = test_env["client"]
    SessionMaker = test_env["SessionMaker"]
    biz_a = test_env["biz_a_id"]

    valet1_token = await login_as(client, "valet1@valetiq.com", "Valet@123")
    valet2_token = await login_as(client, "valet2@valetiq.com", "Valet@123")
    admin_token = await login_as(client, "admina@valetiq.com", "Admin@123")
    h_v1 = {"Authorization": f"Bearer {valet1_token}"}
    h_v2 = {"Authorization": f"Bearer {valet2_token}"}
    h_admin = {"Authorization": f"Bearer {admin_token}"}

    # 1. Customer creates valet request
    s1_resp = await client.post(
        "/api/v1/sessions",
        headers=h_admin,
        json={
            "business_id": biz_a,
            "customer_phone": "+919888000001",
            "customer_name": "Aarav",
            "registration_number": "PB08XX1234",
            "vehicle_model": "Honda City",
            "vehicle_type": "SEDAN",
            "vehicle_size": "STANDARD",
        },
    )
    assert s1_resp.status_code == 201, s1_resp.text
    s1 = s1_resp.json()
    s1_id = s1["session_id"]
    assert s1["session_status"] == "COLLECTION_ASSIGNED"

    # GPS tracking MUST be active during active collection assignment
    gps_active = await client.post(
        "/api/v1/valets/me/location",
        json={"latitude": 28.5360, "longitude": 77.2110},
        headers=h_v1,
    )
    assert gps_active.status_code == 200
    assert gps_active.json()["accepted"] is True

    # 2. Valet collects vehicle -> intelligent allocation locks Facility Near Slot 01
    col_resp = await client.post(
        f"/api/v1/sessions/{s1_id}/collect",
        json={"fuel_level_pct": 70, "existing_damage_flag": False},
        headers=h_v1,
    )
    assert col_resp.status_code == 200, col_resp.text
    col_data = col_resp.json()
    assert col_data["session_status"] == "PARKING_ASSIGNED"
    space1_id = col_data["parking_location"]["space_id"]

    # 3. Second vehicle arrives -> must NOT get space1_id! (Slot 02 in Facility Near)
    s2_resp = await client.post(
        "/api/v1/sessions",
        headers=h_admin,
        json={
            "business_id": biz_a,
            "customer_phone": "+919888000002",
            "registration_number": "DL01YY9999",
            "vehicle_model": "Toyota Fortuner",
            "vehicle_type": "SUV",
            "vehicle_size": "LARGE",
        },
    )
    assert s2_resp.status_code == 201
    s2_id = s2_resp.json()["session_id"]
    col2_resp = await client.post(
        f"/api/v1/sessions/{s2_id}/collect",
        json={"fuel_level_pct": 55, "existing_damage_flag": False},
        headers=h_v2,
    )
    assert col2_resp.status_code == 200
    space2_id = col2_resp.json()["parking_location"]["space_id"]
    assert space2_id != space1_id

    # 4. Third vehicle arrives -> Facility Near is full -> must spill over to Facility Shared!
    s3_resp = await client.post(
        "/api/v1/sessions",
        headers=h_admin,
        json={
            "business_id": biz_a,
            "customer_phone": "+919888000003",
            "registration_number": "MH12ZZ4444",
            "vehicle_model": "Hyundai Creta",
            "vehicle_size": "STANDARD",
        },
    )
    assert s3_resp.status_code == 201
    s3_id = s3_resp.json()["session_id"]
    col3_resp = await client.post(
        f"/api/v1/sessions/{s3_id}/collect",
        json={"fuel_level_pct": 80},
        headers=h_v1,
    )
    assert col3_resp.status_code == 200
    assert col3_resp.json()["parking_location"]["facility_id"] == test_env["fac_shared_id"]

    # 5. Valet 1 confirms parked for s1 & s3 -> active-transit GPS turns OFF automatically!
    p1 = await client.post(f"/api/v1/sessions/{s1_id}/confirm-parked", json={}, headers=h_v1)
    assert p1.status_code == 200
    assert p1.json()["session_status"] == "PARKED"
    p3 = await client.post(f"/api/v1/sessions/{s3_id}/confirm-parked", json={}, headers=h_v1)
    assert p3.status_code == 200

    gps_paused = await client.post(
        "/api/v1/valets/me/location",
        json={"latitude": 28.5365, "longitude": 77.2115},
        headers=h_v1,
    )
    assert gps_paused.status_code == 200
    assert gps_paused.json()["accepted"] is False

    # 6. Customer requests retrieval for s1 anytime -> retrieval assigned
    guest = {"Authorization": f"Bearer {s1['customer_token']}"}
    ret_resp = await client.post(f"/api/v1/sessions/{s1_id}/request-retrieval", headers=guest)
    assert ret_resp.status_code == 200
    ret_data = ret_resp.json()
    assert ret_data["session_status"] == "RETRIEVAL_ASSIGNED"
    assigned_ret_valet_id = ret_data["assigned_valet"]["valet_id"]

    ret_headers = h_v1 if assigned_ret_valet_id == test_env["v1_id"] else h_v2
    for stage in ("RETRIEVING", "ON_THE_WAY", "READY_FOR_PICKUP"):
        prog = await client.post(
            f"/api/v1/sessions/{s1_id}/retrieval-progress",
            json={"stage": stage},
            headers=ret_headers,
        )
        assert prog.status_code == 200, prog.text

    code = await client.get("/api/customer/ticket/handover-code", headers=guest)
    assert code.status_code == 200
    otp = code.json()["otp"]
    # Raw OTPs must not be persisted in notifications.
    async with SessionMaker() as db:
        notif = (
            await db.execute(
                select(NotificationLog).where(
                    NotificationLog.session_id == s1_id,
                    NotificationLog.template_name == "HANDOVER_OTP",
                )
            )
        ).scalar_one()
        assert "otp" not in notif.payload

        outbox_types = [
            ev.event_type
            for ev in (await db.execute(select(OutboxEvent).where(OutboxEvent.aggregate_id == s1_id))).scalars().all()
        ]
        assert "vehicle.requested" in outbox_types
        assert "vehicle.parked" in outbox_types
        assert "retrieval.requested" in outbox_types
        assert "vehicle.ready" in outbox_types

    # 7. Valet verifies OTP -> COMPLETED + space1 released
    handover = await client.post(
        f"/api/v1/sessions/{s1_id}/verify-handover",
        json={"otp": otp},
        headers=ret_headers,
    )
    assert handover.status_code == 200
    assert handover.json()["session_status"] == "COMPLETED"

    # Admin live summary reflects 1 parked (s3), 1 parking_assigned (s2)
    summary = await client.get("/api/v1/analytics/live-summary", headers=h_admin)
    assert summary.status_code == 200
    assert summary.json()["vehicles_parked"] == 1

    # 8. Test Valet Assignment Rejection & Re-dispatch + Slot Override on s3
    # First check s2's valet assignment or create s4 to test rejection -> reassignment
    s4_resp = await client.post(
        "/api/v1/sessions",
        headers=h_admin,
        json={
            "business_id": biz_a,
            "customer_phone": "+919888000004",
            "registration_number": "CH01AB7777",
            "vehicle_model": "Hyundai i20",
            "vehicle_size": "COMPACT",
        },
    )
    assert s4_resp.status_code == 201
    s4_v_id = s4_resp.json()["assigned_valet"]["valet_id"]
    rej_headers = h_v1 if s4_v_id == test_env["v1_id"] else h_v2
    assigns = (await client.get("/api/v1/valets/me/assignments", headers=rej_headers)).json()
    s4_assign_id = next(a["assignment_id"] for a in assigns if a["session_id"] == s4_resp.json()["session_id"])

    rej = await client.post(
        f"/api/v1/valets/assignments/{s4_assign_id}/respond",
        json={"accept": False, "rejection_reason": "Handling key issue"},
        headers=rej_headers,
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "REJECTED"
    assert rej.json()["reassigned_valet_id"] is not None
    assert rej.json()["reassigned_valet_id"] != s4_v_id
