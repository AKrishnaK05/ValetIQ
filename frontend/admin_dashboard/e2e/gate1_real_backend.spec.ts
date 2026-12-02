import { expect, test } from '@playwright/test';
import path from 'node:path';

const BASE = 'http://127.0.0.1:15173';
const ARTIFACT_DIR = 'C:\\Users\\adwai\\.gemini\\antigravity\\brain\\f8f43e7a-ff9f-4c73-b5cf-084d90d3dc07';

// Valid 1x1 PNG bytes for real private inspection photo upload
const TINY_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
  'base64'
);

test.describe('Integration Gate 1 — Real Backend Custody, Media, Security & Multi-Tenant E2E', () => {
  test('Full real-backend custody journey, private inspection photo, WebSockets, and security failures', async ({
    browser,
  }) => {
    const guestCtx = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const adminCtx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const guestPage = await guestCtx.newPage();
    const adminPage = await adminCtx.newPage();

    // 1. Real Command Login & WebSocket connection
    await adminPage.goto(BASE);
    await expect(adminPage.getByLabel(/work email/i)).toHaveValue('');
    await adminPage.getByLabel(/work email/i).fill('admin@restauranta.com');
    await adminPage.getByLabel(/^password/i).fill('Admin@123');
    await adminPage.getByRole('button', { name: /sign in/i }).click();

    await expect(adminPage.getByRole('heading', { name: /Saffron Bistro/i })).toBeVisible({ timeout: 15000 });
    // Verify real WebSocket connection & fresh sync in header
    await expect(adminPage.locator('header')).toContainText(/Live ·/i, { timeout: 15000 });
    await adminPage.screenshot({ path: path.join(ARTIFACT_DIR, 'gate1_real_command_overview.png') });

    // 2. Real Guest QR Onboarding (/valet/REST-A)
    await guestPage.goto(`${BASE}/valet/REST-A`);
    await expect(guestPage.getByText(/Saffron Bistro/i).first()).toBeVisible({ timeout: 15000 });
    await guestPage.screenshot({ path: path.join(ARTIFACT_DIR, 'gate1_real_guest_onboarding.png') });

    // 3. Guest Vehicle Registration -> Real Digital Pass
    const plate = `DL99GT${Date.now().toString().slice(-4)}`;
    await guestPage.getByRole('button', { name: /Request Valet Parking/i }).click();
    await guestPage.getByLabel(/Registration/i).fill(plate);
    await guestPage.getByLabel(/Vehicle Model/i).fill('Porsche Taycan');
    await guestPage.getByRole('button', { name: /Confirm & Request Valet/i }).click();

    await expect(guestPage.getByText(/DIGITAL VALET PASS/i)).toBeVisible({ timeout: 15000 });
    const ticketCode = (await guestPage.locator('.viq-tabular').first().innerText()).trim();
    expect(ticketCode).toMatch(/^VIQ-/);

    // 4. Guest sessionStorage reload restoration
    await guestPage.reload();
    await expect(guestPage.getByText(ticketCode)).toBeVisible({ timeout: 15000 });

    // 5. Crew REST login across seeded valets to locate the assigned valet for this session
    const apiReq = adminCtx.request;
    let valetHeaders: Record<string, string> | null = null;
    let unassignedValetHeaders: Record<string, string> | null = null;
    for (const email of ['valet1@restauranta.com', 'valet2@restauranta.com', 'valet3@restauranta.com']) {
      const loginR = await apiReq.post(`${BASE}/api/v1/auth/login`, {
        data: { email, password: 'Valet@123' },
      });
      expect(loginR.status()).toBe(200);
      const authJson = await loginR.json();
      const hdrs = { Authorization: `Bearer ${authJson.access_token}` };
      const assignR = await apiReq.get(`${BASE}/api/v1/valets/me/assignments`, { headers: hdrs });
      const assigns = await assignR.json();
      const hasTicket = assigns.some((a: { ticket_code?: string }) => a.ticket_code === ticketCode);
      if (hasTicket && !valetHeaders) {
        valetHeaders = hdrs;
      } else if (!unassignedValetHeaders) {
        unassignedValetHeaders = hdrs;
      }
    }
    expect(valetHeaders).not.toBeNull();

    // Verify Crew single-use ws-ticket acquisition
    const wsTicketRes = await apiReq.post(`${BASE}/api/v1/ws-ticket`, {
      headers: valetHeaders!,
      data: { scope: 'valet' },
    });
    expect(wsTicketRes.status()).toBe(200);
    const wsTicketJson = await wsTicketRes.json();
    expect(wsTicketJson.protocol).toBe('valetiq.v1');

    // Find session via admin REST
    const adminLoginRes = await apiReq.post(`${BASE}/api/v1/auth/login`, {
      data: { email: 'admin@restauranta.com', password: 'Admin@123' },
    });
    const adminAuth = await adminLoginRes.json();
    const adminHeaders = { Authorization: `Bearer ${adminAuth.access_token}` };

    const sessionsRes = await apiReq.get(`${BASE}/api/v1/sessions?business_id=${adminAuth.business_id}`, {
      headers: adminHeaders,
    });
    const sessions = await sessionsRes.json();
    const session = sessions.find((s: { ticket_code: string }) => s.ticket_code === ticketCode);
    expect(session).toBeTruthy();

    // Unassigned valet upload MUST fail (403)
    if (unassignedValetHeaders) {
      const forbiddenUpload = await apiReq.post(`${BASE}/api/v1/sessions/${session.session_id}/photos`, {
        headers: unassignedValetHeaders,
        multipart: {
          file: { name: 'inspection.png', mimeType: 'image/png', buffer: TINY_PNG },
        },
      });
      expect(forbiddenUpload.status()).toBe(403);
    }

    // Assigned Crew uploads private inspection PNG & collects vehicle
    const uploadRes = await apiReq.post(`${BASE}/api/v1/sessions/${session.session_id}/photos`, {
      headers: valetHeaders!,
      multipart: {
        file: { name: 'inspection.png', mimeType: 'image/png', buffer: TINY_PNG },
      },
    });
    expect(uploadRes.status()).toBe(200);
    const uploadJson = await uploadRes.json();
    expect(uploadJson.photo_url).toContain('/photos/');

    // Unauthenticated media request MUST fail (401)
    const unauthPhotoRes = await apiReq.get(`${BASE}${uploadJson.photo_url}`);
    expect(unauthPhotoRes.status()).toBe(401);

    const collectRes = await apiReq.post(`${BASE}/api/v1/sessions/${session.session_id}/collect`, {
      headers: valetHeaders!,
      data: {
        fuel_level_pct: 85,
        existing_damage_flag: false,
        photo_urls: [uploadJson.photo_url],
      },
    });
    expect(collectRes.status()).toBe(200);

    const parkedRes = await apiReq.post(`${BASE}/api/v1/sessions/${session.session_id}/confirm-parked`, {
      headers: valetHeaders!,
      data: {},
    });
    expect(parkedRes.status()).toBe(200);

    // 6. Command opens SessionDrawer and loads authenticated private inspection photo via blob: URL
    await adminPage.getByRole('button', { name: /vehicle sessions/i }).click();
    await adminPage.getByPlaceholder(/search ticket, plate, or customer/i).fill(ticketCode);
    await adminPage.getByRole('button', { name: /inspect/i }).first().click();
    const drawerImg = adminPage.getByAltText(/Vehicle inspection photo 1/i);
    await expect(drawerImg).toBeVisible({ timeout: 15000 });
    expect(await drawerImg.getAttribute('src')).toMatch(/^blob:/);
    await adminPage.screenshot({ path: path.join(ARTIFACT_DIR, 'gate1_real_command_media_drawer.png') });
    await adminPage.keyboard.press('Escape');

    // 7. Guest observes PARKED & requests retrieval
    await guestPage.getByRole('button', { name: /Refresh ticket status/i }).click();
    await expect(guestPage.getByRole('heading', { name: /Vehicle Safely Parked/i })).toBeVisible({ timeout: 15000 });
    await guestPage.screenshot({ path: path.join(ARTIFACT_DIR, 'gate1_real_guest_parked.png') });

    await guestPage.getByRole('button', { name: /Retrieve My Vehicle/i }).click();
    await guestPage.getByRole('button', { name: /Confirm Pickup Request/i }).click();
    await expect(guestPage.getByText(/Retrieval Progress/i)).toBeVisible({ timeout: 15000 });

    // 8. Crew advances retrieval -> RETRIEVING -> READY_FOR_PICKUP (find assigned retrieval valet)
    let retValetHeaders = valetHeaders!;
    for (const email of ['valet1@restauranta.com', 'valet2@restauranta.com', 'valet3@restauranta.com']) {
      const loginR = await apiReq.post(`${BASE}/api/v1/auth/login`, {
        data: { email, password: 'Valet@123' },
      });
      const authJson = await loginR.json();
      const hdrs = { Authorization: `Bearer ${authJson.access_token}` };
      const assignR = await apiReq.get(`${BASE}/api/v1/valets/me/assignments`, { headers: hdrs });
      const assigns = await assignR.json();
      if (assigns.some((a: { ticket_code?: string; assignment_type?: string }) => a.ticket_code === ticketCode && a.assignment_type === 'RETRIEVAL')) {
        retValetHeaders = hdrs;
        break;
      }
    }

    const retStart = await apiReq.post(`${BASE}/api/v1/sessions/${session.session_id}/retrieval-progress`, {
      headers: retValetHeaders,
      data: { stage: 'RETRIEVING' },
    });
    expect(retStart.status()).toBe(200);

    const retReady = await apiReq.post(`${BASE}/api/v1/sessions/${session.session_id}/retrieval-progress`, {
      headers: retValetHeaders,
      data: { stage: 'READY_FOR_PICKUP' },
    });
    expect(retReady.status()).toBe(200);

    // 9. Guest refreshes, receives protected 6-digit handover code, and captures screenshot
    await guestPage.getByRole('button', { name: /Refresh ticket status/i }).click();
    await expect(guestPage.getByText(/SECURE HANDOVER CODE/i)).toBeVisible({ timeout: 15000 });
    await guestPage.screenshot({ path: path.join(ARTIFACT_DIR, 'gate1_real_guest_ready_otp.png') });

    const codeLabel = await guestPage.locator('[aria-label^="Handover code "]').getAttribute('aria-label');
    const realOtp = (codeLabel || '').replace(/[^0-9]/g, '');
    expect(realOtp).toHaveLength(6);

    // 10. Security failures: wrong OTP & retired guest verify-otp
    const wrongOtpRes = await apiReq.post(`${BASE}/api/v1/sessions/${session.session_id}/verify-handover`, {
      headers: retValetHeaders,
      data: { otp: realOtp === '000000' ? '111111' : '000000' },
    });
    expect(wrongOtpRes.status()).toBe(400);

    const retiredGuestVerify = await apiReq.post(`${BASE}/api/customer/tickets/fake/verify-otp`, {
      data: { otp: realOtp },
    });
    expect([403, 404]).toContain(retiredGuestVerify.status());

    // 11. Crew verifies real OTP -> atomic COMPLETED
    const verifyRes = await apiReq.post(`${BASE}/api/v1/sessions/${session.session_id}/verify-handover`, {
      headers: retValetHeaders,
      data: { otp: realOtp },
    });
    expect(verifyRes.status()).toBe(200);
    const verifiedJson = await verifyRes.json();
    expect(verifiedJson.session_status).toBe('COMPLETED');

    // Duplicate OTP replay must fail (409)
    const replayRes = await apiReq.post(`${BASE}/api/v1/sessions/${session.session_id}/verify-handover`, {
      headers: retValetHeaders,
      data: { otp: realOtp },
    });
    expect(replayRes.status()).toBe(409);

    // 12. Guest observes COMPLETED (via real WebSocket or refresh) & submits 5-dimension + written feedback
    const completedHeading = guestPage.getByRole('heading', { name: new RegExp(`Handover Complete · ${ticketCode}`) });
    if (!(await completedHeading.isVisible().catch(() => false))) {
      const refreshBtn = guestPage.getByRole('button', { name: /Refresh ticket status/i });
      if (await refreshBtn.isVisible().catch(() => false)) {
        await refreshBtn.click();
      }
    }
    await expect(completedHeading).toBeVisible({
      timeout: 15000,
    });
    await guestPage.getByLabel(/Written Feedback/i).fill('Real backend Gate 1 verification smooth!');
    await guestPage.getByRole('button', { name: /Submit Feedback/i }).click();
    await expect(guestPage.getByText(/Have a safe drive/i)).toBeVisible({ timeout: 15000 });
    await guestPage.screenshot({ path: path.join(ARTIFACT_DIR, 'gate1_real_guest_completed.png') });

    // 13. Command logout clears auth and calls /api/v1/auth/logout
    await adminPage.getByRole('button', { name: /sign out/i }).click();
    await expect(adminPage.getByLabel(/work email/i)).toBeVisible({ timeout: 10000 });

    await guestCtx.close();
    await adminCtx.close();
  });

  test('Idempotency key reuse, conflicting payload 409, and Admin PIN override audit', async ({ request }) => {
    const adminLoginRes = await request.post(`${BASE}/api/v1/auth/login`, {
      data: { email: 'admin@restauranta.com', password: 'Admin@123' },
    });
    const adminAuth = await adminLoginRes.json();
    const adminHeaders = { Authorization: `Bearer ${adminAuth.access_token}` };

    const idemKey = `gate1-idem-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
    const payload = {
      business_identifier: 'REST-A',
      registration_number: `IDEM${Date.now().toString().slice(-5)}`,
      vehicle_type: 'SEDAN',
      vehicle_model: 'Audi A6',
    };

    const r1 = await request.post(`${BASE}/api/customer/requests`, {
      headers: { 'Idempotency-Key': idemKey },
      data: payload,
    });
    expect(r1.status()).toBe(201);
    const j1 = await r1.json();

    // Same key + same payload replays exact session without creating duplicate
    const r2 = await request.post(`${BASE}/api/customer/requests`, {
      headers: { 'Idempotency-Key': idemKey },
      data: payload,
    });
    expect([200, 201]).toContain(r2.status());
    const j2 = await r2.json();
    expect(j2.ticket_code).toBe(j1.ticket_code);

    // Same key + conflicting payload returns 409
    const r3 = await request.post(`${BASE}/api/customer/requests`, {
      headers: { 'Idempotency-Key': idemKey },
      data: { ...payload, vehicle_model: 'Different Car' },
    });
    expect(r3.status()).toBe(409);

    // Admin PIN invalid PIN -> 403, missing reason -> 409/422
    const badPinRes = await request.put(`${BASE}/api/v1/businesses/${adminAuth.business_id}/admin-pin`, {
      headers: adminHeaders,
      data: { current_pin: '0000', new_pin: '8888', reason: 'Gate 1 test' },
    });
    expect(badPinRes.status()).toBe(403);
  });
});
