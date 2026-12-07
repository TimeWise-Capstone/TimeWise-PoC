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


// FA3 overview on / (MainDashboard). Mocked API, pinned clock and timezone:

test.use({ timezoneId: "America/Toronto", locale: "en-US" });

const NOW = new Date("2026-11-16T15:00:00Z");

const COURSE_ID = "11111111-1111-4111-8111-111111111111";
const TASK_CAPSTONE = "22222222-2222-4222-8222-222222222221";
const TASK_LAB = "22222222-2222-4222-8222-222222222222";
const TASK_DONE = "22222222-2222-4222-8222-222222222223";
const TASK_LATER = "22222222-2222-4222-8222-222222222224";

function task(id, title, dueAt, remaining) {
  return {
    id,
    course_id: COURSE_ID,
    title,
    due_at: dueAt,
    weight_percent: "10.00",
    estimated_effort_minutes: 120,
    remaining_effort_minutes: remaining,
    difficulty: 2,
    source_assessment_id: null,
  };
}

const courses = [{ id: COURSE_ID, code: "INFO 49635", name: "Capstone", term: "Fall 2026" }];

const tasks = [
  task(TASK_CAPSTONE, "Capstone report", "2026-11-18T22:00:00Z", 120),
  task(TASK_LAB, "Cloud lab", "2026-11-17T04:30:00Z", 60),
  task(TASK_DONE, "Finished quiz", "2026-11-17T17:00:00Z", 0),
  task(TASK_LATER, "Final exam prep", "2026-12-10T14:00:00Z", 240), // outside 7 days
];

function block(id, taskId, startAt, endAt) {
  return {
    id,
    task_id: taskId,
    duration_minutes: (new Date(endAt) - new Date(startAt)) / 60000,
    interval: { start_at: startAt, end_at: endAt },
  };
}

const plan = {
  plan_id: "33333333-3333-4333-8333-333333333333",
  evaluated_at: "2026-11-16T13:00:00Z",
  explanation_available: true,
  total_scheduled_minutes: 720,
  priorities: [
    { task_id: TASK_CAPSTONE, rank: 1, total_score: "80.00", available_minutes_before_deadline: 600, capacity_shortfall_minutes: 0, contributions: [] },
    { task_id: TASK_LAB, rank: 2, total_score: "55.00", available_minutes_before_deadline: 300, capacity_shortfall_minutes: 0, contributions: [] },
    { task_id: TASK_LATER, rank: 3, total_score: "20.00", available_minutes_before_deadline: 9000, capacity_shortfall_minutes: 0, contributions: [] },
  ],
  allocations: [],
  blocks: [
    block("44444444-4444-4444-8444-444444444441", TASK_LAB, "2026-11-16T14:00:00Z", "2026-11-16T15:00:00Z"),
    block("44444444-4444-4444-8444-444444444442", TASK_LAB, "2026-11-16T18:00:00Z", "2026-11-16T19:00:00Z"),
    block("44444444-4444-4444-8444-444444444443", TASK_CAPSTONE, "2026-11-17T04:00:00Z", "2026-11-17T06:30:00Z"),
    block("44444444-4444-4444-8444-444444444444", TASK_CAPSTONE, "2026-11-18T14:00:00Z", "2026-11-18T19:00:00Z"),
    block("44444444-4444-4444-8444-444444444445", TASK_LAB, "2026-11-19T14:00:00Z", "2026-11-19T16:30:00Z"),
  ],
};

const ok = (body) => ({ status: 200, body });
const fail = (status, detail) => ({ status, body: { detail } });

async function openHome(page, overrides = {}) {
  const responses = {
    "/api/v1/courses": ok(courses),
    "/api/v1/scheduling-inputs/tasks": ok(tasks),
    "/api/v1/planning/plans/latest": ok(plan),
    // In-app reminders off so the banner does not change the overview.
    "/api/v1/analytics/reminder-preferences": ok({
      lead_time_minutes: 15, in_app_enabled: false,
      email_summary_enabled: false, push_enabled: false,
    }),
    ...overrides,
  };
  const requests = [];

  await page.clock.setFixedTime(NOW);
  await page.route("**/api/v1/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    requests.push(`${request.method()} ${path}`);
    const response = request.method() === "GET" ? responses[path] : undefined;
    if (!response) return route.abort();
    return route.fulfill({
      status: response.status,
      contentType: "application/json",
      body: JSON.stringify(response.body),
    });
  });

  await page.goto("/");
  return requests;
}

const stat = (page, label) => page.locator(".stat").filter({ hasText: label }).locator(".stat-value");
const panel = (page, heading) =>
  page.locator(".panel").filter({ has: page.getByRole("heading", { name: heading }) });

test("FA3 home: overview shows saved data, not mock coursework", async ({ page }) => {
  const requests = await openHome(page);

  await expect(page.getByRole("heading", { name: "Good morning" })).toBeVisible();
  expect([...new Set(requests)].sort()).toEqual([
    "GET /api/v1/analytics/reminder-preferences",
    "GET /api/v1/courses",
    "GET /api/v1/planning/plans/latest",
    "GET /api/v1/scheduling-inputs/tasks",
  ]);

  // Cloud lab + Capstone are pending and due within 7 days; exam prep is later.
  await expect(stat(page, "Upcoming Deadlines")).toHaveText("2");
  // 60 + 60 + 150 + 300 + 150 minutes of saved blocks in the next 7 days.
  await expect(stat(page, "Scheduled Next 7 Days")).toHaveText("12h");
  await expect(stat(page, "Pending Tasks")).toHaveText("3");
  // Today: 180 minutes, i.e. moderate (over 2h, not over 4h).
  await expect(stat(page, "Today's Workload")).toHaveText("Moderate");

  const work = panel(page, "Upcoming Work");
  await expect(work.locator(".task-name")).toHaveText(["Capstone report", "Cloud lab", "Final exam prep"]);
  await expect(work.locator(".badge").first()).toHaveText("Rank 1 · Score 80");

  const blocks = panel(page, "Today's Study Plan").locator(".study-block");
  await expect(blocks).toHaveCount(3);
  await expect(blocks.nth(0)).toContainText("Elapsed");
  await expect(blocks.nth(2)).toContainText("1h today");

  // None of the old Inception placeholders remain.
  await expect(page.locator("body")).not.toContainText(/Database Assignment|INFO 4XXX|Oct 15|streak|completed/i);
  await expect(page.getByRole("link", { name: /Analytics/ }).first()).toBeVisible();
});

test("FA3 home: upcoming work is limited to three tasks", async ({ page }) => {
  await openHome(page, {
    "/api/v1/scheduling-inputs/tasks": ok([
      ...tasks,
      task("22222222-2222-4222-8222-222222222225", "Extra task", "2026-11-20T14:00:00Z", 30),
    ]),
  });

  const work = panel(page, "Upcoming Work");
  await expect(work.locator(".task")).toHaveCount(3);
  await expect(work).toContainText("1 more pending task on Analytics.");
});

test("FA3 home: no saved plan is an empty state", async ({ page }) => {
  await openHome(page, {
    "/api/v1/planning/plans/latest": fail(404, "Study plan not found."),
  });

  await expect(page.getByRole("status").filter({ hasText: "No saved study plan yet" })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(stat(page, "Scheduled Next 7 Days")).toHaveText("—");
  await expect(stat(page, "Today's Workload")).toHaveText("—");
  await expect(panel(page, "Upcoming Work").locator(".task-name").first()).toHaveText("Cloud lab");
  await expect(panel(page, "Upcoming Work").locator(".badge").first()).toHaveText("Not ranked");
});

test("FA3 home: tasks error keeps navigation usable", async ({ page }) => {
  await openHome(page, {
    "/api/v1/scheduling-inputs/tasks": fail(500, "Database unavailable."),
  });

  await expect(page.getByRole("alert")).toContainText("Database unavailable.");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.locator(".stat")).toHaveCount(0);

  await page.locator(".fa-card", { hasText: "Analytics" }).click();
  await expect(page).toHaveURL(/#\/analytics$/);
});
