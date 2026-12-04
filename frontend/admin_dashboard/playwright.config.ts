import { defineConfig } from '@playwright/test';

const liveBaseUrl = process.env.VALETIQ_LIVE_BASE_URL;

export default defineConfig({
  testDir: './e2e',
  timeout: 45000,
  fullyParallel: false,
  use: {
    baseURL: liveBaseUrl ?? 'http://127.0.0.1:4173',
    launchOptions: {
      executablePath: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
      headless: true,
    },
  },
  webServer: liveBaseUrl ? undefined : {
    command: 'npm run preview -- --host 127.0.0.1 --port 4173',
    url: 'http://127.0.0.1:4173',
    reuseExistingServer: false,
    timeout: 30000,
  },
});
