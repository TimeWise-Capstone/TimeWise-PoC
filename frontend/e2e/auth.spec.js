import { test, expect } from "@playwright/test";

// Login and account creation against mocked Auth0 + mocked TimeWise API.
// playwright.config.js gives the dev server placeholder VITE_AUTH0_* values;
// no real tenant is contacted.

const DOMAIN = "auth.timewise.test";

async function mockAuth0(page) {
  const authorizeUrls = [];
  const tokenRequests = [];

  await page.route(`https://${DOMAIN}/authorize**`, (route) => {
    authorizeUrls.push(new URL(route.request().url()));
    return route.fulfill({ contentType: "text/html", body: "<h1>Auth0 stub</h1>" });
  });
  await page.route(`https://${DOMAIN}/oauth/token`, (route) => {
    tokenRequests.push(new URLSearchParams(route.request().postData() || ""));
    return route.fulfill({
      json: { access_token: "e2e-access-token", expires_in: 3600, token_type: "Bearer" },
    });
  });
  await page.route(`https://${DOMAIN}/v2/logout**`, (route) =>
    route.fulfill({ contentType: "text/html", body: "<h1>Logged out</h1>" }),
  );

  return { authorizeUrls, tokenRequests };
}

async function mockAccountApi(page, { registered }) {
  const calls = [];
  let isRegistered = registered;

  await page.route("**/api/v1/account", (route) => {
    const request = route.request();
    calls.push({ method: request.method(), auth: request.headers().authorization });
    if (request.method() === "POST") {
      const created = !isRegistered;
      isRegistered = true;
      return route.fulfill({
        status: created ? 201 : 200,
        json: { registered: true, created },
      });
    }
    return isRegistered
      ? route.fulfill({ json: { registered: true, created: false } })
      : route.fulfill({ status: 403, json: { detail: "Student account is not provisioned." } });
  });
  // The landing dashboard's other API calls are irrelevant here.
  await page.route("**/api/v1/**", (route) =>
    route.request().url().endsWith("/api/v1/account") ? route.fallback() : route.abort(),
  );
  return calls;
}

// Click a button on /login and return the Auth0 /authorize URL it opened.
async function startAuth(page, auth0, buttonName) {
  await page.goto("/#/login");
  await page.getByRole("button", { name: buttonName }).click();
  await expect(page.getByRole("heading", { name: "Auth0 stub" })).toBeVisible();
  return auth0.authorizeUrls.at(-1);
}

async function returnFromAuth0(page, authorizeUrl, code = "e2e-code") {
  const state = authorizeUrl.searchParams.get("state");
  await page.goto(`/auth/callback?code=${code}&state=${state}`);
}

test("login page offers log in and create account", async ({ page }) => {
  await page.goto("/#/login");
  await expect(page.getByRole("button", { name: "Log in" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Create account" })).toBeVisible();
  // No automatic redirect to Auth0.
  await expect(page).toHaveURL(/#\/login$/);
});

test("log in redirects to Auth0 with PKCE and no sign-up hint", async ({ page }) => {
  const auth0 = await mockAuth0(page);
  const url = await startAuth(page, auth0, "Log in");

  expect(url.hostname).toBe(DOMAIN);
  expect(url.searchParams.get("response_type")).toBe("code");
  expect(url.searchParams.get("client_id")).toBe("e2e-client-id");
  expect(url.searchParams.get("audience")).toBe("https://api.timewise.test");
  expect(url.searchParams.get("code_challenge_method")).toBe("S256");
  expect(url.searchParams.get("code_challenge")).toBeTruthy();
  expect(url.searchParams.get("redirect_uri")).toMatch(/\/auth\/callback$/);
  expect(url.searchParams.has("screen_hint")).toBe(false);
});

test("create account opens the Auth0 sign-up screen", async ({ page }) => {
  const auth0 = await mockAuth0(page);
  const url = await startAuth(page, auth0, "Create account");
  expect(url.searchParams.get("screen_hint")).toBe("signup");
});

test("registered student logs in and lands in the app", async ({ page }) => {
  const auth0 = await mockAuth0(page);
  const account = await mockAccountApi(page, { registered: true });

  const url = await startAuth(page, auth0, "Log in");
  await returnFromAuth0(page, url);

  await expect(page).toHaveURL(/\/#\/$/);
  await expect(page.getByRole("navigation", { name: "Main navigation" })).toBeVisible();

  // Exactly one code exchange, even under React StrictMode.
  expect(auth0.tokenRequests).toHaveLength(1);
  expect(auth0.tokenRequests[0].get("code")).toBe("e2e-code");
  expect(auth0.tokenRequests[0].get("code_verifier")).toBeTruthy();

  expect(account.filter((c) => c.method === "POST")).toHaveLength(0);
  expect(account[0].auth).toBe("Bearer e2e-access-token");
});

test("new student signs up and the account is created automatically", async ({ page }) => {
  const auth0 = await mockAuth0(page);
  const account = await mockAccountApi(page, { registered: false });

  const url = await startAuth(page, auth0, "Create account");
  await returnFromAuth0(page, url);

  await expect(page).toHaveURL(/\/#\/$/);
  const posts = account.filter((c) => c.method === "POST");
  expect(posts).toHaveLength(1);
  expect(posts[0].auth).toBe("Bearer e2e-access-token");
});

test("logging in without an account offers to create one", async ({ page }) => {
  const auth0 = await mockAuth0(page);
  const account = await mockAccountApi(page, { registered: false });

  const url = await startAuth(page, auth0, "Log in");
  await returnFromAuth0(page, url);

  await expect(page.getByRole("heading", { name: "Create your TimeWise account" })).toBeVisible();
  expect(account.filter((c) => c.method === "POST")).toHaveLength(0);

  await page.getByRole("button", { name: "Create my account" }).click();
  await expect(page).toHaveURL(/\/#\/$/);
  expect(account.filter((c) => c.method === "POST")).toHaveLength(1);
});

test("account creation failure is shown and can be retried", async ({ page }) => {
  const auth0 = await mockAuth0(page);
  await mockAccountApi(page, { registered: false });
  await page.route("**/api/v1/account", (route) =>
    route.request().method() === "POST"
      ? route.fulfill({
          status: 403,
          json: { detail: "Self-registration is disabled. Contact your TimeWise administrator." },
        })
      : route.fallback(),
  );

  const url = await startAuth(page, auth0, "Log in");
  await returnFromAuth0(page, url);
  await page.getByRole("button", { name: "Create my account" }).click();

  await expect(page.getByRole("alert")).toContainText("Self-registration is disabled");
  await expect(page.getByRole("button", { name: "Create my account" })).toBeEnabled();
});

test("Auth0 error on return is reported", async ({ page }) => {
  await mockAuth0(page);
  await page.goto(
    "/auth/callback?error=access_denied&error_description=" +
      encodeURIComponent("User did not authorize the request"),
  );
  await expect(page.getByRole("heading", { name: "Sign-in failed" })).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("User did not authorize the request");
});

test("callback with a mismatched state is rejected without a token exchange", async ({ page }) => {
  const auth0 = await mockAuth0(page);
  await startAuth(page, auth0, "Log in");
  await page.goto("/auth/callback?code=e2e-code&state=forged-state");

  await expect(page.getByRole("heading", { name: "Sign-in failed" })).toBeVisible();
  await expect(page.getByRole("alert")).toContainText("invalid state");
  expect(auth0.tokenRequests).toHaveLength(0);
});

test("signed-out visitors are sent to sign-in from every protected page", async ({ page }) => {
  const apiCalls = [];
  await page.route("**/api/v1/**", (route) => {
    apiCalls.push(new URL(route.request().url()).pathname);
    return route.abort();
  });

  for (const path of ["/", "/courses", "/study-plan", "/analytics", "/resources"]) {
    await page.goto(`/#${path}`);
    await expect(page).toHaveURL(/#\/login$/);
    await expect(page.getByRole("button", { name: "Log in" })).toBeVisible();
  }
  // No protected data is requested before sign-in.
  expect(apiCalls).toEqual([]);
});
