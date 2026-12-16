import { defineConfig } from '@playwright/test';

// e2e runs against the mock server + vite dev server (no backend needed).
export default defineConfig({
  testDir: './tests/e2e',
  timeout: 30000,
  workers: 1, // tests share one mock server
  use: { baseURL: 'http://localhost:5173', headless: true },
  webServer: [
    { command: 'npm run mock', port: 8000, reuseExistingServer: true },
    { command: 'npm run dev', port: 5173, reuseExistingServer: true },
  ],
});
