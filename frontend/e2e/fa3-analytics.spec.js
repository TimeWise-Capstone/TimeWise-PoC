import { test, expect } from "@playwright/test";

// FA3 analytics endpoints feed the Priority Dashboard's Progress stats
// and the reminder-settings panel. These tests use a mocked analytics
// API so the dashboard assertions don't depend on a running backend.

test.use({ timezoneId: "America/Toronto", locale: "en-US" });

async function seedAuthSession(page) {
  await page.addInitScript(() => {
    const oneHour = 60 * 60 * 1000;
    sessionStorage.setItem("timewise.auth.access_token", "test-access-token");
    sessionStorage.setItem(
      "timewise.auth.expires_at",
      String(Date.now() + oneHour),
    );
  });
}

const adherence = {
  scheduled_minutes: 360,
  consumed_minutes: 240,
  adherence_ratio: 0.6667,
  completed_tasks: 2,
  total_tasks: 5,
};

const streak = {
  current_day_streak: 3,
  longest_day_streak: 7,
  streak_window_days: 30,
};

const timeSummary = {
  planned_total_minutes: 600,
  actual_total_minutes: 240,
  remaining_total_minutes: 360,
  on_track: true,
};

const recovery = {
  plan_generated_at: "2026-11-30T18:00:00Z",
  has_reconciled_effort: true,
  plan_is_stale: true,
};

const prefs = {
  lead_time_minutes: 30,
  in_app_enabled: true,
  email_summary_enabled: false,
  push_enabled: false,
};

async function stubAnalyticsApi(page) {
  await page.route("**/api/v1/analytics/plan-adherence", (route) =>
    route.fulfill({ json: adherence }),
  );
  await page.route("**/api/v1/analytics/study-streak", (route) =>
    route.fulfill({ json: streak }),
  );
  await page.route("**/api/v1/analytics/study-time-summary", (route) =>
    route.fulfill({ json: timeSummary }),
  );
  await page.route("**/api/v1/analytics/recovery-notice", (route) =>
    route.fulfill({ json: recovery }),
  );
  await page.route(
    "**/api/v1/analytics/reminder-preferences",
    async (route) => {
      if (route.request().method() === "PUT") {
        const body = JSON.parse(route.request().postData() || "{}");
        route.fulfill({ json: body });
        return;
      }
      route.fulfill({ json: prefs });
    },
  );
  // The rest of the dashboard calls planningApi; empty responses are
  // enough here because this suite focuses on the analytics widgets.
  await page.route("**/api/v1/courses", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/v1/scheduling-inputs/tasks", (route) =>
    route.fulfill({ json: [] }),
  );
  await page.route("**/api/v1/planning/plans/latest", (route) =>
    route.fulfill({ status: 404, json: { detail: "no plan" } }),
  );
}

test("dashboard shows adherence, streak and actual study time", async ({ page }) => {
  await seedAuthSession(page);
  await stubAnalyticsApi(page);
  await page.goto("/#/analytics");

  await expect(page.getByText("Plan Adherence")).toBeVisible();
  await expect(page.getByText("67%")).toBeVisible();
  await expect(page.getByText("2 / 5 tasks complete")).toBeVisible();

  await expect(page.getByText("Current Streak")).toBeVisible();
  await expect(page.getByText("3d")).toBeVisible();

  await expect(page.getByText("Actual vs Planned")).toBeVisible();
  await expect(page.getByText("4h / 10h")).toBeVisible();
});

test("adaptive recovery notice appears when plan is stale", async ({ page }) => {
  await seedAuthSession(page);
  await stubAnalyticsApi(page);
  await page.goto("/#/analytics");

  await expect(
    page.getByText(/study plan was generated on/i),
  ).toBeVisible();
});

test("reminder preferences load and save to the backend", async ({ page }) => {
  await seedAuthSession(page);
  await stubAnalyticsApi(page);
  await page.goto("/#/analytics");

  await page.getByRole("button", { name: "Reminder Settings" }).click();
  const leadTime = page.getByLabel("Notification lead time");
  await expect(leadTime).toHaveValue("30");

  await leadTime.selectOption("60");
  await page.getByRole("button", { name: "Save preferences" }).click();

  await expect(page.getByText("Preferences saved.")).toBeVisible();
});
