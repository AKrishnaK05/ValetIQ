import { expect, test } from '@playwright/test';

test('Integration Gate 1 live stack discards obsolete venue analytics and feedback', async ({ page, request }) => {
  const base = process.env.VALETIQ_LIVE_BASE_URL ?? 'http://127.0.0.1:15173';
  const login = (email: string) => request.post(base + '/api/v1/auth/login', {
    data: { email, password: 'Admin@123' },
  });
  const scoped = await login('admin@restauranta.com');
  expect(scoped.status()).toBe(200);
  const { business_id: original } = await scoped.json();
  const privileged = await login('superadmin@valetiq.com');
  expect(privileged.status()).toBe(200);
  const { access_token: token } = await privileged.json();
  const fixture = await request.post(base + '/api/v1/businesses', {
    headers: { Authorization: 'Bearer ' + token },
    data: {
      business_code: 'G2-EMPTY-' + Date.now(),
      business_name: 'Gate 2 synthetic empty venue',
      business_type: 'RESTAURANT',
      address: 'Synthetic fixture',
    },
  });
  expect(fixture.status()).toBe(201);
  const { business_id: next } = await fixture.json();
  await page.goto(base);
  await page.getByLabel(/work email/i).fill('superadmin@valetiq.com');
  await page.getByLabel(/^password/i).fill('Admin@123');
  await page.getByRole('button', { name: /sign in/i }).click();
  const venues = page.getByLabel('Active Venue', { exact: true });
  await venues.selectOption(original);

  for (const [label, endpoint] of [
    ['Business Analytics', 'warehouse'],
    ['Customer Feedback', 'reviews'],
  ] as const) {
    await page.getByRole('button', { name: 'Overview', exact: true }).click();
    await venues.selectOption(original);
    const apiRoute = '**/api/v1/analytics/' + endpoint + '?*';
    let release = () => {};
    const delayed = new Promise<void>(resolve => { release = resolve; });
    let markHeld = () => {};
    const held = new Promise<void>(resolve => { markHeld = resolve; });
    await page.route(apiRoute, async route => {
      const scope = new URL(route.request().url()).searchParams.get('business_id');
      if (scope !== original) return route.continue();
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      markHeld();
      await delayed;
      await route.fulfill({ response });
    });
    try {
      await page.getByRole('button', { name: label, exact: true }).click();
      await held;
      const arrived = page.waitForResponse(response =>
        response.url().includes('/api/v1/analytics/' + endpoint + '?') &&
        new URL(response.url()).searchParams.get('business_id') === next);
      await venues.selectOption(next);
      expect((await arrived).status()).toBe(200);
      const obsolete = page.waitForResponse(response =>
        response.url().includes('/api/v1/analytics/' + endpoint + '?') &&
        new URL(response.url()).searchParams.get('business_id') === original);
      release();
      const priorResponse = await obsolete;
      expect(priorResponse.status()).toBe(200);
      await priorResponse.finished();
      await page.evaluate(() => new Promise<void>(resolve =>
        requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
      if (endpoint === 'reviews') {
        await expect(page.getByText('No Published Reviews in Window')).toBeVisible();
        await expect(page.getByText(/Published Review Ratings/)).toHaveCount(0);
      } else {
        const retrieval = page.getByText('Retrieval Mean / P95', { exact: true })
          .locator('xpath=../../..').locator('.viq-tabular');
        await expect(retrieval).toHaveText('\u2014');
      }
    } finally {
      release();
      await page.unroute(apiRoute);
    }
  }
});
