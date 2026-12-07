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


// FA3 responsive layout (TIM-211): the home overview and every /analytics
// view must fit phone, tablet and desktop widths without horizontal scroll.
// Mocked API with a full plan and long titles to stress wrapping.

test.use({ timezoneId: "America/Toronto", locale: "en-US" });

const NOW = new Date("2026-11-16T15:00:00Z");
const COURSE_ID = "11111111-1111-4111-8111-111111111111";

const tasks = [
  ["22222222-2222-4222-8222-222222222221", "Capstone architectural release report and traceability evidence", "2026-11-18T22:00:00Z", 120],
  ["22222222-2222-4222-8222-222222222222", "Cloud economics lab with cost model comparison", "2026-11-17T04:30:00Z", 60],
  ["22222222-2222-4222-8222-222222222223", "Theory of computation quiz review", "2026-11-19T17:00:00Z", 90],
].map(([id, title, dueAt, remaining]) => ({
  id,
  course_id: COURSE_ID,
  title,
  due_at: dueAt,
  weight_percent: "25.00",
  estimated_effort_minutes: 240,
  remaining_effort_minutes: remaining,
  difficulty: 3,
  source_assessment_id: null,
}));

function block(n, taskId, startAt, endAt) {
  return {
    id: `44444444-4444-4444-8444-44444444444${n}`,
    task_id: taskId,
    duration_minutes: (new Date(endAt) - new Date(startAt)) / 60000,
    interval: { start_at: startAt, end_at: endAt },
  };
}

const plan = {
  plan_id: "33333333-3333-4333-8333-333333333333",
  evaluated_at: "2026-11-16T13:00:00Z",
  explanation_available: true,
  total_scheduled_minutes: 570,
  priorities: tasks.map((t, i) => ({
    task_id: t.id,
    rank: i + 1,
    total_score: String(80 - i * 10),
    available_minutes_before_deadline: 600,
    capacity_shortfall_minutes: 0,
    contributions: [],
  })),
  allocations: [],
  blocks: [
    block(1, tasks[1].id, "2026-11-16T14:00:00Z", "2026-11-16T15:00:00Z"),
    block(2, tasks[0].id, "2026-11-17T04:00:00Z", "2026-11-17T06:30:00Z"),
    block(3, tasks[0].id, "2026-11-18T14:00:00Z", "2026-11-18T19:00:00Z"),
    block(4, tasks[2].id, "2026-11-19T14:00:00Z", "2026-11-19T15:00:00Z"),
  ],
};

const fixtures = {
  "/api/v1/courses": [{ id: COURSE_ID, code: "INFO 49635", name: "Capstone", term: "Fall 2026" }],
  "/api/v1/scheduling-inputs/tasks": tasks,
  "/api/v1/planning/plans/latest": plan,
};

async function mockApi(page) {
  await page.clock.setFixedTime(NOW);
  await page.route("**/api/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    const body = route.request().method() === "GET" ? fixtures[path] : undefined;
    if (!body) return route.abort();
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  });
}

async function expectNoHorizontalOverflow(page) {
  const { documentWidth, viewportWidth } = await page.evaluate(() => ({
    documentWidth: document.documentElement.scrollWidth,
    viewportWidth: document.documentElement.clientWidth,
  }));
  expect(documentWidth).toBeLessThanOrEqual(viewportWidth + 1);
}

for (const width of [375, 768, 1440]) {
  test.describe(`FA3 at ${width}px`, () => {
    test.beforeEach(async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await mockApi(page);
    });

    test("home overview fits the viewport", async ({ page }) => {
      await page.goto("/");

      await expect(page.getByRole("heading", { name: "Upcoming Work" })).toBeVisible();
      await expect(page.locator(".stat")).toHaveCount(4);
      await expect(page.locator(".study-block")).toHaveCount(2);
      await expect(page.getByRole("link", { name: "View Analytics" })).toBeVisible();

      await expectNoHorizontalOverflow(page);
    });

    test("analytics views fit the viewport", async ({ page }) => {
      await page.goto("/#/analytics");

      await expect(page.getByRole("heading", { name: "Student Priority Dashboard" })).toBeVisible();
      await expect(page.locator(".task")).toHaveCount(3);
      await expectNoHorizontalOverflow(page);

      await page.getByRole("button", { name: "Workload Heatmap", exact: true }).click();
      const days = page.getByTestId("fa3-heatmap-day");
      await expect(days).toHaveCount(7);
      await expect(days.first()).toBeVisible();
      await expectNoHorizontalOverflow(page);

      await page.getByRole("button", { name: "Reminder Settings", exact: true }).click();
      await expect(page.getByLabel("Notification lead time")).toBeVisible();
      await expectNoHorizontalOverflow(page);
    });
  });
}
