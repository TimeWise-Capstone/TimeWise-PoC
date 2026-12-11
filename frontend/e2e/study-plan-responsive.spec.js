import { test, expect } from "@playwright/test";
// These functional tests use mocked API responses.
// Establish a synthetic session before entering protected routes.
// Auth0 login behaviour is tested separately in auth.spec.js.
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    if (window.location.origin !== "http://127.0.0.1:5173") {
      return;
    }

    sessionStorage.setItem(
      "timewise.auth.access_token",
      "test-access-token"
    );

    sessionStorage.setItem(
      "timewise.auth.expires_at",
      "4102444800000"
    );
  });
});


// Keep responsive checks independent of the live backend.
// Mirror the persisted-input fixtures used by planning-inputs.spec.js.
const COURSE_ID = "11111111-1111-4111-8111-111111111111";

test.beforeEach(async ({ page }) => {
  const fixtures = new Map([
    [
      "/api/v1/courses",
      [{
        id: COURSE_ID,
        code: "FA2RESP101",
        name: "Responsive Study Plan Test",
        term: "Fall 2026",
      }],
    ],
    ["/api/v1/scheduling-inputs/tasks", []],
    ["/api/v1/scheduling-inputs/availability", []],
    ["/api/v1/scheduling-inputs/commitments", []],
  ]);

  await page.route("**/api/v1/**", (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;

    if (
      request.method() === "GET" &&
      pathname === "/api/v1/planning/plans/latest"
    ) {
      return route.fulfill({
        status: 404,
        contentType: "application/json",
        body: JSON.stringify({
          detail: "Study plan not found.",
        }),
      });
    }

    if (request.method() !== "GET" || !fixtures.has(pathname)) {
      return route.abort();
    }

    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(fixtures.get(pathname)),
    });
  });
});

for (const width of [375, 768, 1440]) {
  test(`Study Plan fits a ${width}px viewport`, async ({ page }) => {
    await page.setViewportSize({
      width,
      height: 900,
    });

    await page.goto("/#/study-plan");

    await page.getByRole("button", { name: "Add Task" }).click();
    await page.getByRole("button", { name: "Add Availability" }).click();

    await expect(
      page.getByRole("heading", { name: "Priority / Study Plan" }),
    ).toBeVisible();

    await expect(
      page.getByRole("button", { name: "Generate Study Plan" }),
    ).toBeVisible();

    const dimensions = await page.evaluate(() => ({
      documentWidth: document.documentElement.scrollWidth,
      viewportWidth: document.documentElement.clientWidth,
    }));

    expect(dimensions.documentWidth).toBeLessThanOrEqual(
      dimensions.viewportWidth + 1,
    );
  });
}
