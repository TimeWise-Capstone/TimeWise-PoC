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


const COURSE_ID = "11111111-1111-4111-8111-111111111111";

test.beforeEach(async ({ page }) => {
  const fixtures = new Map([
    [
      "/api/v1/courses",
      [{
        id: COURSE_ID,
        code: "M8TEST101",
        name: "M8 Persistence Test",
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

    if (request.method() === "GET" && pathname === "/api/v1/planning/plans/latest") {
      return route.fulfill({
        status: 404,
        contentType: "application/json",
        body: JSON.stringify({ detail: "Study plan not found." }),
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

test("Study Plan begins with no fabricated student tasks", async ({ page }) => {
  await page.goto("/#/study-plan");
  await expect(page.getByRole("heading", { name: "Priority / Study Plan" })).toBeVisible();
  await expect(page.getByText("No study plan generated yet.", { exact: false })).toBeVisible();
  await expect(page.getByText("Database Assignment")).toHaveCount(0);
  await expect(page.getByText("Cloud Economics Lab")).toHaveCount(0);
});

test("student can add and remove task, availability, and commitment fields", async ({ page }) => {
  await page.goto("/#/study-plan");
  await page.getByRole("button", { name: "Add Task" }).click();
  await page.getByRole("button", { name: "Add Availability" }).click();
  await page.getByRole("button", { name: "Add Commitment" }).click();

  await expect(page.getByRole("textbox", { name: "Task title" })).toBeVisible();
  const courseSelect = page.getByRole("combobox", { name: "Course" });
  await expect(courseSelect).toBeVisible();
  await courseSelect.selectOption(COURSE_ID);
  await expect(courseSelect).toHaveValue(COURSE_ID);
  await expect(page.getByRole("textbox", { name: "Commitment title" })).toBeVisible();

  await page.getByRole("textbox", { name: "Task title" }).fill("Read chapter 4");
  await expect(page.getByRole("textbox", { name: "Task title" })).toHaveValue("Read chapter 4");

  await expect(
    page.getByRole("button", { name: "Remove Draft" }),
  ).toHaveCount(3);

  const commitmentEntry = page.locator(".tw-entry").filter({
    has: page.getByRole("textbox", { name: "Commitment title" }),
  });

  await commitmentEntry.getByRole("button", {
    name: "Remove Draft",
  }).click();
  await expect(page.getByRole("textbox", { name: "Commitment title" })).toHaveCount(0);
});
