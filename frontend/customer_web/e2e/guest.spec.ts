import { expect, test, type Page } from '@playwright/test';
import path from 'node:path';

const ARTIFACT_DIR = 'C:\\Users\\adwai\\.gemini\\antigravity\\brain\\f8f43e7a-ff9f-4c73-b5cf-084d90d3dc07';

const BUSINESS = {
  business_id: 'venue-a',
  business_code: 'OGH-01',
  business_name: 'Oberoi Grand Concierge',
  business_type: 'HOTEL',
  address: '15 Jawaharlal Nehru Rd',
  pricing_configuration: { mode: 'COMPLIMENTARY', flat_fee: 0 },
  qr_active: true,
};

function makeTicket(overrides: Partial<Record<string, unknown>> = {}) {
  return {
    customer_token: 'synthetic-guest-bearer',
    ticket_code: 'VIQ-4821',
    session_status: 'COLLECTION_ASSIGNED',
    retrieval_on_the_way: false,
    request_channel: 'QR_WEB',
    business: {
      business_name: BUSINESS.business_name,
      business_type: BUSINESS.business_type,
      address: BUSINESS.address,
    },
    vehicle: {
      registration_number: 'DL01AB1234',
      vehicle_model: 'Porsche Taycan',
      vehicle_type: 'SEDAN',
      vehicle_color: 'Jet Black',
      vehicle_size: 'STANDARD',
    },
    customer_name: 'Aarav Mehta',
    estimated_retrieval_eta_sec: null,
    timestamps: {
      request_timestamp: new Date(Date.now() - 120_000).toISOString(),
      collection_timestamp: null,
      parking_timestamp: null,
      retrieval_request_timestamp: null,
      retrieval_start_timestamp: null,
      vehicle_ready_timestamp: null,
      handover_timestamp: null,
    },
    handover_verification: {
      otp_required: true,
      otp_expires_at: new Date(Date.now() + 300_000).toISOString(),
      otp_attempts_remaining: 5,
      otp_locked: false,
    },
    review_submitted: false,
    ...overrides,
  };
}

async function setupGuestMocks(
  page: Page,
  state: {
    ticket: ReturnType<typeof makeTicket>;
    otp: string;
    otpExpired?: boolean;
    failTicketFetch?: boolean;
  }
) {
  await page.route('**/api/customer/**', async (route) => {
    const url = new URL(route.request().url());
    const p = url.pathname;

    if (p.includes('/business/')) {
      return route.fulfill({ json: BUSINESS });
    }
    if (p.endsWith('/requests')) {
      return route.fulfill({ status: 201, json: state.ticket });
    }
    if (p.endsWith('/ticket/notifications')) {
      return route.fulfill({
        json: [
          {
            notification_id: 'n-1',
            template: 'VALET_DISPATCHED',
            sent_at: new Date().toISOString(),
          },
        ],
      });
    }
    if (p.endsWith('/ticket/retrieve')) {
      state.ticket = makeTicket({
        session_status: 'RETRIEVING',
        retrieval_on_the_way: true,
        estimated_retrieval_eta_sec: 180,
        timestamps: {
          ...state.ticket.timestamps,
          retrieval_request_timestamp: new Date(Date.now() - 60_000).toISOString(),
        },
      });
      return route.fulfill({ json: state.ticket });
    }
    if (p.endsWith('/ticket/handover-code')) {
      if (state.otpExpired) {
        return route.fulfill({
          json: {
            otp: state.otp,
            expires_at: new Date(Date.now() - 60_000).toISOString(),
          },
        });
      }
      return route.fulfill({
        json: {
          otp: state.otp,
          expires_at: new Date(Date.now() + 300_000).toISOString(),
        },
      });
    }
    if (p.endsWith('/ticket/review')) {
      state.ticket = makeTicket({ session_status: 'COMPLETED', review_submitted: true });
      return route.fulfill({
        status: 201,
        json: { review_id: 'rev-1', ticket_code: 'VIQ-4821', sentiment_label: 'POSITIVE' },
      });
    }
    if (p.endsWith('/ws-ticket')) {
      return route.fulfill({ status: 503, json: { detail: 'WS offline in test' } });
    }
    if (p.endsWith('/ticket') || p.endsWith('/ticket/status')) {
      if (state.failTicketFetch) {
        return route.fulfill({ status: 503, json: { detail: 'Service unavailable' } });
      }
      return route.fulfill({ json: state.ticket });
    }
    return route.fulfill({ json: {} });
  });
}

test.describe('ValetIQ Guest Mobile Concierge E2E', () => {
  test('Full concierge lifecycle, feedback draft preservation, OTP states, themes, and screenshots', async ({
    page,
  }) => {
    const state = {
      ticket: makeTicket(),
      otp: '482915',
      otpExpired: false,
      failTicketFetch: false,
    };
    await setupGuestMocks(page, state);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/valet/OGH-01');

    // 1. QR Onboarding
    await expect(page.getByText('Oberoi Grand Concierge')).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase3_guest_01_onboarding.png') });

    // 2. Vehicle registration validation + draft preservation
    await page.getByRole('button', { name: /Request Valet Parking/i }).click();
    await page.getByLabel(/Registration/i).fill('DL01AB1234');
    await page.getByRole('button', { name: /Confirm & Request Valet/i }).click();
    await expect(page.getByRole('alert')).toContainText(/vehicle make and model/i);
    await expect(page.getByLabel(/Registration/i)).toHaveValue('DL01AB1234');
    await page.getByLabel(/Vehicle Model/i).fill('Porsche Taycan');
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase3_guest_02_registration.png') });

    // 3. Submit ticket -> Digital Valet Pass
    await page.getByRole('button', { name: /Confirm & Request Valet/i }).click();
    await expect(page.getByText('VIQ-4821')).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase3_guest_03_pass.png') });

    // 4. Safely Parked — primary Retrieve action visible above the fold on 390x844
    state.ticket = makeTicket({ session_status: 'PARKED' });
    await page.getByRole('button', { name: /Refresh ticket status/i }).click();
    await expect(page.getByRole('heading', { name: /Vehicle Safely Parked/i })).toBeVisible();
    const retrieveBtn = page.getByRole('button', { name: /Retrieve My Vehicle/i });
    const retrieveBox = await retrieveBtn.boundingBox();
    expect(retrieveBox).not.toBeNull();
    expect(retrieveBox!.y + retrieveBox!.height).toBeLessThan(844);
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase3_1_parked.png') });

    // 5. Retrieval request (2-tap confirm) + Retrieval progress
    await retrieveBtn.click();
    await page.getByRole('button', { name: /Confirm Pickup Request/i }).click();
    await expect(page.getByText(/Est\. ~3 min/i)).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase3_1_retrieving.png') });

    // 6. Delayed retrieval + unavailable ETA
    state.ticket = makeTicket({
      session_status: 'RETRIEVING',
      estimated_retrieval_eta_sec: null,
      timestamps: {
        ...state.ticket.timestamps,
        retrieval_request_timestamp: new Date(Date.now() - 14 * 60_000).toISOString(),
      },
    });
    await page.getByRole('button', { name: /Refresh ticket status/i }).click();
    await expect(page.getByText(/ETA updating/i)).toBeVisible();
    await expect(page.getByText(/taking longer than usual/i)).toBeVisible();

    // 7. Vehicle Ready + Handover OTP prioritized above the fold (Charcoal + Porcelain)
    state.ticket = makeTicket({ session_status: 'READY_FOR_PICKUP' });
    await page.getByRole('button', { name: /Refresh ticket status/i }).click();
    const otpLocator = page.getByLabel(/Handover code 4 8 2 9 1 5/i);
    await expect(otpLocator).toBeVisible();
    const otpBox = await otpLocator.boundingBox();
    expect(otpBox).not.toBeNull();
    expect(otpBox!.y + otpBox!.height).toBeLessThan(844);
    await expect(page.getByRole('button', { name: /Notify me/i })).toHaveCount(0);
    await expect(page.getByRole('button', { name: /verify otp/i })).toHaveCount(0);
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase3_1_ready_otp.png') });

    // 8. Expired OTP state hides digits
    state.otpExpired = true;
    await page.getByRole('button', { name: /Refresh handover code/i }).click();
    await expect(page.getByText(/Handover Code Expired/i)).toBeVisible();
    await expect(otpLocator).toHaveCount(0);

    // 9. Offline / Weak-signal recovery (consolidated banner, no duplicate alert)
    state.failTicketFetch = true;
    await page.getByRole('button', { name: /Refresh ticket status/i }).click();
    await expect(page.getByText(/Weak signal/i)).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase3_1_offline.png') });

    // 10. Server-confirmed COMPLETED + 5-dimension feedback preserving written text
    state.failTicketFetch = false;
    state.ticket = makeTicket({ session_status: 'COMPLETED', review_submitted: false });
    await page.getByRole('button', { name: /Refresh ticket status/i }).click();
    const feedbackBox = page.getByLabel(/Written Feedback/i);
    await feedbackBox.fill('Prompt and courteous arrival');
    await page.getByRole('button', { name: 'Waiting Time 4 stars' }).click();
    await expect(feedbackBox).toHaveValue('Prompt and courteous arrival');
    await page.getByRole('button', { name: /Submit Feedback/i }).click();
    await expect(page.getByText(/Have a safe drive/i)).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase3_1_completed.png') });
  });

  test('Session restoration across reload and responsive viewports 320px to 1280px have zero horizontal overflow', async ({
    page,
  }) => {
    const state = { ticket: makeTicket({ session_status: 'PARKED' }), otp: '482915' };
    await setupGuestMocks(page, state);
    await page.addInitScript(() => {
      sessionStorage.setItem(
        'valetiq_guest_session_v1',
        JSON.stringify({ token: 'synthetic-guest-bearer', businessIdentifier: 'OGH-01' })
      );
    });

    for (const width of [320, 360, 390, 430, 768, 1280]) {
      await page.setViewportSize({ width, height: 844 });
      await page.goto('/valet/OGH-01');
      await expect(page.getByText('VIQ-4821')).toBeVisible();
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth
      );
      expect(overflow, `Horizontal overflow at ${width}px`).toBe(false);
    }
  });

  test('Long 16-char real backend ticket code fits cleanly at 320px, 360px, and 390px', async ({
    page,
  }) => {
    const longTicket = makeTicket({ ticket_code: 'VIQ-B8A930DB05F3B8C1', session_status: 'PARKED' });
    await setupGuestMocks(page, { ticket: longTicket, otp: '482915' });
    await page.addInitScript(() => {
      sessionStorage.setItem(
        'valetiq_guest_session_v1',
        JSON.stringify({ token: 'synthetic-guest-bearer', businessIdentifier: 'OGH-01' })
      );
    });

    for (const width of [320, 360, 390]) {
      await page.setViewportSize({ width, height: 844 });
      await page.goto('/valet/OGH-01');
      const codeEl = page.getByText('VIQ-B8A930DB05F3B8C1');
      await expect(codeEl).toBeVisible();
      const box = await codeEl.boundingBox();
      expect(box).not.toBeNull();
      expect(box!.x).toBeGreaterThanOrEqual(0);
      expect(box!.x + box!.width).toBeLessThanOrEqual(width);
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth
      );
      expect(overflow, `Overflow with long ticket at ${width}px`).toBe(false);
    }
  });
});
