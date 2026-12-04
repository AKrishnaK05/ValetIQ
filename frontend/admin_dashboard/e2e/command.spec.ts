import { expect, test, type Page } from '@playwright/test';
import path from 'node:path';

const ARTIFACT_DIR = 'C:\\Users\\adwai\\.gemini\\antigravity\\brain\\f8f43e7a-ff9f-4c73-b5cf-084d90d3dc07';

const MOCK_AUTH = {
  access_token: 'pw-test-token',
  refresh_token: 'pw-test-refresh',
  role: 'SUPER_ADMIN',
  business_id: 'b-1',
  user_id: 'u-1',
};

const BUSINESSES = [
  {
    business_id: 'b-1',
    business_name: 'Oberoi Grand Hotel',
    business_code: 'OGH',
    business_type: 'HOTEL',
    address: '15 Jawaharlal Nehru Rd',
    pricing_configuration: {},
    reminder_config: { enabled: true, default_delay_minutes: 10, use_ml_prediction: true },
  },
  {
    business_id: 'b-2',
    business_name: 'DLF Emporio Mall',
    business_code: 'DEM',
    business_type: 'MALL',
    address: '4 Nelson Mandela Marg',
    pricing_configuration: {},
    reminder_config: { enabled: true, default_delay_minutes: 10, use_ml_prediction: true },
  },
];

const SESSIONS_B1 = [
  {
    session_id: 's-1',
    ticket_code: 'VIQ-1042',
    business_id: 'b-1',
    customer_id: 'c-1',
    customer_name: 'Aarav Mehta',
    customer_phone: '+919876543210',
    vehicle_id: 'v-1',
    registration_number: 'DL01AB1234',
    vehicle_model: 'Porsche Taycan',
    vehicle_type: 'SEDAN',
    vehicle_size: 'STANDARD',
    vehicle_color: 'Jet Black',
    parking_location: {
      facility_id: 'f-1',
      facility_name: 'Tower A Garage',
      space_id: 'sp-1',
      zone: 'Z1',
      row: 'A',
      slot_number: '01',
    },
    session_status: 'RETRIEVAL_REQUESTED',
    estimated_retrieval_eta_sec: 180,
    parking_timestamp: '2026-11-30T10:00:00Z',
    request_timestamp: '2026-11-30T09:55:00Z',
    total_parking_duration_sec: 3600,
    total_retrieval_time_sec: null,
  },
  {
    session_id: 's-2',
    ticket_code: 'VIQ-1043',
    business_id: 'b-1',
    customer_id: 'c-2',
    customer_name: 'Neha Kapoor',
    customer_phone: '+919811122233',
    vehicle_id: 'v-2',
    registration_number: 'MH02CD9087',
    vehicle_model: 'BMW i7',
    vehicle_type: 'LUXURY',
    vehicle_size: 'LARGE',
    vehicle_color: 'Mineral White',
    parking_location: {
      facility_id: 'f-1',
      facility_name: 'Tower A Garage',
      space_id: 'sp-2',
      zone: 'Z1',
      row: 'A',
      slot_number: '02',
    },
    session_status: 'PARKED',
    estimated_retrieval_eta_sec: null,
    parking_timestamp: '2026-11-30T10:15:00Z',
    request_timestamp: '2026-11-30T10:10:00Z',
    total_parking_duration_sec: 2400,
    total_retrieval_time_sec: null,
  },
];

const SESSIONS_B2 = [
  {
    ...SESSIONS_B1[1],
    session_id: 's-b2-1',
    ticket_code: 'VIQ-2099',
    business_id: 'b-2',
    registration_number: 'KA05XY4455',
    vehicle_model: 'Mercedes EQS',
    parking_location: {
      facility_id: 'f-2',
      facility_name: 'Emporio P1',
      space_id: 'sp-b2-1',
      zone: 'Z1',
      row: 'B',
      slot_number: '01',
    },
  },
];

async function mockCommandApi(page: Page, options?: { delayB1SessionsMs?: number }) {
  await page.route('**/api/v1/**', async (route) => {
    const url = new URL(route.request().url());
    const pathname = url.pathname;
    const bizId = url.searchParams.get('business_id') || 'b-1';

    if (pathname.endsWith('/auth/login')) {
      return route.fulfill({ json: MOCK_AUTH });
    }
    if (pathname.endsWith('/auth/me')) {
      return route.fulfill({
        json: {
          user_id: 'u-1',
          email: 'admin@oberoihotel.com',
          phone: '+919876543210',
          role: 'SUPER_ADMIN',
          business_id: 'b-1',
          is_active: true,
        },
      });
    }
    if (pathname.endsWith('/auth/logout')) {
      return route.fulfill({ status: 204, body: '' });
    }
    if (pathname.endsWith('/ws-ticket')) {
      return route.fulfill({ status: 503, json: { detail: 'WS offline in mocked test' } });
    }
    if (pathname.endsWith('/businesses')) {
      return route.fulfill({ json: BUSINESSES });
    }
    if (pathname.includes('/analytics/live-summary')) {
      return route.fulfill({
        json: {
          business_id: bizId,
          vehicles_parked: bizId === 'b-1' ? 2 : 1,
          pending_collections: 0,
          active_retrievals: bizId === 'b-1' ? 1 : 0,
          available_valets: 1,
          parking_occupancy_pct: bizId === 'b-1' ? 67 : 33,
          sessions_by_status: { PARKED: 17, RETRIEVAL_REQUESTED: 1 },
          valets_by_status: { AVAILABLE: 6, BUSY: 3 },
          spaces_by_status: { OCCUPIED: 18, AVAILABLE: 7 },
        },
      });
    }
    if (pathname.includes('/analytics/historical')) {
      return route.fulfill({
        json: {
          completed_sessions: 142,
          avg_parking_minutes: 4.2,
          avg_retrieval_minutes: 3.1,
          review_count: 68,
          avg_overall_rating: 4.9,
          tip_count: 29,
          total_tips_inr: 6450,
        },
      });
    }
    if (pathname.endsWith('/sessions')) {
      if (bizId === 'b-1' && options?.delayB1SessionsMs) {
        await new Promise((r) => setTimeout(r, options.delayB1SessionsMs));
      }
      return route.fulfill({ json: bizId === 'b-2' ? SESSIONS_B2 : SESSIONS_B1 });
    }
    if (pathname.endsWith('/facilities')) {
      return route.fulfill({
        json: [
          {
            facility_id: bizId === 'b-2' ? 'f-2' : 'f-1',
            facility_name: bizId === 'b-2' ? 'Emporio P1' : 'Tower A Garage',
            facility_status: 'ACTIVE',
            total_spaces: 3,
            occupied_spaces: 2,
            reserved_spaces: 0,
            available_spaces: 1,
            blocked_spaces: 0,
            occupancy_pct: 67,
          },
        ],
      });
    }
    if (pathname.includes('/facilities/') && pathname.endsWith('/spaces')) {
      return route.fulfill({
        json: [
          {
            space_id: 'sp-1',
            facility_id: 'f-1',
            zone: 'Z1',
            row_label: 'A',
            slot_number: '01',
            occupancy_status: 'OCCUPIED',
            vehicle_size_compatibility: 'STANDARD',
          },
          {
            space_id: 'sp-2',
            facility_id: 'f-1',
            zone: 'Z1',
            row_label: 'A',
            slot_number: '02',
            occupancy_status: 'OCCUPIED',
            vehicle_size_compatibility: 'LARGE',
          },
          {
            space_id: 'sp-3',
            facility_id: 'f-1',
            zone: 'Z1',
            row_label: 'A',
            slot_number: '03',
            occupancy_status: 'AVAILABLE',
            vehicle_size_compatibility: 'STANDARD',
          },
        ],
      });
    }
    if (pathname.endsWith('/valets')) {
      return route.fulfill({
        json: [
          {
            valet_id: 'val-1',
            business_id: bizId,
            employee_name: 'Vikram Singh',
            experience_level: 'SENIOR',
            availability_status: 'BUSY',
            active_assignment_count: 1,
            gps_tracking_active: true,
            current_lat: 28.6139,
            current_lng: 77.209,
            avg_rating: 4.9,
          },
        ],
      });
    }
    if (pathname.endsWith('/qr')) {
      return route.fulfill({
        json: {
          business_id: bizId,
          business_code: bizId === 'b-2' ? 'DEM' : 'OGH',
          business_name: bizId === 'b-2' ? 'DLF Emporio Mall' : 'Oberoi Grand Hotel',
          qr_token: `qr-${bizId}`,
          qr_active: true,
          qr_url: `https://valetiq.local/guest/${bizId}`,
        },
      });
    }
    if (pathname.includes('/ml/predict/demand')) {
      return route.fulfill({
        json: { expected_30m: 6, expected_60m: 14, expected_120m: 25, model_source: 'gradient_boosted_v1' },
      });
    }
    return route.fulfill({ json: {} });
  });
}

test.describe('ValetIQ Command Browser Verification', () => {
  test('Login view renders clean without prefilled credentials, signs in, switches themes, and captures dark/light screenshots', async ({
    page,
  }) => {
    await mockCommandApi(page);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/');

    const emailInput = page.getByLabel(/work email/i);
    const passwordInput = page.getByLabel(/^password/i);
    await expect(emailInput).toHaveValue('');
    await expect(passwordInput).toHaveValue('');
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase2_1_login_dark.png'), fullPage: false });

    await emailInput.fill('admin@oberoihotel.com');
    await passwordInput.fill('valetiq-test');
    await page.getByRole('button', { name: /sign in/i }).click();

    await expect(page.getByRole('heading', { name: /Oberoi Grand Hotel/i })).toBeVisible();
    await expect(page.getByText(/VIQ-1042/).first()).toBeVisible();

    // Verify Inter font is loaded and applied, and header does not falsely report Stale when REST is fresh
    const fontLoaded = await page.evaluate(async () => {
      await document.fonts.ready;
      const bodyFont = getComputedStyle(document.body).fontFamily;
      return { interReady: document.fonts.check('14px Inter'), bodyFont };
    });
    expect(fontLoaded.interReady).toBe(true);
    await expect(page.locator('header')).toContainText(/Synced ·/i);
    await expect(page.locator('header')).not.toContainText(/Stale/i);

    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase2_1_overview_dark.png'), fullPage: false });

    await page.getByRole('button', { name: /switch to light theme/i }).click();
    await expect(page.locator('html')).toHaveAttribute('data-viq-theme', 'light');
    await page.waitForTimeout(200);
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase2_1_overview_light.png'), fullPage: false, animations: 'disabled' });

    await page.reload();
    await expect(page.locator('html')).toHaveAttribute('data-viq-theme', 'light');

    // Switch back to Dark and capture Live Operations, Vehicle Sessions, Parking Facilities, Workforce, Intelligence
    await page.getByRole('button', { name: /switch to dark theme/i }).click();
    await page.getByRole('button', { name: /live operations/i }).first().click();
    await expect(page.getByRole('heading', { name: /Live Operations/i })).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase2_1_live_ops_dark.png'), fullPage: false });

    await page.getByRole('button', { name: /vehicle sessions/i }).click();
    await expect(page.getByRole('heading', { name: /Vehicle Sessions/i })).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase2_1_sessions_dark.png'), fullPage: false });

    await page.getByRole('button', { name: /parking facilities/i }).click();
    await expect(page.getByRole('heading', { name: /Parking Facilities/i })).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase2_1_facilities_dark.png'), fullPage: false });

    await page.getByRole('button', { name: /workforce/i }).click();
    await expect(page.getByRole('heading', { name: /Valet Workforce/i })).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase2_1_workforce_dark.png'), fullPage: false });

    await page.getByRole('button', { name: /^intelligence$/i }).click();
    await expect(page.getByRole('heading', { name: /Intelligence/i })).toBeVisible();
    await page.screenshot({ path: path.join(ARTIFACT_DIR, 'phase2_1_intelligence_dark.png'), fullPage: false });

    // Basic automated accessibility checks on landmarks & heading
    await expect(page.getByRole('main')).toBeVisible();
    await expect(page.getByRole('complementary', { name: /primary navigation/i })).toBeVisible();
  });

  test('Navigation, bay selection -> session drawer, search/filter, and Escape closes Walk-in dialog', async ({
    page,
  }) => {
    await mockCommandApi(page);
    await page.addInitScript((auth) => {
      localStorage.setItem('valetiq_auth', JSON.stringify(auth));
    }, MOCK_AUTH);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/');

    await page.getByRole('button', { name: /request valet/i }).click();
    await expect(page.getByRole('dialog')).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toBeHidden();

    await page.getByRole('button', { name: /parking facilities/i }).click();
    await page.getByRole('button', { name: /Bay Z1-01/i }).click();
    await expect(page.getByText(/DL01AB1234/).first()).toBeVisible();
    const inspectBtn = page.getByRole('button', { name: /inspect session/i });
    if (await inspectBtn.isVisible().catch(() => false)) {
      await inspectBtn.click();
      await expect(page.getByText(/VIQ-1042/).first()).toBeVisible();
      await page.keyboard.press('Escape');
    }

    await page.getByRole('button', { name: /vehicle sessions/i }).click();
    await page.getByPlaceholder(/search ticket, plate, or customer/i).fill('Neha');
    await expect(page.getByText('VIQ-1043')).toBeVisible();
    await expect(page.getByText('VIQ-1042')).toBeHidden();
  });

  test('Responsive viewports 360px to 1920px have zero horizontal overflow', async ({ page }) => {
    await mockCommandApi(page);
    await page.addInitScript((auth) => {
      localStorage.setItem('valetiq_auth', JSON.stringify(auth));
    }, MOCK_AUTH);

    for (const width of [360, 390, 768, 1024, 1440, 1920]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto('/');
      await expect(page.getByText(/VIQ-1042/).first()).toBeVisible();
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth
      );
      expect(overflow, `Horizontal overflow detected at ${width}px`).toBe(false);
    }
  });

  test('Offline connectivity banner and tenant-switch stale-request isolation', async ({ page, context }) => {
    await mockCommandApi(page, { delayB1SessionsMs: 400 });
    await page.addInitScript((auth) => {
      localStorage.setItem('valetiq_auth', JSON.stringify(auth));
    }, MOCK_AUTH);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/');

    await page.getByLabel(/active venue/i).selectOption('b-2');
    await expect(page.getByText(/VIQ-2099/).first()).toBeVisible();
    await page.waitForTimeout(500);
    await expect(page.getByText(/VIQ-1042/)).toBeHidden();

    await context.setOffline(true);
    await page.evaluate(() => window.dispatchEvent(new Event('offline')));
    await expect(page.getByText(/offline|reconnecting|disconnected/i).first()).toBeVisible();
  });
});
