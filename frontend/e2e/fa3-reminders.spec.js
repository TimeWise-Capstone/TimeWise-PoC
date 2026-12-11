import { test, expect } from "@playwright/test";

// FA3 in-app study reminders. Mocked API; clock pinned to
// Mon Nov 16 2026, 10:00 America/Toronto (15:00Z).

test.use({ timezoneId: "America/Toronto", locale: "en-US" });

const NOW = new Date("2026-11-16T15:00:00Z");
const TASK = "22222222-2222-4222-8222-222222222221";
const SOON = "44444444-4444-4444-8444-444444444441"; // starts 10:20 (in 20 min)
const LATER = "44444444-4444-4444-8444-444444444442"; // starts 13:00 (in 3 h)

const tasks = [{
  id: TASK,
  course_id: "11111111-1111-4111-8111-111111111111",
  title: "Capstone report",
  due_at: "2026-11-18T22:00:00Z",
  weight_percent: "25.00",
  estimated_effort_minutes: 300,
  remaining_effort_minutes: 120,
  difficulty: 3,
  source_assessment_id: null,
}];

const plan = {
  plan_id: "33333333-3333-4333-8333-333333333333",
  evaluated_at: "2026-11-16T13:00:00Z",
  explanation_available: true,
  total_scheduled_minutes: 120,
  priorities: [],
  allocations: [],
  blocks: [
    { id: SOON, task_id: TASK, duration_minutes: 60,
      interval: { start_at: "2026-11-16T15:20:00Z", end_at: "2026-11-16T16:20:00Z" } },
    { id: LATER, task_id: TASK, duration_minutes: 60,
      interval: { start_at: "2026-11-16T18:00:00Z", end_at: "2026-11-16T19:00:00Z" } },
  ],
};

async function setup(page, prefs) {
  let saved = { lead_time_minutes: 30, in_app_enabled: true,
    email_summary_enabled: false, push_enabled: false, ...prefs };

  await page.addInitScript(() => {
    sessionStorage.setItem("timewise.auth.access_token", "test-access-token");
    sessionStorage.setItem("timewise.auth.expires_at", "4102444800000");
  });
  await page.clock.setFixedTime(NOW);

  await page.route("**/api/v1/**", (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const json = (body, status = 200) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

    if (path === "/api/v1/analytics/reminder-preferences") {
      if (request.method() === "PUT") {
        saved = JSON.parse(request.postData() || "{}");
      }
      return json(saved);
    }
    if (path === "/api/v1/planning/plans/latest") return json(plan);
    if (path === "/api/v1/scheduling-inputs/tasks") return json(tasks);
    if (path === "/api/v1/courses") return json([]);
    return route.abort();
  });
}

const reminders = (page) => page.getByTestId("study-reminder");

test("FA3 reminders: a block inside the lead time shows a banner on every page", async ({ page }) => {
  await setup(page);
  await page.goto("/#/");

  await expect(reminders(page)).toHaveCount(1);
  await expect(reminders(page)).toContainText("Capstone report starts in 20 minutes");
  await expect(reminders(page)).toContainText(/10:20\sAM – 11:20\sAM/);

  await page.getByRole("link", { name: "Courses", exact: true }).click();
  await expect(reminders(page)).toHaveCount(1);
});

test("FA3 reminders: no banner when the block is outside the lead time", async ({ page }) => {
  await setup(page, { lead_time_minutes: 15 });
  await page.goto("/#/");
  await expect(page.getByRole("navigation", { name: "Main navigation" })).toBeVisible();
  await expect(reminders(page)).toHaveCount(0);
});

test("FA3 reminders: no banner when in-app reminders are off", async ({ page }) => {
  await setup(page, { in_app_enabled: false });
  await page.goto("/#/");
  await expect(page.getByRole("navigation", { name: "Main navigation" })).toBeVisible();
  await expect(reminders(page)).toHaveCount(0);
});

test("FA3 reminders: dismissing hides the banner and survives a reload", async ({ page }) => {
  await setup(page);
  await page.goto("/#/");
  await page.getByRole("button", { name: "Dismiss reminder for Capstone report" }).click();
  await expect(reminders(page)).toHaveCount(0);

  await page.reload();
  await expect(page.getByRole("navigation", { name: "Main navigation" })).toBeVisible();
  await expect(reminders(page)).toHaveCount(0);
});

test("FA3 reminders: saving settings updates the banner immediately", async ({ page }) => {
  await setup(page, { lead_time_minutes: 15 });
  await page.goto("/#/analytics");
  await expect(reminders(page)).toHaveCount(0);

  await page.getByRole("button", { name: "Reminder Settings", exact: true }).click();
  await page.getByLabel("Notification lead time").selectOption("30");
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(reminders(page)).toHaveCount(1);

  await page.getByLabel("In-app banner").uncheck();
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(reminders(page)).toHaveCount(0);
});

test("FA3 reminders: an API failure shows no banner and no error", async ({ page }) => {
  await setup(page);
  await page.route("**/api/v1/analytics/reminder-preferences", (route) =>
    route.fulfill({ status: 500, json: { detail: "boom" } }),
  );
  await page.goto("/#/courses");
  await expect(page.getByRole("navigation", { name: "Main navigation" })).toBeVisible();
  await expect(reminders(page)).toHaveCount(0);
});
