import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  workers: 1,
  timeout: 95000,
  expect: { timeout: 14000 },
  use: {
    ...devices['Desktop Chrome'],
    baseURL: process.env.STUDYLOOM_E2E_URL ?? 'http://127.0.0.1:5173',
    launchOptions: { executablePath: process.env.STUDYLOOM_CHROMIUM_PATH },
    trace: 'retain-on-failure',
  },
})
