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
const BLOCK_ID = "44444444-4444-4444-8444-444444444444";

const REVISION_1 = "55555555-5555-4555-8555-555555555551";
const REVISION_2 = "55555555-5555-4555-8555-555555555552";

const FIRST_START = "2026-11-24T09:00:00Z";
const SECOND_START = "2026-11-24T10:00:00Z";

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
  blocks: [{
    id: BLOCK_ID,
    task_id: TASK_ID,
    interval: {
      start_at: SECOND_START,
      end_at: "2026-11-24T11:00:00Z",
    },
    duration_minutes: 60,
  }],
};

const revisions = {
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

function archivedRevision(id, number, start, end) {
  return {
    plan_id: PLAN_ID,
    revision_id: id,
    revision_number: number,
    generated_at: "2026-11-24T08:00:00Z",
    snapshot_present: true,
    explanation_available: true,
    evaluated_at: "2026-11-24T08:00:00Z",
    total_scheduled_minutes: 60,
    priorities: [{
      rank: 1,
      task_id: TASK_ID,
      total_score: number === 1 ? "42.25" : "31.50",
      available_minutes_before_deadline: 60,
      capacity_shortfall_minutes: number === 1 ? 60 : 90,
      contributions: [{
        factor: "capacity",
        points: number === 1 ? "42.25" : "31.50",
        reason: number === 1
          ? "Original capacity explanation."
          : "Revised capacity explanation.",
      }],
    }],
    allocations: [{
      task_id: TASK_ID,
      allocated_minutes: 60,
      unallocated_minutes: number === 1 ? 60 : 90,
    }],
    blocks: [{
      id: BLOCK_ID,
      task_id: TASK_ID,
      interval: {
        start_at: start,
        end_at: end,
      },
      duration_minutes: 60,
    }],
  };
}

const firstDetail = archivedRevision(
  REVISION_1,
  1,
  FIRST_START,
  "2026-11-24T10:00:00Z",
);

const secondDetail = archivedRevision(
  REVISION_2,
  2,
  SECOND_START,
  "2026-11-24T11:00:00Z",
);

function respond(route, status, body) {
  return route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

async function mockApi(page, options = {}) {
  const requests = [];
  let historyAttempts = 0;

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

    // Browser history tests are strictly read-only.
    if (method !== "GET") {
      return respond(route, 405, {
        detail: "Unexpected write request during history test.",
      });
    }

    if (path === "/api/v1/planning/plans/latest") {
      return options.noSavedPlan
        ? respond(route, 404, {
            detail: "Study plan not found.",
          })
        : respond(route, 200, savedPlan);
    }

    if (path === `/api/v1/planning/plans/${PLAN_ID}/revisions`) {
      historyAttempts += 1;

      if (
        options.failHistoryOnce &&
        historyAttempts === 1
      ) {
        return respond(route, 503, {
          detail: "History temporarily unavailable.",
        });
      }

      if (options.historyStatus) {
        return respond(route, options.historyStatus, {
          detail: "History unavailable.",
        });
      }

      if (options.emptyHistory) {
        return respond(route, 200, {
          plan_id: PLAN_ID,
          revisions: [],
        });
      }

      return respond(route, 200, revisions);
    }

    if (path === `/api/v1/planning/revisions/${REVISION_1}`) {
      if (options.firstDetailStatus) {
        return respond(route, options.firstDetailStatus, {
          detail: "Archived revision unavailable.",
        });
      }

      if (options.legacyFirstRevision) {
        return respond(route, 200, {
          ...firstDetail,
          snapshot_present: false,
          explanation_available: false,
          evaluated_at: null,
          priorities: [],
          allocations: [],
        });
      }

      return respond(route, 200, firstDetail);
    }

    if (path === `/api/v1/planning/revisions/${REVISION_2}`) {
      return respond(route, 200, secondDetail);
    }

    if (Object.hasOwn(fixtures, path)) {
      return respond(route, 200, fixtures[path]);
    }

    return respond(route, 404, {
      detail: `Unexpected API path: ${path}`,
    });
  });

  return requests;
}

async function openSavedHistory(page) {
  await page.goto("/#/study-plan");

  await expect(
    page.getByText("Recovered saved study plan", {
      exact: false,
    }),
  ).toBeVisible();

  const panel = page.getByRole("region", {
    name: "Study plan history",
  });

  await expect(panel).toBeVisible();

  await panel.getByRole("button", {
    name: "View plan history",
  }).click();

  return panel;
}

function assertReadOnly(requests) {
  expect(
    requests.filter((request) => request.method !== "GET"),
  ).toEqual([]);
}

test(
  "M9.5.3.2B: history loads only when opened",
  async ({ page }) => {
    const requests = await mockApi(page);

    await page.goto("/#/study-plan");

    await expect(
      page.getByText("Recovered saved study plan", {
        exact: false,
      }),
    ).toBeVisible();

    const historyPath =
      `/api/v1/planning/plans/${PLAN_ID}/revisions`;

    expect(
      requests.filter((request) => request.path === historyPath),
    ).toHaveLength(0);

    const panel = page.getByRole("region", {
      name: "Study plan history",
    });

    await panel.getByRole("button", {
      name: "View plan history",
    }).click();

    await expect(
      panel.getByRole("button", {
        name: "Revision 2 (Latest)",
      }),
    ).toBeVisible();

    await expect(
      panel.getByRole("button", {
        name: "Revision 1",
      }),
    ).toBeVisible();

    expect(
      requests.filter((request) => request.path === historyPath),
    ).toHaveLength(1);

    await panel.getByRole("button", {
      name: "Hide plan history",
    }).click();

    await expect(
      panel.getByRole("button", {
        name: "Revision 1",
      }),
    ).toHaveCount(0);

    await panel.getByRole("button", {
      name: "View plan history",
    }).click();

    await expect(
      panel.getByRole("button", {
        name: "Revision 1",
      }),
    ).toBeVisible();

    expect(
      requests.filter((request) => request.path === historyPath),
    ).toHaveLength(1);

    assertReadOnly(requests);
  },
);

test(
  "M9.5.3.2B: archived revision times remain distinct",
  async ({ page }) => {
    const requests = await mockApi(page);
    const panel = await openSavedHistory(page);

    await panel.getByRole("button", {
      name: "Revision 1",
    }).click();

    const archived = page.locator(
      '[aria-label="Archived study sessions"]',
    );

    await expect(archived).toContainText(
      "Revision 1 — Archived Study Sessions",
    );

    await expect(archived).toContainText(
      "Example saved task",
    );

    const firstLocal = await page.evaluate(
      (value) => new Date(value).toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      }),
      FIRST_START,
    );

    await expect(archived).toContainText(firstLocal);

    await panel.getByRole("button", {
      name: "Revision 2 (Latest)",
    }).click();

    await expect(archived).toContainText(
      "Revision 2 — Archived Study Sessions",
    );

    const secondLocal = await page.evaluate(
      (value) => new Date(value).toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      }),
      SECOND_START,
    );

    await expect(archived).toContainText(secondLocal);
    await expect(archived).not.toContainText(firstLocal);

    assertReadOnly(requests);
  },
);

test(
  "M9.5.3.2B: history fetch failure supports retry",
  async ({ page }) => {
    const requests = await mockApi(page, {
      failHistoryOnce: true,
    });

    const panel = await openSavedHistory(page);

    await expect(
      panel.getByRole("alert"),
    ).toContainText("History temporarily unavailable.");

    await panel.getByRole("button", {
      name: "Retry history",
    }).click();

    await expect(
      panel.getByRole("button", {
        name: "Revision 1",
      }),
    ).toBeVisible();

    await expect(
      panel.getByRole("alert"),
    ).toHaveCount(0);

    expect(
      requests.filter((request) =>
        request.path ===
        `/api/v1/planning/plans/${PLAN_ID}/revisions`,
      ),
    ).toHaveLength(2);

    assertReadOnly(requests);
  },
);

test(
  "M9.5.3.2B: archived detail failure is visible",
  async ({ page }) => {
    const requests = await mockApi(page, {
      firstDetailStatus: 404,
    });

    const panel = await openSavedHistory(page);

    await panel.getByRole("button", {
      name: "Revision 1",
    }).click();

    await expect(
      panel.getByRole("alert"),
    ).toContainText("Archived revision unavailable.");

    await expect(
      page.locator('[aria-label="Archived study sessions"]'),
    ).toHaveCount(0);

    // A different valid revision remains accessible.
    await panel.getByRole("button", {
      name: "Revision 2 (Latest)",
    }).click();

    await expect(
      page.locator('[aria-label="Archived study sessions"]'),
    ).toContainText(
      "Revision 2 — Archived Study Sessions",
    );

    await expect(
      panel.getByRole("alert"),
    ).toHaveCount(0);

    assertReadOnly(requests);
  },
);

test(
  "M9.5.3.2B: empty history is explained",
  async ({ page }) => {
    const requests = await mockApi(page, {
      emptyHistory: true,
    });

    const panel = await openSavedHistory(page);

    await expect(panel).toContainText(
      "No historical revisions are available for this plan.",
    );

    await expect(
      panel.getByRole("button", {
        name: "Revision 1",
      }),
    ).toHaveCount(0);

    assertReadOnly(requests);
  },
);

test(
  "M9.5.3.2B: history access failure is not hidden",
  async ({ page }) => {
    const requests = await mockApi(page, {
      historyStatus: 404,
    });

    const panel = await openSavedHistory(page);

    await expect(
      panel.getByRole("alert"),
    ).toContainText("History unavailable.");

    await expect(
      panel.getByRole("button", {
        name: "Retry history",
      }),
    ).toBeVisible();

    assertReadOnly(requests);
  },
);

test(
  "M9.5.3.2B: no saved plan does not expose history",
  async ({ page }) => {
    const requests = await mockApi(page, {
      noSavedPlan: true,
    });

    await page.goto("/#/study-plan");

    await expect(
      page.getByText("No study plan generated yet.", {
        exact: false,
      }),
    ).toBeVisible();

    await expect(
      page.getByRole("region", {
        name: "Study plan history",
      }),
    ).toHaveCount(0);

    assertReadOnly(requests);
  },
);

test(
  "TIM-311: selected revisions display distinct historical explanations",
  async ({ page }) => {
    const requests = await mockApi(page);
    const panel = await openSavedHistory(page);

    const evidence = panel.getByRole("region", {
      name: "Historical planning evidence",
    });

    await panel.getByRole("button", {
      name: "Revision 1",
    }).click();

    await expect(evidence).toBeVisible();
    await expect(evidence).toContainText("Priority score: 42.25");
    await expect(evidence).toContainText("Original capacity explanation.");
    await expect(evidence).toContainText("Allocated: 60 min");
    await expect(evidence).toContainText("Unallocated: 60 min");

    await panel.getByRole("button", {
      name: "Revision 2 (Latest)",
    }).click();

    await expect(evidence).toContainText("Priority score: 31.50");
    await expect(evidence).toContainText("Revised capacity explanation.");
    await expect(evidence).toContainText("Unallocated: 90 min");

    await expect(evidence).not.toContainText(
      "Original capacity explanation.",
    );

    await expect(evidence).not.toContainText("Priority score: 42.25");

    assertReadOnly(requests);
  },
);

test(
  "TIM-311: legacy revisions preserve sessions without false explanations",
  async ({ page }) => {
    const requests = await mockApi(page, {
      legacyFirstRevision: true,
    });

    const panel = await openSavedHistory(page);

    await panel.getByRole("button", {
      name: "Revision 1",
    }).click();

    const evidence = panel.getByRole("region", {
      name: "Historical planning evidence",
    });

    await expect(evidence).toContainText(
      "Historical explanations are unavailable for this revision.",
    );

    await expect(evidence).toContainText(
      "Scheduled effort: 60 min",
    );

    await expect(evidence).not.toContainText("Priority score:");

    await expect(
      evidence.getByRole("list", {
        name: "Original task allocations",
      }),
    ).toHaveCount(0);

    await expect(
      page.locator('[aria-label="Archived study sessions"]'),
    ).toContainText("Example saved task");

    assertReadOnly(requests);
  },
);
