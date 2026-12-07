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


const COURSE = {
  id: "11111111-1111-4111-8111-111111111111",
  code: "M8TEST101",
  name: "M8 Persistence Test",
  term: "Fall 2026",
};

function respond(route, data) {
  return route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify(data),
  });
}

async function mockBackend(page) {
  const tasks = new Map();
  const availability = new Map();
  const commitments = new Map();

  // Reject any unexpected API request instead of reaching PostgreSQL.
  await page.route("**/api/v1/**", (route) => route.abort());

  // A first-time student has no saved plan. Do not reach real PostgreSQL.
  await page.route("**/api/v1/planning/plans/latest", (route) =>
    route.fulfill({
      status: 404,
      contentType: "application/json",
      body: JSON.stringify({ detail: "Study plan not found." }),
    }),
  );

  await page.route("**/api/v1/courses", (route) => respond(route, [COURSE]));

  // FA1 now loads assessments alongside courses.
  await page.route("**/api/v1/courses/*/assessments", (route) =>
    respond(route, []),
  );

  await page.route("**/api/v1/scheduling-inputs/tasks", (route) =>
    respond(route, [...tasks.values()]),
  );

  await page.route("**/api/v1/scheduling-inputs/tasks/*", (route) => {
    expect(route.request().method()).toBe("PUT");

    const id = route.request().url().split("/").pop();
    const body = route.request().postDataJSON();

    expect(body.course_id).toBe(COURSE.id);

    const record = { ...body, id };
    tasks.set(id, record);

    return respond(route, record);
  });

  await page.route("**/api/v1/scheduling-inputs/availability", (route) =>
    respond(route, [...availability.values()]),
  );

  await page.route("**/api/v1/scheduling-inputs/availability/*", (route) => {
    expect(route.request().method()).toBe("PUT");

    const id = route.request().url().split("/").pop();
    const body = route.request().postDataJSON();

    expect(body.interval.start_at).toBeTruthy();
    expect(body.interval.end_at).toBeTruthy();

    const record = { ...body, id };
    availability.set(id, record);

    return respond(route, record);
  });

  await page.route("**/api/v1/scheduling-inputs/commitments", (route) =>
    respond(route, [...commitments.values()]),
  );

  await page.route("**/api/v1/scheduling-inputs/commitments/*", (route) => {
    expect(route.request().method()).toBe("PUT");

    const id = route.request().url().split("/").pop();
    const body = route.request().postDataJSON();

    expect(body.title.trim()).not.toBe("");
    expect(body.interval.start_at).toBeTruthy();
    expect(body.interval.end_at).toBeTruthy();
    expect(typeof body.confirmed).toBe("boolean");

    const record = { ...body, id };
    commitments.set(id, record);

    return respond(route, record);
  });

  return { tasks, availability, commitments };
}

test("M8.1: Academic Intake loads persisted courses", async ({ page }) => {
  await mockBackend(page);

  await page.goto("/#/courses");

  await expect(
    page.getByRole("heading", { name: "Courses & Assessments" }),
  ).toBeVisible();

  await expect(
    page.getByRole("heading", {
      name: "M8TEST101 — M8 Persistence Test",
    }),
  ).toBeVisible();

  await page.reload();

  await expect(
    page.getByRole("heading", {
      name: "M8TEST101 — M8 Persistence Test",
    }),
  ).toBeVisible();
});

test("M8.2: academic task saves and updates without duplication", async ({
  page,
}) => {
  const backend = await mockBackend(page);

  await page.goto("/#/study-plan");

  await page.getByRole("button", { name: "Add Task" }).click();

  const task = page.locator(".tw-entry").first();

  await task.getByRole("combobox", { name: "Course" }).selectOption(COURSE.id);

  await task
    .getByRole("textbox", { name: "Task title" })
    .fill("Playwright Test Task");

  await task.getByLabel("Deadline").fill("2026-11-13T18:00");

  await task.getByLabel("Grade weight (%)").fill("20");
  await task.getByLabel("Estimated effort (minutes)").fill("180");
  await task.getByLabel("Remaining effort (minutes)").fill("120");
  await task.getByLabel("Difficulty (1–5)").fill("3");

  await task.getByRole("button", { name: "Save Task" }).click();

  await expect(
    task.getByRole("button", { name: "Save Changes" }),
  ).toBeVisible();

  await expect(task.getByRole("combobox", { name: "Course" })).toBeDisabled();

  expect(backend.tasks.size).toBe(1);

  const taskId = [...backend.tasks.keys()][0];

  await page.reload();

  await expect(page.getByRole("textbox", { name: "Task title" })).toHaveValue(
    "Playwright Test Task",
  );

  await page
    .getByRole("textbox", { name: "Task title" })
    .fill("Playwright Test Task Updated");

  await page.getByRole("button", { name: "Save Changes" }).click();

  await expect
    .poll(() => backend.tasks.get(taskId)?.title)
    .toBe("Playwright Test Task Updated");

  expect(backend.tasks.size).toBe(1);

  await page.reload();

  await expect(page.getByRole("textbox", { name: "Task title" })).toHaveValue(
    "Playwright Test Task Updated",
  );

  await expect(page.getByRole("button", { name: "Remove Draft" })).toHaveCount(
    0,
  );
});

test("M8.2: availability saves and updates without duplication", async ({
  page,
}) => {
  const backend = await mockBackend(page);

  await page.goto("/#/study-plan");

  await page.getByRole("button", { name: "Add Availability" }).click();

  await page.getByLabel("Available from").fill("2026-11-12T18:00");

  await page.getByLabel("Available until").fill("2026-11-12T20:00");

  await page.getByRole("button", { name: "Save Availability" }).click();

  await expect(
    page.getByRole("button", { name: "Save Changes" }),
  ).toBeVisible();

  expect(backend.availability.size).toBe(1);

  const windowId = [...backend.availability.keys()][0];

  await page.reload();

  await expect(page.getByLabel("Available until")).toHaveValue(
    "2026-11-12T20:00",
  );

  await page.getByLabel("Available until").fill("2026-11-12T20:01");

  await page.getByRole("button", { name: "Save Changes" }).click();

  const expectedEndUtc = await page.evaluate(() =>
    new Date("2026-11-12T20:01").toISOString(),
  );

  await expect
    .poll(() => backend.availability.get(windowId)?.interval.end_at)
    .toBe(expectedEndUtc);

  await page.reload();

  await expect(page.getByLabel("Available until")).toHaveValue(
    "2026-11-12T20:01",
  );

  expect(backend.availability.size).toBe(1);

  await expect(page.getByRole("button", { name: "Remove Draft" })).toHaveCount(
    0,
  );
});

test("M8.2: commitment saves and updates without duplication", async ({
  page,
}) => {
  const backend = await mockBackend(page);

  await page.goto("/#/study-plan");

  await page.getByRole("button", { name: "Add Commitment" }).click();

  const commitment = page.locator(".tw-entry").filter({
    has: page.getByRole("textbox", { name: "Commitment title" }),
  });

  await commitment
    .getByRole("textbox", {
      name: "Commitment title",
    })
    .fill("Playwright Work Shift");

  await commitment.getByLabel("Starts").fill("2026-11-12T15:00");
  await commitment.getByLabel("Ends").fill("2026-11-12T17:00");

  await expect(
    commitment.getByRole("checkbox", { name: /Confirmed/ }),
  ).toBeChecked();

  await commitment
    .getByRole("button", {
      name: "Save Commitment",
    })
    .click();

  await expect(
    commitment.getByRole("button", { name: "Save Changes" }),
  ).toBeVisible();

  expect(backend.commitments.size).toBe(1);

  const commitmentId = [...backend.commitments.keys()][0];

  expect(backend.commitments.get(commitmentId).confirmed).toBe(true);

  await page.reload();

  const reloaded = page.locator(".tw-entry").filter({
    has: page.getByRole("textbox", { name: "Commitment title" }),
  });

  await expect(
    reloaded.getByRole("textbox", { name: "Commitment title" }),
  ).toHaveValue("Playwright Work Shift");

  await reloaded
    .getByRole("textbox", {
      name: "Commitment title",
    })
    .fill("Playwright Work Shift Updated");

  await reloaded
    .getByRole("checkbox", {
      name: /Confirmed/,
    })
    .uncheck();

  await reloaded.getByLabel("Ends").fill("2026-11-12T17:15");

  const expectedEndUtc = await page.evaluate(() =>
    new Date("2026-11-12T17:15").toISOString(),
  );

  await reloaded
    .getByRole("button", {
      name: "Save Changes",
    })
    .click();

  await expect
    .poll(() => backend.commitments.get(commitmentId)?.title)
    .toBe("Playwright Work Shift Updated");

  await expect
    .poll(() => backend.commitments.get(commitmentId)?.confirmed)
    .toBe(false);

  await expect
    .poll(() => backend.commitments.get(commitmentId)?.interval.end_at)
    .toBe(expectedEndUtc);

  expect(backend.commitments.size).toBe(1);

  await page.reload();

  const saved = page.locator(".tw-entry").filter({
    has: page.getByRole("textbox", { name: "Commitment title" }),
  });

  await expect(
    saved.getByRole("textbox", { name: "Commitment title" }),
  ).toHaveValue("Playwright Work Shift Updated");

  await expect(
    saved.getByRole("checkbox", { name: /Confirmed/ }),
  ).not.toBeChecked();

  await expect(saved.getByLabel("Ends")).toHaveValue("2026-11-12T17:15");

  await expect(saved.getByRole("button", { name: "Remove Draft" })).toHaveCount(
    0,
  );
});
