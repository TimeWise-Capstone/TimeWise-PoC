import { defineConfig, devices } from "@playwright/test";

// Two dev servers, so no spec needs its own sign-in setup:
//
// - "app" (port 5173): local-demo mode, so the Auth0 login gate is skipped
//   and specs can open protected pages directly. Every one of these specs
//   mocks /api/v1/** with page.route(), so no real backend or token is used.
// - "auth" (port 5174): the Auth0 login gate is ON, exactly as in a real
//   deployment. Only e2e/auth.spec.js runs here, against mocked Auth0
//   endpoints (nothing contacts a real tenant).
//
// The modes are set here because the dev server otherwise reads them from
// backend/.env; values set here win over that file. Production builds never
// use these settings, so Auth0 stays required outside the dev server.

const AUTH0_PLACEHOLDERS = {
  VITE_AUTH0_DOMAIN: "auth.timewise.test",
  VITE_AUTH0_CLIENT_ID: "e2e-client-id",
  VITE_AUTH0_AUDIENCE: "https://api.timewise.test",
};

const APP_URL = "http://127.0.0.1:5173";
const AUTH_URL = "http://127.0.0.1:5174";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 2 : 0,

  reporter: "list",

  use: {
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },

  projects: [
    {
      name: "chromium",
      testIgnore: "auth.spec.js",
      use: { ...devices["Desktop Chrome"], baseURL: APP_URL },
    },
    {
      name: "chromium-auth",
      testMatch: "auth.spec.js",
      use: { ...devices["Desktop Chrome"], baseURL: AUTH_URL },
    },
  ],

  webServer: [
    {
      command: "npm run dev -- --host 127.0.0.1 --port 5173 --strictPort",
      url: APP_URL,
      reuseExistingServer: !process.env.CI,
      timeout: 60000,
      env: {
        TIMEWISE_ENVIRONMENT: "development",
        TIMEWISE_AUTH_MODE: "local-demo",
        ...AUTH0_PLACEHOLDERS,
      },
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 5174 --strictPort",
      url: AUTH_URL,
      reuseExistingServer: !process.env.CI,
      timeout: 60000,
      env: {
        TIMEWISE_ENVIRONMENT: "e2e",
        TIMEWISE_AUTH_MODE: "e2e",
        ...AUTH0_PLACEHOLDERS,
      },
    },
  ],
});
