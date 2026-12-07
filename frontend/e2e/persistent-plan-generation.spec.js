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
const WINDOW_ID = "33333333-3333-4333-8333-333333333333";
const EXISTING_PLAN_ID = "44444444-4444-4444-8444-444444444444";

function initialTask() {
  return {
    id: TASK_ID,
    course_id: COURSE_ID,
    title: "Persisted academic work",
    due_at: "2026-11-20T20:00:00Z",
    weight_percent: 30,
    estimated_effort_minutes: 120,
    remaining_effort_minutes: 90,
    difficulty: 3,
    source_assessment_id: null,
  };
}

function initialAvailability() {
  return {
    id: WINDOW_ID,
    interval: {
      start_at: "2026-11-18T15:00:00Z",
      end_at: "2026-11-18T17:00:00Z",
    },
  };
}

function planResponse(planId, task) {
  return {
    plan_id: planId,
    evaluated_at: "2026-11-09T14:00:00Z",
    explanation_available: true,
    total_scheduled_minutes: 60,
    blocks: [{
      id: "55555555-5555-4555-8555-555555555555",
      task_id: task.id,
      interval: {
        start_at: "2026-11-18T15:00:00Z",
        end_at: "2026-11-18T16:00:00Z",
      },
      duration_minutes: 60,
    }],
    priorities: [{
      rank: 1,
      task_id: task.id,
      total_score: "74.00",
      available_minutes_before_deadline: 120,
      capacity_shortfall_minutes: 0,
      contributions: [{
        factor: "deadline",
        points: "28.00",
        reason: "Persisted explanation for this generation.",
      }],
    }],
    allocations: [{
      task_id: task.id,
      allocated_minutes: 60,
      unallocated_minutes: 30,
    }],
  };
}

async function mockPersistentApi(page, { initialSavedPlan = false, recoveryFailure = false, failTaskSave = false } = {}) {
  const backend = {
    task: initialTask(),
    availability: initialAvailability(),
    latestPlan: null,
    planWrites: [],
    taskWrites: 0,
    unexpected: [],
  };
  if (initialSavedPlan) backend.latestPlan = planResponse(EXISTING_PLAN_ID, backend.task);

  await page.route("**/api/v1/**", (route) => {
    const request = route.request();
    const method = request.method();
    const pathname = new URL(request.url()).pathname;
    const json = (status, body) => route.fulfill({
      status,
      contentType: "application/json",
      body: JSON.stringify(body),
    });

    if (method === "GET" && pathname === "/api/v1/courses") {
      return json(200, [{ id: COURSE_ID, code: "TIM101", name: "TimeWise Test", term: "Fall 2026" }]);
    }
    if (method === "GET" && pathname === "/api/v1/scheduling-inputs/tasks") {
      return json(200, [backend.task]);
    }
    if (method === "GET" && pathname === "/api/v1/scheduling-inputs/availability") {
      return json(200, [backend.availability]);
    }
    if (method === "GET" && pathname === "/api/v1/scheduling-inputs/commitments") {
      return json(200, []);
    }
    // FA3 reminder banner (every page) reads preferences; keep it quiet here.
    if (method === "GET" && pathname === "/api/v1/analytics/reminder-preferences") {
      return json(200, { lead_time_minutes: 15, in_app_enabled: false,
        email_summary_enabled: false, push_enabled: false });
    }
    if (method === "GET" && pathname === "/api/v1/planning/plans/latest") {
      if (recoveryFailure) return json(503, { detail: "Recovery unavailable" });
      return backend.latestPlan
        ? json(200, backend.latestPlan)
        : json(404, { detail: "Study plan not found." });
    }
    if (method === "PUT" && pathname === `/api/v1/scheduling-inputs/tasks/${TASK_ID}`) {
      backend.taskWrites += 1;
      if (failTaskSave) return json(503, { detail: "Save unavailable" });
      backend.task = { id: TASK_ID, ...request.postDataJSON() };
      return json(200, backend.task);
    }
    if (method === "PUT" && pathname.startsWith("/api/v1/planning/plans/")) {
      const planId = pathname.split("/").pop();
      const body = request.postDataJSON();
      backend.planWrites.push({ planId, body });
      backend.latestPlan = planResponse(planId, backend.task);
      return json(200, backend.latestPlan);
    }
    backend.unexpected.push(`${method} ${pathname}`);
    return route.abort();
  });
  return backend;
}

test("S21.13C: saved inputs generate through PUT and recover after reload", async ({ page }) => {
  const backend = await mockPersistentApi(page);
  await page.goto("/#/study-plan");

  const generate = page.getByRole("button", { name: "Generate Study Plan" });
  await expect(generate).toBeEnabled();
  await generate.click();
  await expect(page.getByText("Study plan saved to PostgreSQL.", { exact: false })).toBeVisible();
  expect(backend.planWrites).toHaveLength(1);
  expect(backend.planWrites[0].body).toEqual({
    evaluated_at: expect.any(String),
    max_block_minutes: 60,
  });
  expect(backend.planWrites[0].body).not.toHaveProperty("student_id");
  expect(backend.planWrites[0].body).not.toHaveProperty("tasks");
  expect(backend.planWrites[0].planId).toMatch(/^[0-9a-f]{8}-[0-9a-f-]{27}$/);
  await expect(page.locator(".tp-block")).toHaveCount(1);
  await page.reload();
  await expect(page.getByText("Recovered saved study plan", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Why this?" }).click();
  await expect(page.getByText("Persisted explanation for this generation.")).toBeVisible();
  expect(backend.unexpected).toEqual([]);
});

test("S21.13C: an existing plan ID is reused for regeneration", async ({ page }) => {
  const backend = await mockPersistentApi(page, { initialSavedPlan: true });
  await page.goto("/#/study-plan");
  await expect(page.getByText("Recovered saved study plan", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Generate Study Plan" }).click();
  await expect(page.getByText("Study plan saved to PostgreSQL.", { exact: false })).toBeVisible();
  expect(backend.planWrites).toHaveLength(1);
  expect(backend.planWrites[0].planId).toBe(EXISTING_PLAN_ID);
  expect(backend.unexpected).toEqual([]);
});

test("S21.13C: local edits cannot silently generate from stale saved data", async ({ page }) => {
  const backend = await mockPersistentApi(page, { initialSavedPlan: true });
  await page.goto("/#/study-plan");
  await expect(page.getByText("Recovered saved study plan", { exact: false })).toBeVisible();
  await page.getByRole("textbox", { name: "Task title" }).fill("Unsaved change");
  const generate = page.getByRole("button", { name: "Generate Study Plan" });
  await expect(generate).toBeDisabled();
  await expect(page.getByText("Save every new or edited input before generating a plan.")).toBeVisible();
  expect(backend.planWrites).toHaveLength(0);

  await page.getByRole("button", { name: "Save Changes" }).first().click();
  await expect(generate).toBeEnabled();
  expect(backend.taskWrites).toBe(1);
  await generate.click();
  await expect(page.getByText("Study plan saved to PostgreSQL.", { exact: false })).toBeVisible();
  expect(backend.planWrites).toHaveLength(1);
  expect(backend.planWrites[0].planId).toBe(EXISTING_PLAN_ID);
  expect(backend.task.title).toBe("Unsaved change");
  expect(backend.unexpected).toEqual([]);
});

test("S21.13C: a failed input save continues blocking generation", async ({ page }) => {
  const backend = await mockPersistentApi(page, { failTaskSave: true });
  await page.goto("/#/study-plan");
  await page.getByRole("textbox", { name: "Task title" }).fill("Unsaved edit");
  await expect(page.getByRole("button", { name: "Generate Study Plan" })).toBeDisabled();
  await page.getByRole("button", { name: "Save Changes" }).first().click();
  await expect(page.getByRole("alert")).toContainText("Save unavailable");
  await expect(page.getByRole("button", { name: "Generate Study Plan" })).toBeDisabled();
  expect(backend.planWrites).toHaveLength(0);
  expect(backend.unexpected).toEqual([]);
});

test("S21.13C: editing a saved availability window blocks generation", async ({ page }) => {
  const backend = await mockPersistentApi(page);
  await page.goto("/#/study-plan");
  await page.getByLabel("Available until").fill("2026-11-18T18:00");
  await expect(page.getByRole("button", { name: "Generate Study Plan" })).toBeDisabled();
  expect(backend.planWrites).toHaveLength(0);
  expect(backend.unexpected).toEqual([]);
});

test("S21.13C: a draft commitment blocks generation until saved", async ({ page }) => {
  const backend = await mockPersistentApi(page);
  await page.goto("/#/study-plan");
  await page.getByRole("button", { name: "Add Commitment" }).click();
  await expect(page.getByRole("button", { name: "Generate Study Plan" })).toBeDisabled();
  await expect(page.getByText("Save every new or edited input before generating a plan.")).toBeVisible();
  expect(backend.planWrites).toHaveLength(0);
  expect(backend.unexpected).toEqual([]);
});

test("S21.13C: recovery failure blocks generation instead of overwriting unknown plan", async ({ page }) => {
  const backend = await mockPersistentApi(page, { recoveryFailure: true });
  await page.goto("/#/study-plan");
  await expect(page.getByRole("alert")).toContainText("Could not recover saved plan:");
  await expect(page.getByRole("button", { name: "Generate Study Plan" })).toBeDisabled();
  expect(backend.planWrites).toHaveLength(0);
  expect(backend.unexpected).toEqual([]);
});
