import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 2 : 0,

  reporter: "list",

  use: {
    baseURL: "http://127.0.0.1:5173",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },

  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],

  webServer: {
    command: "npm run dev -- --host 127.0.0.1 --port 5173 --strictPort",
    url: "http://127.0.0.1:5173",
    reuseExistingServer: !process.env.CI,
    timeout: 60000,
    // Placeholder Auth0 settings so the login flow can be exercised against
    // mocked Auth0 endpoints (e2e/auth.spec.js). Nothing contacts a real tenant.
    //
    // The mode is set here because the dev server otherwise reads it from
    // backend/.env. These values win over that file, so the Auth0 login
    // gate stays on even when a developer's backend/.env is in local-demo.
    env: {
      TIMEWISE_ENVIRONMENT: "e2e",
      TIMEWISE_AUTH_MODE: "e2e",
      VITE_AUTH0_DOMAIN: "auth.timewise.test",
      VITE_AUTH0_CLIENT_ID: "e2e-client-id",
      VITE_AUTH0_AUDIENCE: "https://api.timewise.test",
    },
  },
});
