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
const TASK_ID = "22222222-2222-4222-8222-222222222222";

const savedPlan = {
  plan_id: "33333333-3333-4333-8333-333333333333",
  evaluated_at: "2026-11-09T14:00:00Z",
  explanation_available: true,
  total_scheduled_minutes: 60,
  priorities: [{
    rank: 1,
    task_id: TASK_ID,
    total_score: "73.00",
    available_minutes_before_deadline: 180,
    capacity_shortfall_minutes: 0,
    contributions: [{
      factor: "deadline",
      points: "28",
      reason: "Saved explanation from the original planning run.",
    }],
  }],
  allocations: [{
    task_id: TASK_ID,
    allocated_minutes: 60,
    unallocated_minutes: 30,
  }],
  blocks: [{
    id: "44444444-4444-4444-8444-444444444444",
    task_id: TASK_ID,
    interval: {
      start_at: "2026-11-12T18:00:00Z",
      end_at: "2026-11-12T19:00:00Z",
    },
    duration_minutes: 60,
  }],
};

async function mockReadOnlyApi(page, planStatus, planPayload = savedPlan) {
  const methods = [];
  const requests = [];

  await page.route("**/api/v1/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    requests.push(path);
    methods.push(request.method());

    if (request.method() !== "GET") return route.abort();

    const fixtures = {
      "/api/v1/courses": [{
        id: COURSE_ID,
        code: "INFO 47546",
        name: "Theory of Computation",
        term: "Fall 2026",
      }],
      "/api/v1/scheduling-inputs/tasks": [{
        id: TASK_ID,
        course_id: COURSE_ID,
        title: "Example saved task",
        due_at: "2026-11-14T17:00:00Z",
        weight_percent: 20,
        estimated_effort_minutes: 90,
        remaining_effort_minutes: 90,
        difficulty: 3,
        source_assessment_id: null,
      }],
      "/api/v1/scheduling-inputs/availability": [],
      "/api/v1/scheduling-inputs/commitments": [],
    };

    if (path === "/api/v1/planning/plans/latest") {
      return route.fulfill({
        status: planStatus,
        contentType: "application/json",
        body: JSON.stringify(planStatus === 200
          ? planPayload
          : { detail: planStatus === 404
            ? "Study plan not found."
            : "Database temporarily unavailable." }),
      });
    }

    if (!(path in fixtures)) return route.abort();
    return route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(fixtures[path]),
    });
  });

  return { methods, requests };
}

test("S21.13B: saved plan and original explanation recover after refresh", async ({ page }) => {
  const api = await mockReadOnlyApi(page, 200);
  await page.goto("/#/study-plan");

  await expect(page.getByText("Recovered saved study plan", { exact: false })).toBeVisible();
  await expect(page.locator(".tp-task-title")).toHaveText("Example saved task");
  await expect(page.locator(".tp-block")).toHaveCount(1);
  await page.getByRole("button", { name: "Why this?" }).click();
  await expect(page.getByText("Saved explanation from the original planning run.")).toBeVisible();

  await page.reload();
  await expect(page.getByText("Recovered saved study plan", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Why this?" }).click();
  await expect(page.getByText("Saved explanation from the original planning run.")).toBeVisible();
  expect(api.requests.filter((path) => path === "/api/v1/planning/plans/latest").length).toBeGreaterThanOrEqual(2);
  expect(api.methods.every((method) => method === "GET")).toBe(true);
});

test("S21.13B: missing plan (404) displays first-use state", async ({ page }) => {
  const api = await mockReadOnlyApi(page, 404);
  await page.goto("/#/study-plan");
  await expect(page.getByText("No study plan generated yet.", { exact: false })).toBeVisible();
  await expect(page.getByText("Could not recover saved plan:", { exact: false })).toHaveCount(0);
  expect(api.methods.every((method) => method === "GET")).toBe(true);
});

test("S21.13B: server error is visible, not mistaken for no plan", async ({ page }) => {
  const api = await mockReadOnlyApi(page, 503);
  await page.goto("/#/study-plan");
  await expect(page.getByRole("alert")).toContainText("Could not recover saved plan:");
  await expect(page.locator('[aria-label="Generated study plan"]')).toHaveCount(0);
  expect(api.methods.every((method) => method === "GET")).toBe(true);
});

test("S21.13B: editing hides recovered result without API writes", async ({ page }) => {
  const api = await mockReadOnlyApi(page, 200);
  await page.goto("/#/study-plan");
  await expect(page.getByText("Recovered saved study plan", { exact: false })).toBeVisible();
  await page.getByRole("textbox", { name: "Task title" }).fill("Edited locally");
  await expect(page.locator('[aria-label="Generated study plan"]')).toHaveCount(0);
  await expect(page.getByText("The recovered plan is hidden because you changed the inputs.", { exact: false })).toBeVisible();
  expect(api.methods.every((method) => method === "GET")).toBe(true);
});
