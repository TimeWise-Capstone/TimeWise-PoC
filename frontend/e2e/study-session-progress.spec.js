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
const PLAN_ID = "33333333-3333-4333-8333-333333333333";

const REVISION_1 = "55555555-5555-4555-8555-555555555551";
const REVISION_2 = "55555555-5555-4555-8555-555555555552";

const BLOCK_1 = "44444444-4444-4444-8444-444444444441";
const BLOCK_2 = "44444444-4444-4444-8444-444444444442";
const BLOCK_3 = "44444444-4444-4444-8444-444444444443";
const BLOCK_4 = "44444444-4444-4444-8444-444444444444";
const BLOCK_5 = "44444444-4444-4444-8444-444444444445";

function makeBlock(id, hour, durationMinutes = 60) {
  const start = new Date(
    Date.UTC(2026, 10, 24, hour, 0, 0),
  );

  const end = new Date(
    start.getTime() + durationMinutes * 60_000,
  );

  return {
    id,
    task_id: TASK_ID,
    interval: {
      start_at: start.toISOString(),
      end_at: end.toISOString(),
    },
    duration_minutes: durationMinutes,
  };
}

const originalBlocks = [
  makeBlock(BLOCK_1, 9),
  makeBlock(BLOCK_2, 10),
  makeBlock(BLOCK_3, 11),
  makeBlock(BLOCK_4, 12, 30),
];

const updatedBlocks = [
  makeBlock(BLOCK_5, 13),
];

const savedPlan = {
  plan_id: PLAN_ID,
  evaluated_at: "2026-11-24T08:00:00Z",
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
      reason: "Previously saved explanation.",
    }],
  }],
  allocations: [{
    task_id: TASK_ID,
    allocated_minutes: 60,
    unallocated_minutes: 30,
  }],
  blocks: [updatedBlocks[0]],
};

const revisionListing = {
  plan_id: PLAN_ID,
  revisions: [
    {
      revision_id: REVISION_2,
      revision_number: 2,
      generated_at: "2026-11-24T08:00:00Z",
      recorded_at: "2026-11-24T08:00:00Z",
      is_latest: true,
      snapshot_present: true,
    },
    {
      revision_id: REVISION_1,
      revision_number: 1,
      generated_at: "2026-11-23T08:00:00Z",
      recorded_at: "2026-11-23T08:00:00Z",
      is_latest: false,
      snapshot_present: true,
    },
  ],
};

function archivedRevision(revisionId, number, blocks) {
  return {
    plan_id: PLAN_ID,
    revision_id: revisionId,
    revision_number: number,
    generated_at: "2026-11-24T08:00:00Z",
    snapshot_present: true,
    blocks,
  };
}

function report(
  revisionId,
  blockId,
  outcome,
  planned,
  completed,
) {
  return {
    revision_id: revisionId,
    plan_id: PLAN_ID,
    block_id: blockId,
    outcome,
    planned_minutes: planned,
    completed_minutes: completed,
    unfinished_minutes: planned - completed,
    reported_at: "2026-11-24T15:00:00Z",
  };
}

const recordedProgress = [
  report(REVISION_1, BLOCK_1, "completed", 60, 60),
  report(REVISION_1, BLOCK_2, "partially_completed", 60, 25),
  report(REVISION_1, BLOCK_3, "missed", 60, 0),
];

function reportsPath(revisionId) {
  return `/api/v1/planning/revisions/${revisionId}/reports`;
}

function respond(route, status, body) {
  return route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

/**
 * All requests are intercepted.
 * Unexpected writes receive HTTP 405.
 * No real FastAPI or PostgreSQL instance is required.
 */
async function mockApi(page, options = {}) {
  const requests = [];
  const attempts = new Map();

  const fixtures = {
    "/api/v1/courses": [{
      id: COURSE_ID,
      code: "INFO 49635",
      name: "Capstone Project",
      term: "Fall 2026",
    }],
    "/api/v1/scheduling-inputs/tasks": [{
      id: TASK_ID,
      course_id: COURSE_ID,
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

    if (method !== "GET") {
      return respond(route, 405, {
        detail: "Unexpected write during read-only test.",
      });
    }

    if (path === "/api/v1/planning/plans/latest") {
      return respond(route, 200, savedPlan);
    }

    if (
      path ===
      `/api/v1/planning/plans/${PLAN_ID}/revisions`
    ) {
      return respond(route, 200, revisionListing);
    }

    if (
      path === `/api/v1/planning/revisions/${REVISION_1}`
    ) {
      return respond(
        route,
        200,
        archivedRevision(REVISION_1, 1, originalBlocks),
      );
    }

    if (
      path === `/api/v1/planning/revisions/${REVISION_2}`
    ) {
      return respond(
        route,
        200,
        archivedRevision(REVISION_2, 2, updatedBlocks),
      );
    }

    if (
      path === reportsPath(REVISION_1) ||
      path === reportsPath(REVISION_2)
    ) {
      const revisionId =
        path === reportsPath(REVISION_1)
          ? REVISION_1
          : REVISION_2;

      const count = (attempts.get(revisionId) ?? 0) + 1;
      attempts.set(revisionId, count);

      if (
        options.failOnce &&
        revisionId === REVISION_1 &&
        count === 1
      ) {
        return respond(route, 503, {
          detail: "Reports temporarily unavailable.",
        });
      }

      if (
        options.reportStatus &&
        revisionId === REVISION_1
      ) {
        return respond(route, options.reportStatus, {
          detail: "Session reports unavailable.",
        });
      }

      if (
        options.invalidReport &&
        revisionId === REVISION_1
      ) {
        return respond(route, 200, {
          revision_id: REVISION_1,
          reports: [
            report(
              REVISION_1,
              BLOCK_1,
              "completed",
              60,
              45,
            ),
          ],
        });
      }

      const reports =
        options.reportsByRevision?.[revisionId] ?? [];

      return respond(route, 200, {
        revision_id: revisionId,
        reports,
      });
    }

    if (Object.hasOwn(fixtures, path)) {
      return respond(route, 200, fixtures[path]);
    }

    return respond(route, 404, {
      detail: `Unexpected API path: ${path}`,
    });
  });

  return { requests, attempts };
}

async function openRevision(page, revisionNumber = 1) {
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
    name:
      revisionNumber === 1
        ? "Revision 1"
        : "Revision 2 (Latest)",
  }).click();

  const progress = page.getByRole("region", {
    name: "Study session progress",
  });

  await expect(progress).toBeVisible();

  return { history, progress };
}

function assertNoWrites(requests) {
  expect(
    requests.filter((item) => item.method !== "GET"),
  ).toEqual([]);
}

test(
  "M9.5.4C.2: progress loads only after student opens it",
  async ({ page }) => {
    const { requests } = await mockApi(page);
    const { progress } = await openRevision(page);

    expect(
      requests.filter((item) =>
        item.path === reportsPath(REVISION_1),
      ),
    ).toHaveLength(0);

    await progress.getByRole("button", {
      name: "Review session progress",
    }).click();

    const rows = progress.getByRole("list", {
      name: "Recorded study session progress",
    }).locator("li");

    await expect(rows).toHaveCount(4);
    await expect(rows.nth(0)).toContainText("Unreported");

    expect(
      requests.filter((item) =>
        item.path === reportsPath(REVISION_1),
      ),
    ).toHaveLength(1);

    await progress.getByRole("button", {
      name: "Hide session progress",
    }).click();

    await progress.getByRole("button", {
      name: "Review session progress",
    }).click();

    await expect(rows).toHaveCount(4);

    expect(
      requests.filter((item) =>
        item.path === reportsPath(REVISION_1),
      ),
    ).toHaveLength(1);

    assertNoWrites(requests);
  },
);

test(
  "M9.5.4C.2: all four progress states are displayed correctly",
  async ({ page }) => {
    const { requests } = await mockApi(page, {
      reportsByRevision: {
        [REVISION_1]: recordedProgress,
      },
    });

    const { progress } = await openRevision(page);

    await progress.getByRole("button", {
      name: "Review session progress",
    }).click();

    const rows = progress.getByRole("list", {
      name: "Recorded study session progress",
    }).locator("li");

    await expect(rows).toHaveCount(4);

    await expect(rows.nth(0)).toContainText(
      "Completed: 60 of 60 min completed (0 min unfinished)",
    );

    await expect(rows.nth(1)).toContainText(
      "Partially completed: 25 of 60 min completed (35 min unfinished)",
    );

    await expect(rows.nth(2)).toContainText(
      "Missed: 0 of 60 min completed (60 min unfinished)",
    );

    await expect(rows.nth(3)).toContainText("Unreported");

    assertNoWrites(requests);
  },
);

test(
  "M9.5.4C.2: no reports means unreported, never missed",
  async ({ page }) => {
    const { requests } = await mockApi(page);
    const { progress } = await openRevision(page);

    await progress.getByRole("button", {
      name: "Review session progress",
    }).click();

    const rows = progress.getByRole("list", {
      name: "Recorded study session progress",
    }).locator("li");

    await expect(rows).toHaveCount(4);

    for (let i = 0; i < 4; i++) {
      await expect(rows.nth(i)).toContainText("Unreported");
      await expect(rows.nth(i)).not.toContainText("Missed:");
    }

    assertNoWrites(requests);
  },
);

test(
  "M9.5.4C.2: reporting errors support retry",
  async ({ page }) => {
    const { requests, attempts } = await mockApi(page, {
      failOnce: true,
      reportsByRevision: {
        [REVISION_1]: recordedProgress,
      },
    });

    const { progress } = await openRevision(page);

    await progress.getByRole("button", {
      name: "Review session progress",
    }).click();

    await expect(
      progress.getByRole("alert"),
    ).toContainText("Reports temporarily unavailable.");

    await progress.getByRole("button", {
      name: "Retry reports",
    }).click();

    const rows = progress.getByRole("list", {
      name: "Recorded study session progress",
    }).locator("li");

    await expect(rows).toHaveCount(4);
    await expect(rows.nth(0)).toContainText("Completed:");

    await expect(
      progress.getByRole("alert"),
    ).toHaveCount(0);

    expect(attempts.get(REVISION_1)).toBe(2);

    assertNoWrites(requests);
  },
);

test(
  "M9.5.4C.2: inaccessible reports are not displayed",
  async ({ page }) => {
    const { requests } = await mockApi(page, {
      reportStatus: 404,
    });

    const { progress } = await openRevision(page);

    await progress.getByRole("button", {
      name: "Review session progress",
    }).click();

    await expect(
      progress.getByRole("alert"),
    ).toContainText("Session reports unavailable.");

    await expect(
      progress.getByRole("list", {
        name: "Recorded study session progress",
      }),
    ).toHaveCount(0);

    await expect(
      progress.getByRole("button", {
        name: "Retry reports",
      }),
    ).toBeVisible();

    assertNoWrites(requests);
  },
);

test(
  "M9.5.4C.2: inconsistent progress is rejected",
  async ({ page }) => {
    const { requests } = await mockApi(page, {
      invalidReport: true,
    });

    const { progress } = await openRevision(page);

    await progress.getByRole("button", {
      name: "Review session progress",
    }).click();

    await expect(
      progress.getByRole("alert"),
    ).toContainText(
      "Session reports contain invalid progress.",
    );

    await expect(
      progress.getByRole("list", {
        name: "Recorded study session progress",
      }),
    ).toHaveCount(0);

    assertNoWrites(requests);
  },
);

test(
  "M9.5.4C.2: switching revisions isolates progress",
  async ({ page }) => {
    const { requests } = await mockApi(page, {
      reportsByRevision: {
        [REVISION_1]: [
          report(
            REVISION_1,
            BLOCK_1,
            "completed",
            60,
            60,
          ),
        ],
        [REVISION_2]: [],
      },
    });

    const { history, progress } = await openRevision(page);

    await progress.getByRole("button", {
      name: "Review session progress",
    }).click();

    const rows = progress.getByRole("list", {
      name: "Recorded study session progress",
    }).locator("li");

    await expect(rows.nth(0)).toContainText("Completed:");

    await history.getByRole("button", {
      name: "Revision 2 (Latest)",
    }).click();

    await expect(progress).toBeVisible();

    await expect(
      progress.getByRole("button", {
        name: "Review session progress",
      }),
    ).toBeVisible();

    // Changing revisions must not automatically retrieve
    // a different revision's reports.
    expect(
      requests.filter((item) =>
        item.path === reportsPath(REVISION_2),
      ),
    ).toHaveLength(0);

    await progress.getByRole("button", {
      name: "Review session progress",
    }).click();

    await expect(rows).toHaveCount(1);
    await expect(rows.nth(0)).toContainText("Unreported");
    await expect(rows.nth(0)).not.toContainText("Completed:");

    expect(
      requests.filter((item) =>
        item.path === reportsPath(REVISION_1),
      ),
    ).toHaveLength(1);

    expect(
      requests.filter((item) =>
        item.path === reportsPath(REVISION_2),
      ),
    ).toHaveLength(1);

    assertNoWrites(requests);
  },
);
