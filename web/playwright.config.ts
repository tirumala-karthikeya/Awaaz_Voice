import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end tests run against a production build and a fresh demo database.
 * Locally they reuse servers already running on these ports.
 *   pnpm build && pnpm e2e
 */
const WEB_PORT = 3217
const API_PORT = 8100
export const BASE_URL = `http://localhost:${WEB_PORT}`

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['github'], ['html', { open: 'never' }]] : 'list',
  use: { baseURL: BASE_URL, trace: 'retain-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command: 'uv run python -m app.scripts.bootstrap --reset && uv run uvicorn app.main:app --port ' + API_PORT,
      cwd: '../api',
      url: `http://localhost:${API_PORT}/docs`,
      reuseExistingServer: !process.env.CI,
      timeout: 180_000,
      env: {
        DATABASE_URL: 'sqlite:///./awaaz-e2e.db',
        // Test-only value; the real secret comes from the environment in deployment.
        AUTH_SECRET: 'e2e-only-not-a-secret-0123456789abcdef',
        // The journeys walk through dashboards filled with the made-up reports.
        SAMPLE_REPORTS: 'true',
        // No AI providers in tests: nothing leaves the machine, and the AI doors say so.
        OPENROUTER_API_KEY: '',
        DEEPGRAM_API_KEY: '',
        ELEVENLABS_API_KEY: '',
        ELEVENLABS_VOICE_ID: '',
        SARVAM_API_KEY: '',
      },
    },
    {
      command: `pnpm exec next start -p ${WEB_PORT}`,
      url: BASE_URL,
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
      env: {
        AWAAZ_API_URL: `http://localhost:${API_PORT}`,
        AWAAZ_INSECURE_COOKIE: 'true',
        AWAAZ_LOGIN_PER_MINUTE: '1000',
        AWAAZ_API_PER_MINUTE: '5000',
      },
    },
  ],
})
