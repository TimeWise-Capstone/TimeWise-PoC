import { test, expect } from "@playwright/test";

const COURSE_IDS = {
  theory: "11111111-1111-4111-8111-111111111111",
  cloud: "22222222-2222-4222-8222-222222222222",
};

test.beforeEach(async ({ page }) => {
  const fixtures = new Map([
    ["/api/v1/courses", [
      {
        id: COURSE_IDS.theory,
        code: "INFO 47546",
        name: "Theory of Computation",
        term: "Fall 2026",
      },
      {
        id: COURSE_IDS.cloud,
        code: "INFO 49971",
        name: "Cloud Economics",
        term: "Fall 2026",
      },
    ]],
    ["/api/v1/scheduling-inputs/tasks", []],
    ["/api/v1/scheduling-inputs/availability", []],
    ["/api/v1/scheduling-inputs/commitments", []],
  ]);

  await page.route("**/api/v1/**", (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    const method = request.method();

    if (method === "GET" && fixtures.has(pathname)) {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(fixtures.get(pathname)),
      });
    }

    if (method === "GET" && pathname === "/api/v1/planning/plans/latest") {
      return route.fulfill({
        status: 404,
        contentType: "application/json",
        body: JSON.stringify({ detail: "Study plan not found." }),
      });
    }

    // Allow only the stateless demonstration scheduler.
    if (
      method === "POST" &&
      pathname === "/api/v1/demo/planning/generate"
    ) {
      return route.continue();
    }

    // Block unexpected API calls, including database writes.
    return route.abort();
  });
});

function futureLocalDate(daysAhead = 2) {
  const now = new Date();
  const date = new Date(
    now.getFullYear(),
    now.getMonth(),
    now.getDate() + daysAhead,
  );
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

async function fillTask(entry, { course, title, date, weight }) {
  await entry.getByRole("combobox", { name: "Course" }).selectOption(course);
  await entry.getByRole("textbox", { name: "Task title" }).fill(title);
  await entry.getByLabel("Deadline").fill(`${date}T15:00`);
  await entry.getByLabel("Grade weight (%)").fill(String(weight));
  await entry.getByLabel("Estimated effort (minutes)").fill("180");
  await entry.getByLabel("Remaining effort (minutes)").fill("90");
  await entry.getByLabel("Difficulty (1–5)").fill("3");
}

test("student gets a real, conflict-free, explainable study plan @live", async ({
  page,
}) => {
  test.skip(
    process.env.TIMEWISE_LIVE_API !== "1",
    "Set TIMEWISE_LIVE_API=1 and start FastAPI on port 8000 to run the live API test.",
  );

  const date = futureLocalDate();
  await page.goto("/#/study-plan");
  await page.getByRole("button", { name: "Add Task" }).click();
  await page.getByRole("button", { name: "Add Task" }).click();
  await page.getByRole("button", { name: "Add Availability" }).click();
  await page.getByRole("button", { name: "Add Commitment" }).click();

  const entries = page.locator(".tw-entry");
  await fillTask(entries.nth(0), {
    course: COURSE_IDS.theory,
    title: "Prepare for Midterm",
    date,
    weight: 90,
  });
  await fillTask(entries.nth(1), {
    course: COURSE_IDS.cloud,
    title: "Complete Lab Report",
    date,
    weight: 25,
  });

  await entries.nth(2).getByLabel("Available from").fill(`${date}T09:00`);
  await entries.nth(2).getByLabel("Available until").fill(`${date}T12:00`);
  await entries
    .nth(3)
    .getByRole("textbox", { name: "Commitment title" })
    .fill("Lecture");
  await entries.nth(3).getByLabel("Starts").fill(`${date}T10:00`);
  await entries.nth(3).getByLabel("Ends").fill(`${date}T11:00`);
  await expect(
    entries.nth(3).getByRole("checkbox", { name: /Confirmed/ }),
  ).toBeChecked();

  const [response] = await Promise.all([
    page.waitForResponse(
      (item) =>
        item.request().method() === "POST" &&
        item.url().includes("/api/v1/demo/planning/generate"),
    ),
    page.getByRole("button", { name: "Generate Study Plan" }).click(),
  ]);

  expect(response.status()).toBe(200);
  const actual = await response.json();
  expect(actual.priorities).toHaveLength(2);
  expect(actual.blocks).toHaveLength(3);
  expect(actual.total_scheduled_minutes).toBe(120);
  expect(
    actual.allocations.reduce((sum, item) => sum + item.unallocated_minutes, 0),
  ).toBe(60);
  expect(actual.priorities[0].contributions).toHaveLength(5);

  const lectureStart = new Date(`${date}T10:00`).getTime();
  const lectureEnd = new Date(`${date}T11:00`).getTime();
  for (const block of actual.blocks) {
    const start = new Date(block.interval.start_at).getTime();
    const end = new Date(block.interval.end_at).getTime();
    expect(end <= lectureStart || start >= lectureEnd).toBeTruthy();
  }

  await expect(
    page.locator('[aria-label="Generated study plan"]'),
  ).toBeVisible();
  await expect(page.locator(".tp-task-title")).toHaveText([
    "Prepare for Midterm",
    "Complete Lab Report",
  ]);
  await expect(page.locator(".tp-block")).toHaveCount(3);
  await expect(page.getByText("Partially scheduled")).toBeVisible();

  await page.getByRole("button", { name: "Why this?" }).first().click();
  await expect(page.locator(".tw-factor-row")).toHaveCount(5);
});

test("student can revise remaining effort above the original estimate @live", async ({
  page,
}) => {
  test.skip(
    process.env.TIMEWISE_LIVE_API !== "1",
    "Requires the running FastAPI backend.",
  );

  const date = futureLocalDate();

  await page.goto("/#/study-plan");

  await page.getByRole("button", { name: "Add Task" }).click();
  await page.getByRole("button", { name: "Add Availability" }).click();

  const entries = page.locator(".tw-entry");

  await fillTask(entries.nth(0), {
    course: COURSE_IDS.theory,
    title: "Revised Study Estimate",
    date,
    weight: 25,
  });

  // Original estimate is 180 minutes.
  // The student now expects 240 minutes of remaining work.
  await entries.nth(0).getByLabel("Remaining effort (minutes)").fill("240");

  await entries.nth(1).getByLabel("Available from").fill(`${date}T09:00`);

  await entries.nth(1).getByLabel("Available until").fill(`${date}T15:00`);

  const [response] = await Promise.all([
    page.waitForResponse(
      (item) =>
        item.request().method() === "POST" &&
        item.url().includes("/api/v1/demo/planning/generate"),
    ),
    page.getByRole("button", { name: "Generate Study Plan" }).click(),
  ]);

  expect(response.status()).toBe(200);

  const result = await response.json();

  expect(result.total_scheduled_minutes).toBe(240);
  expect(result.allocations[0].unallocated_minutes).toBe(0);

  await expect(
    page.locator('[aria-label="Generated study plan"]'),
  ).toBeVisible();
});
