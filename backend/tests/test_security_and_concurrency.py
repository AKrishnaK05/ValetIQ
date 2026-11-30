"""Security, Upload Sanitization, and Concurrent Slot-Locking Stress Tests."""

from __future__ import annotations

import asyncio
from io import BytesIO
from PIL import Image
import pytest
from .conftest import login_as


@pytest.mark.anyio
async def test_security_upload_validation_and_token_tampering(test_env):
    client = test_env["client"]
    biz_a = test_env["biz_a_id"]
    admin = {"Authorization": f"Bearer {await login_as(client, 'admina@valetiq.com', 'Admin@123')}"}

    # 1. Unauthenticated access rejected
    unauth = await client.get("/api/v1/sessions")
    assert unauth.status_code == 401

    # 2. Tampered JWT rejected
    tampered = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"})
    assert tampered.status_code == 401

    # 3. Create session -> test invalid MIME photo upload blocked (400) & valid PNG allowed (200)
    s = await client.post(
        "/api/v1/sessions",
        headers=admin,
        json={
            "business_id": biz_a,
            "customer_phone": "+919555000001",
            "registration_number": "PB08SEC1",
            "vehicle_model": "Honda City",
            "vehicle_size": "STANDARD",
        },
    )
    assert s.status_code == 201
    s_id = s.json()["session_id"]

    valet_token = await login_as(client, "valet1@valetiq.com", "Valet@123")
    h_v = {"Authorization": f"Bearer {valet_token}"}

    bad_file = await client.post(
        f"/api/v1/sessions/{s_id}/photos",
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
        headers=h_v,
    )
    assert bad_file.status_code == 400

    image = BytesIO()
    Image.new("RGB", (2, 2)).save(image, format="PNG")
    good_file = await client.post(
        f"/api/v1/sessions/{s_id}/photos",
        files={"file": ("front.png", image.getvalue(), "image/png")},
        headers=h_v,
    )
    assert good_file.status_code == 200
    assert good_file.json()["photo_url"].endswith(".png")

    # 4. Valet cannot invoke Admin PIN emergency handover (403 RBAC)
    forbid = await client.post(
        f"/api/v1/sessions/{s_id}/admin-override-handover",
        json={"admin_pin": "4321", "override_reason": "Unauthorized attempt"},
        headers=h_v,
    )
    assert forbid.status_code == 403


@pytest.mark.anyio
async def test_concurrent_slot_allocation_zero_double_booking(test_env):
    """
    test_env has 5 total spaces across Facility Near (2) and Facility Shared (3).
    Create 8 vehicles and fire concurrent `collect` calls; verify <=5 succeed,
    zero duplicate space_ids are assigned, and overflow fails cleanly with 409.
    """
    client = test_env["client"]
    biz_a = test_env["biz_a_id"]
    admin = {"Authorization": f"Bearer {await login_as(client, 'admina@valetiq.com', 'Admin@123')}"}
    valet_token = await login_as(client, "valet1@valetiq.com", "Valet@123")
    h_v = {"Authorization": f"Bearer {valet_token}"}

    other = {"Authorization": f"Bearer {await login_as(client, 'valet2@valetiq.com', 'Valet@123')}"}
    sessions = []
    for i in range(8):
        resp = await client.post(
            "/api/v1/sessions",
            headers=admin,
            json={
                "business_id": biz_a,
                "customer_phone": f"+91944400000{i}",
                "registration_number": f"DL01CON{i}",
                "vehicle_model": "Maruti Swift",
                "vehicle_size": "COMPACT",
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assigned = data["assigned_valet"]
        chosen = other if assigned and assigned["valet_id"] == test_env["v2_id"] else h_v
        sessions.append((data["session_id"], chosen))

    # Fire 8 concurrent collection+allocation calls
    results = await asyncio.gather(
        *[
            client.post(f"/api/v1/sessions/{sid}/collect", json={"fuel_level_pct": 60}, headers=headers)
            for sid, headers in sessions
        ]
    )

    ok_spaces = [r.json()["parking_location"]["space_id"] for r in results if r.status_code == 200]
    conflicts = [r for r in results if r.status_code == 409]

    assert len(ok_spaces) == 5
    assert len(conflicts) == 3
    # Strict mutual exclusion invariant: zero duplicate space_ids
    assert len(set(ok_spaces)) == len(ok_spaces)
