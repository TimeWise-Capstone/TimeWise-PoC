import { test, expect } from "@playwright/test";

// FA3 — Student Experience & Analytics dashboard (/analytics).
// Mocked API only. The browser clock and timezone are pinned so that
// "today", block status and midnight splitting are deterministic:
// now = Mon Nov 16 2026, 10:00 America/Toronto (15:00Z, EST = UTC-5).

test.use({ timezoneId: "America/Toronto", locale: "en-US" });

const NOW = new Date("2026-11-16T15:00:00Z");

const COURSE_ID = "11111111-1111-4111-8111-111111111111";
const TASK_CAPSTONE = "22222222-2222-4222-8222-222222222221";
const TASK_LAB = "22222222-2222-4222-8222-222222222222";
const TASK_DONE = "22222222-2222-4222-8222-222222222223";

const courses = [{
  id: COURSE_ID,
  code: "INFO 49635",
  name: "Capstone",
  term: "Fall 2026",
}];

const tasks = [
  {
    id: TASK_CAPSTONE,
    course_id: COURSE_ID,
    title: "Capstone report",
    due_at: "2026-11-18T22:00:00Z", // Wed Nov 18, 5:00 PM local
    weight_percent: "25.00",
    estimated_effort_minutes: 300,
    remaining_effort_minutes: 120,
    difficulty: 3,
    source_assessment_id: null,
  },
  {
    id: TASK_LAB,
    course_id: COURSE_ID,
    title: "Cloud lab",
    due_at: "2026-11-17T04:30:00Z", // Mon Nov 16, 11:30 PM local
    weight_percent: "10.00",
    estimated_effort_minutes: 90,
    remaining_effort_minutes: 60,
    difficulty: 2,
    source_assessment_id: null,
  },
  {
    id: TASK_DONE,
    course_id: COURSE_ID,
    title: "Finished quiz",
    due_at: "2026-11-17T17:00:00Z", // Tue Nov 17, 12:00 PM local
    weight_percent: "5.00",
    estimated_effort_minutes: 60,
    remaining_effort_minutes: 0,
    difficulty: 1,
    source_assessment_id: null,
  },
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
    {
      task_id: TASK_CAPSTONE,
      rank: 1,
      total_score: "80.00",
      available_minutes_before_deadline: 600,
      capacity_shortfall_minutes: 0,
      contributions: [{ factor: "weight", points: "30", reason: "High weight." }],
    },
    {
      task_id: TASK_LAB,
      rank: 2,
      total_score: "55.00",
      available_minutes_before_deadline: 300,
      capacity_shortfall_minutes: 0,
      contributions: [{ factor: "deadline", points: "25", reason: "Due soon." }],
    },
  ],
  allocations: [
    { task_id: TASK_CAPSTONE, allocated_minutes: 450, unallocated_minutes: 0 },
    { task_id: TASK_LAB, allocated_minutes: 270, unallocated_minutes: 0 },
  ],
  blocks: [
    // Mon 09:00–10:00 local: already elapsed at 10:00.
    block("44444444-4444-4444-8444-444444444441", TASK_LAB, "2026-11-16T14:00:00Z", "2026-11-16T15:00:00Z"),
    // Mon 13:00–14:00 local: upcoming.
    block("44444444-4444-4444-8444-444444444442", TASK_LAB, "2026-11-16T18:00:00Z", "2026-11-16T19:00:00Z"),
    // Mon 23:00 → Tue 01:30 local: crosses midnight (60m Mon, 90m Tue).
    block("44444444-4444-4444-8444-444444444443", TASK_CAPSTONE, "2026-11-17T04:00:00Z", "2026-11-17T06:30:00Z"),
    // Wed 09:00–14:00 local: 5h, heavy day.
    block("44444444-4444-4444-8444-444444444444", TASK_CAPSTONE, "2026-11-18T14:00:00Z", "2026-11-18T19:00:00Z"),
    // Thu 09:00–11:30 local: 2h 30m, moderate day.
    block("44444444-4444-4444-8444-444444444445", TASK_LAB, "2026-11-19T14:00:00Z", "2026-11-19T16:30:00Z"),
  ],
};

const ALLOWED_PATHS = [
  "/api/v1/courses",
  "/api/v1/scheduling-inputs/tasks",
  "/api/v1/planning/plans/latest",
];

function ok(body) {
  return { status: 200, body };
}

function fail(status, detail) {
  return { status, body: { detail } };
}

async function openAnalytics(page, overrides = {}) {
  const responses = {
    "/api/v1/courses": ok(courses),
    "/api/v1/scheduling-inputs/tasks": ok(tasks),
    "/api/v1/planning/plans/latest": ok(plan),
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

  await page.goto("/#/analytics");
  return requests;
}

function panel(page, heading) {
  return page.locator(".panel").filter({
    has: page.getByRole("heading", { name: heading }),
  });
}

function stat(page, label) {
  return page.locator(".stat").filter({ hasText: label });
}

test("FA3: saved plan drives overview, priority queue and today's blocks", async ({ page }) => {
  const requests = await openAnalytics(page);

  await expect(page.getByRole("heading", { name: "Student Priority Dashboard" })).toBeVisible();

  // Only the real, existing read endpoints are called.
  expect([...new Set(requests)].sort()).toEqual(ALLOWED_PATHS.map((p) => `GET ${p}`).sort());

  await expect(stat(page, "Next Deadline")).toContainText("Cloud lab");
  await expect(stat(page, "Pending Tasks").locator(".stat-value")).toHaveText("2");
  await expect(stat(page, "Pending Tasks")).toContainText("1 with no effort remaining");
  await expect(stat(page, "Study Blocks Today").locator(".stat-value")).toHaveText("3");
  // 60m elapsed + 60m upcoming + 60m before midnight of the crossing block.
  await expect(stat(page, "Scheduled Today").locator(".stat-value")).toHaveText("3h");

  // Plan rank wins over due date; the completed task is excluded.
  const queue = panel(page, "Priority Task Queue");
  await expect(queue.locator(".task-name")).toHaveText(["Capstone report", "Cloud lab"]);
  await expect(queue.locator(".badge").first()).toHaveText("Rank 1 · Score 80");
  await expect(queue).toContainText("INFO 49635");
  await expect(queue).not.toContainText("Finished quiz");

  const blocks = panel(page, "Today's Scheduled Study Blocks").locator(".study-block");
  await expect(blocks).toHaveCount(3);
  await expect(blocks.nth(0)).toContainText("Elapsed");
  await expect(blocks.nth(1)).toContainText("Upcoming");
  await expect(blocks.nth(2)).toContainText(/11:00\sPM/);
  await expect(blocks.nth(2)).toContainText(/Nov 17, 1:30\sAM/);
  await expect(blocks.nth(2)).toContainText("1h today");

  // No fabricated history or reminder claims.
  await expect(page.locator("body")).not.toContainText(/streak|completed|preferences updated|reminder scheduled/i);
});

test("FA3: heatmap splits a block crossing midnight and flags heavy days", async ({ page }) => {
  await openAnalytics(page);
  await page.getByRole("button", { name: "Workload Heatmap", exact: true }).click();

  const days = page.getByTestId("fa3-heatmap-day");
  await expect(days).toHaveCount(7);

  await expect(days.nth(0)).toContainText("Mon, Nov 16");
  await expect(days.nth(0)).toContainText("3h");
  await expect(days.nth(0)).toContainText("Moderate (over 2h)");
  await expect(days.nth(0)).toContainText("1 due: Cloud lab");

  await expect(days.nth(1)).toContainText("Tue, Nov 17");
  await expect(days.nth(1)).toContainText("1h 30m");
  await expect(days.nth(1)).toContainText("Light");
  await expect(days.nth(1)).toContainText("1 due: Finished quiz");

  await expect(days.nth(2)).toContainText("5h");
  await expect(days.nth(2)).toContainText("Heavy (over 4h)");
  await expect(days.nth(2)).toContainText("1 due: Capstone report");

  await expect(days.nth(3)).toContainText("2h 30m");
  await expect(days.nth(3)).toContainText("Moderate (over 2h)");

  await expect(days.nth(4)).toContainText("0m");
  await expect(days.nth(4)).toContainText("No study scheduled");
});

test("FA3: missing plan (404) is an empty state, not an error", async ({ page }) => {
  await openAnalytics(page, {
    "/api/v1/planning/plans/latest": fail(404, "Study plan not found."),
  });

  await expect(page.getByRole("status").filter({ hasText: "No saved study plan yet" })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);

  await expect(stat(page, "Study Blocks Today").locator(".stat-value")).toHaveText("—");
  await expect(stat(page, "Scheduled Today").locator(".stat-value")).toHaveText("—");

  // Without a plan, the queue falls back to due date.
  const queue = panel(page, "Priority Task Queue");
  await expect(queue.locator(".task-name")).toHaveText(["Cloud lab", "Capstone report"]);
  await expect(queue.locator(".badge").first()).toHaveText("Not ranked");

  await page.getByRole("button", { name: "Workload Heatmap", exact: true }).click();
  await expect(page.getByTestId("fa3-heatmap-day").first()).toContainText("No plan data");
});

test("FA3: tasks API error shows an accessible error screen", async ({ page }) => {
  await openAnalytics(page, {
    "/api/v1/scheduling-inputs/tasks": fail(500, "Database unavailable."),
  });

  const alert = page.getByRole("alert");
  await expect(alert).toContainText("Your dashboard could not be loaded.");
  await expect(alert).toContainText("Database unavailable.");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.locator(".stat")).toHaveCount(0);
});

test("FA3: a plan failure warns but still renders tasks", async ({ page }) => {
  await openAnalytics(page, {
    "/api/v1/planning/plans/latest": fail(500, "Internal error."),
  });

  await expect(page.getByRole("alert")).toContainText("latest study plan could not be loaded");
  await expect(panel(page, "Priority Task Queue").locator(".task-name")).toHaveCount(2);
  await expect(stat(page, "Scheduled Today").locator(".stat-value")).toHaveText("—");
});

test("FA3: legacy plan shows a notice and hides unavailable scores", async ({ page }) => {
  await openAnalytics(page, {
    "/api/v1/planning/plans/latest": ok({ ...plan, explanation_available: false }),
  });

  await expect(
    page.getByRole("status").filter({ hasText: "saved before priority explanations were recorded" }),
  ).toBeVisible();
  await expect(panel(page, "Priority Task Queue").locator(".badge").first()).toHaveText("Rank 1");
});

test("FA3: no courses and no tasks render empty states", async ({ page }) => {
  await openAnalytics(page, {
    "/api/v1/courses": ok([]),
    "/api/v1/scheduling-inputs/tasks": ok([]),
    "/api/v1/planning/plans/latest": fail(404, "Study plan not found."),
  });

  await expect(page.getByRole("status").filter({ hasText: "No courses saved yet" })).toBeVisible();
  await expect(panel(page, "Priority Task Queue")).toContainText("No academic tasks saved yet.");
  await expect(stat(page, "Next Deadline").locator(".stat-value")).toHaveText("—");
});

test("FA3: plan without blocks shows an empty-blocks state", async ({ page }) => {
  await openAnalytics(page, {
    "/api/v1/planning/plans/latest": ok({ ...plan, blocks: [], total_scheduled_minutes: 0 }),
  });

  await expect(panel(page, "Today's Scheduled Study Blocks")).toContainText(
    "The latest plan has no scheduled study blocks.",
  );
  await expect(stat(page, "Scheduled Today").locator(".stat-value")).toHaveText("0m");
});

test("FA3: reminder settings are a disconnected preview", async ({ page }) => {
  await openAnalytics(page);
  await page.getByRole("button", { name: "Reminder Settings", exact: true }).click();

  await expect(page.getByRole("status").filter({ hasText: "planned, not connected" })).toBeVisible();
  await expect(page.getByLabel("Notification lead time")).toBeDisabled();
  await expect(page.getByRole("button", { name: /save/i })).toHaveCount(0);
});
