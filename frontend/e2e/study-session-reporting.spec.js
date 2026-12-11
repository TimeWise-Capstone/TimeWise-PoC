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


const COURSE = "11111111-1111-4111-8111-111111111111";
const TASK = "22222222-2222-4222-8222-222222222222";
const PLAN = "33333333-3333-4333-8333-333333333333";
const REVISION = "55555555-5555-4555-8555-555555555551";
const BLOCKS = [
  "44444444-4444-4444-8444-444444444441",
  "44444444-4444-4444-8444-444444444442",
  "44444444-4444-4444-8444-444444444443",
];

const REPORTS_PATH = `/api/v1/planning/revisions/${REVISION}/reports`;

function reportPath(blockId) {
  return `/api/v1/planning/revisions/${REVISION}/blocks/${blockId}/report`;
}

function makeReport(blockId, outcome, completed) {
  return {
    revision_id: REVISION,
    plan_id: PLAN,
    block_id: blockId,
    outcome,
    planned_minutes: 60,
    completed_minutes: completed,
    unfinished_minutes: 60 - completed,
    reported_at: "2026-11-24T15:00:00Z",
  };
}

const blocks = BLOCKS.map((id, index) => ({
  id,
  task_id: TASK,
  duration_minutes: 60,
  interval: {
    start_at: `2026-11-24T0${index + 9}:00:00Z`,
    end_at: `2026-11-24T${index + 10}:00:00Z`,
  },
}));

// Replace the first interval's 09:00 formatting explicitly.
blocks[0].interval.start_at = "2026-11-24T09:00:00Z";

const savedPlan = {
  plan_id: PLAN,
  evaluated_at: "2026-11-24T08:00:00Z",
  explanation_available: true,
  total_scheduled_minutes: 60,
  priorities: [{
    rank: 1,
    task_id: TASK,
    total_score: "73.00",
    available_minutes_before_deadline: 180,
    capacity_shortfall_minutes: 0,
    contributions: [{
      factor: "deadline",
      points: "28",
      reason: "Previously saved explanation.",
    }],
  }],
  allocations: [{
    task_id: TASK,
    allocated_minutes: 60,
    unallocated_minutes: 30,
  }],
  blocks: [blocks[0]],
};

function respond(route, status, body) {
  return route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

async function mockApi(page, options = {}) {
  const requests = [];
  const writes = [];
  let storedReports = [...(options.initialReports ?? [])];

  const fixture = {
    "/api/v1/courses": [{
      id: COURSE,
      code: "INFO 49635",
      name: "Capstone Project",
      term: "Fall 2026",
    }],
    "/api/v1/scheduling-inputs/tasks": [{
      id: TASK,
      course_id: COURSE,
      title: "Example saved task",
      due_at: "2026-11-25T18:00:00Z",
      weight_percent: 25,
      estimated_effort_minutes: 90,
      remaining_effort_minutes: 90,
      difficulty: 3,
      source_assessment_id: null,
    }],
    "/api/v1/scheduling-inputs/availability": [],
    "/api/v1/scheduling-inputs/commitments": [],
  };

  await page.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const method = request.method();

    requests.push({ path, method });

    if (method === "PUT" && BLOCKS.some(
      (blockId) => path === reportPath(blockId)
    )) {
      const blockId = BLOCKS.find(
        (id) => path === reportPath(id),
      );

      const payload = request.postDataJSON();

      writes.push({ path, method, payload });

      if (options.conflict) {
        storedReports = [
          makeReport(blockId, "missed", 0),
        ];

        return respond(route, 409, {
          detail: "A different report already exists for this block.",
        });
      }

      if (options.failOnce && writes.length === 1) {
        return respond(route, 503, {
          detail: "Reporting temporarily unavailable.",
        });
      }

      const saved = {
        ...makeReport(
          blockId,
          payload.outcome,
          payload.completed_minutes,
        ),
        reported_at: payload.reported_at,
      };

      storedReports.push(saved);
      return respond(route, 200, saved);
    }

    // Only the progress-report endpoint permits writes.
    if (method !== "GET") {
      return respond(route, 405, {
        detail: "Unexpected application write.",
      });
    }

    if (path === "/api/v1/planning/plans/latest") {
      return respond(route, 200, savedPlan);
    }

    if (path === `/api/v1/planning/plans/${PLAN}/revisions`) {
      return respond(route, 200, {
        plan_id: PLAN,
        revisions: [{
          revision_id: REVISION,
          revision_number: 1,
          generated_at: "2026-11-24T08:00:00Z",
          recorded_at: "2026-11-24T08:00:00Z",
          is_latest: true,
          snapshot_present: true,
        }],
      });
    }

    if (path === `/api/v1/planning/revisions/${REVISION}`) {
      return respond(route, 200, {
        plan_id: PLAN,
        revision_id: REVISION,
        revision_number: 1,
        generated_at: "2026-11-24T08:00:00Z",
        snapshot_present: true,
        blocks,
      });
    }

    if (path === REPORTS_PATH) {
      return respond(route, 200, {
        revision_id: REVISION,
        reports: storedReports,
      });
    }

    if (Object.hasOwn(fixture, path)) {
      return respond(route, 200, fixture[path]);
    }

    return respond(route, 404, {
      detail: `Unexpected API request: ${path}`,
    });
  });

  return { requests, writes };
}

async function openProgress(page, options = {}) {
  const trace = await mockApi(page, options);

  await page.goto("/#/study-plan");

  await expect(
    page.getByText("Recovered saved study plan", {
      exact: false,
    }),
  ).toBeVisible();

  const history = page.getByRole("region", {
    name: "Study plan history",
  });

  await history.getByRole("button", {
    name: "View plan history",
  }).click();

  await history.getByRole("button", {
    name: "Revision 1 (Latest)",
  }).click();

  const progress = page.getByRole("region", {
    name: "Study session progress",
  });

  await progress.getByRole("button", {
    name: "Review session progress",
  }).click();

  const rows = progress.getByRole("list", {
    name: "Recorded study session progress",
  }).locator("li");

  await expect(rows).toHaveCount(3);

  return { ...trace, progress, rows };
}

async function selectOutcome(row, outcome) {
  await row.getByRole("button", {
    name: "Report progress",
  }).click();

  const form = row.getByRole("group", {
    name: `Report study session ${BLOCKS[0]}`,
  });

  await form.getByRole("combobox", {
    name: "Session outcome",
  }).selectOption(outcome);

  return form;
}

function assertOnlyReportWrites(requests) {
  const mutations = requests.filter(
    (request) => request.method !== "GET",
  );

  for (const mutation of mutations) {
    expect(mutation.method).toBe("PUT");
    expect(BLOCKS.some(
      (id) => mutation.path === reportPath(id),
    )).toBe(true);
  }
}

test("submission needs review and confirmation; cancel writes nothing", async ({ page }) => {
  const { progress, rows, requests, writes } =
    await openProgress(page);

  const form = await selectOutcome(rows.nth(0), "completed");

  expect(writes).toHaveLength(0);

  await form.getByRole("button", {
    name: "Review report",
  }).click();

  await expect(form.getByRole("group", {
    name: "Report confirmation",
  })).toBeVisible();

  expect(writes).toHaveLength(0);

  await form.getByRole("button", {
    name: "Cancel report",
  }).click();

  await expect(form).toHaveCount(0);
  await expect(rows.nth(0)).toContainText("Unreported");

  expect(writes).toHaveLength(0);
  assertOnlyReportWrites(requests);
  await expect(progress).toBeVisible();
});

test("completed submission saves 60 minutes once", async ({ page }) => {
  const { rows, progress, requests, writes } =
    await openProgress(page);

  const form = await selectOutcome(rows.nth(0), "completed");

  await form.getByRole("button", {
    name: "Review report",
  }).click();

  await form.getByRole("button", {
    name: "Confirm and save report",
  }).click();

  await expect(rows.nth(0)).toContainText(
    "Completed: 60 of 60 min completed",
  );

  await expect(progress).toContainText(
    "Your saved plan was not changed.",
  );

  expect(writes).toHaveLength(1);
  expect(writes[0].path).toBe(reportPath(BLOCKS[0]));
  expect(writes[0].payload.outcome).toBe("completed");
  expect(writes[0].payload.completed_minutes).toBe(60);

  expect(
    Number.isNaN(Date.parse(writes[0].payload.reported_at)),
  ).toBe(false);

  expect(Object.keys(writes[0].payload).sort()).toEqual([
    "completed_minutes",
    "outcome",
    "reported_at",
  ]);

  await expect(rows.nth(0).getByRole("button", {
    name: "Report progress",
  })).toHaveCount(0);

  assertOnlyReportWrites(requests);
});

test("partial progress rejects invalid minutes before submission", async ({ page }) => {
  const { rows, requests, writes } = await openProgress(page);

  const form = await selectOutcome(
    rows.nth(0),
    "partially_completed",
  );

  const minutes = form.getByRole("spinbutton", {
    name: "Completed minutes",
  });

  for (const invalid of ["0", "60", "1.5"]) {
    await minutes.fill(invalid);

    await form.getByRole("button", {
      name: "Review report",
    }).click();

    await expect(form.getByRole("alert")).toContainText(
      "Choose a valid outcome and completed-minute count.",
    );

    expect(writes).toHaveLength(0);
  }

  await minutes.fill("25");

  await form.getByRole("button", {
    name: "Review report",
  }).click();

  await form.getByRole("button", {
    name: "Confirm and save report",
  }).click();

  await expect(rows.nth(0)).toContainText(
    "Partially completed: 25 of 60 min completed",
  );

  expect(writes).toHaveLength(1);
  expect(writes[0].payload.outcome).toBe(
    "partially_completed",
  );
  expect(writes[0].payload.completed_minutes).toBe(25);

  assertOnlyReportWrites(requests);
});

test("missed sessions submit exactly zero minutes", async ({ page }) => {
  const { rows, writes, requests } = await openProgress(page);

  const form = await selectOutcome(rows.nth(0), "missed");

  await form.getByRole("button", {
    name: "Review report",
  }).click();

  await form.getByRole("button", {
    name: "Confirm and save report",
  }).click();

  await expect(rows.nth(0)).toContainText(
    "Missed: 0 of 60 min completed",
  );

  expect(writes).toHaveLength(1);
  expect(writes[0].payload.outcome).toBe("missed");
  expect(writes[0].payload.completed_minutes).toBe(0);

  assertOnlyReportWrites(requests);
});

test("previously recorded blocks cannot be overwritten from the UI", async ({ page }) => {
  const { rows, writes, requests } = await openProgress(page, {
    initialReports: [
      makeReport(BLOCKS[0], "completed", 60),
    ],
  });

  await expect(rows.nth(0)).toContainText("Completed:");

  await expect(rows.nth(0).getByRole("button", {
    name: "Report progress",
  })).toHaveCount(0);

  await expect(rows.nth(1).getByRole("button", {
    name: "Report progress",
  })).toBeVisible();

  expect(writes).toHaveLength(0);
  assertOnlyReportWrites(requests);
});

test("HTTP 409 keeps the error visible and permits reloading reports", async ({ page }) => {
  const { rows, progress, writes, requests } =
    await openProgress(page, { conflict: true });

  const form = await selectOutcome(rows.nth(0), "completed");

  await form.getByRole("button", {
    name: "Review report",
  }).click();

  await form.getByRole("button", {
    name: "Confirm and save report",
  }).click();

  await expect(form.getByRole("alert")).toContainText(
    "A different report already exists for this block.",
  );

  expect(writes).toHaveLength(1);

  await form.getByRole("button", {
    name: "Reload saved reports",
  }).click();

  await expect(rows.nth(0)).toContainText(
    "Missed: 0 of 60 min completed",
  );

  await expect(rows.nth(0).getByRole("button", {
    name: "Report progress",
  })).toHaveCount(0);

  expect(writes).toHaveLength(1);
  await expect(progress).toBeVisible();
  assertOnlyReportWrites(requests);
});

test("temporary server failure preserves the exact report for retry", async ({ page }) => {
  const { rows, writes, requests } =
    await openProgress(page, { failOnce: true });

  const form = await selectOutcome(rows.nth(0), "completed");

  await form.getByRole("button", {
    name: "Review report",
  }).click();

  await form.getByRole("button", {
    name: "Confirm and save report",
  }).click();

  await expect(form.getByRole("alert")).toContainText(
    "Reporting temporarily unavailable.",
  );

  expect(writes).toHaveLength(1);

  const originalPayload = structuredClone(writes[0].payload);

  await form.getByRole("button", {
    name: "Confirm and save report",
  }).click();

  await expect(rows.nth(0)).toContainText(
    "Completed: 60 of 60 min completed",
  );

  expect(writes).toHaveLength(2);
  expect(writes[1].payload).toEqual(originalPayload);

  assertOnlyReportWrites(requests);
});
