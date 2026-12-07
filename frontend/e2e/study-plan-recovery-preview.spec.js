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

const LATEST = "55555555-5555-4555-8555-555555555552";
const OLDER = "55555555-5555-4555-8555-555555555551";
const PROPOSAL = "66666666-6666-4666-8666-666666666666";

const BLOCK_A = "44444444-4444-4444-8444-444444444441";
const BLOCK_B = "44444444-4444-4444-8444-444444444442";
const BLOCK_OLD = "44444444-4444-4444-8444-444444444443";
const PROPOSED = "77777777-7777-4777-8777-777777777777";

function makeBlock(id, hour) {
  const start = String(hour).padStart(2, "0");
  const end = String(hour + 1).padStart(2, "0");

  return {
    id,
    task_id: TASK,
    duration_minutes: 60,
    interval: {
      start_at: `2026-11-24T${start}:00:00Z`,
      end_at: `2026-11-24T${end}:00:00Z`,
    },
  };
}

const latestBlocks = [
  makeBlock(BLOCK_A, 9),
  makeBlock(BLOCK_B, 13),
];

const olderBlocks = [makeBlock(BLOCK_OLD, 8)];

function proposedBlockFor(status) {
  const minutes = status === "partial" ? 20 : 35;

  return {
    id: PROPOSED,
    task_id: TASK,
    duration_minutes: minutes,
    interval: {
      start_at: "2026-11-24T16:00:00Z",
      end_at: `2026-11-24T16:${String(minutes).padStart(2, "0")}:00Z`,
    },
  };
}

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
      reason: "Existing saved-plan explanation.",
    }],
  }],
  allocations: [{
    task_id: TASK,
    allocated_minutes: 60,
    unallocated_minutes: 30,
  }],
  blocks: [latestBlocks[0]],
};

const revisions = {
  plan_id: PLAN,
  revisions: [
    {
      revision_id: LATEST,
      revision_number: 2,
      generated_at: "2026-11-24T08:00:00Z",
      recorded_at: "2026-11-24T08:00:00Z",
      is_latest: true,
      snapshot_present: true,
    },
    {
      revision_id: OLDER,
      revision_number: 1,
      generated_at: "2026-11-23T08:00:00Z",
      recorded_at: "2026-11-23T08:00:00Z",
      is_latest: false,
      snapshot_present: true,
    },
  ],
};

function archivedRevision(revisionId) {
  const isLatest = revisionId === LATEST;

  return {
    plan_id: PLAN,
    revision_id: revisionId,
    revision_number: isLatest ? 2 : 1,
    generated_at: "2026-11-24T08:00:00Z",
    snapshot_present: true,
    blocks: isLatest ? latestBlocks : olderBlocks,
  };
}

function previewPath(revisionId = LATEST) {
  return `/api/v1/planning/revisions/${revisionId}/recovery/preview`;
}

function reportsPath(revisionId = LATEST) {
  return `/api/v1/planning/revisions/${revisionId}/reports`;
}

function reportPath(blockId) {
  return `/api/v1/planning/revisions/${LATEST}/blocks/${blockId}/report`;
}

function makePreview(revisionId = LATEST, status = "ready") {
  const number = revisionId === LATEST ? 2 : 1;

  if (status === "needs_review") {
    return {
      source_revision_id: revisionId,
      source_plan_id: PLAN,
      source_revision_number: number,
      evaluated_at: "2026-11-24T15:00:00Z",
      status: "needs_review",
      can_propose_blocks: false,
      proposal_id: null,
      review_reasons: [
        revisionId === OLDER
          ? "source_plan_revision_is_outdated"
          : "past_session_needs_confirmation",
      ],
      protected_blocks: [],
      proposed_blocks: [],
      task_balances: [],
      priorities: [],
      allocations: [],
      unallocated_minutes: null,
    };
  }

  return {
    source_revision_id: revisionId,
    source_plan_id: PLAN,
    source_revision_number: number,
    evaluated_at: "2026-11-24T15:00:00Z",
    status,
    can_propose_blocks: true,
    proposal_id: PROPOSAL,
    review_reasons: [],
    protected_blocks: [latestBlocks[1]],
    proposed_blocks: [proposedBlockFor(status)],
    task_balances: [{
      task_id: TASK,
      generated_remaining_minutes: 120,
      stored_remaining_minutes: 120,
      reported_completed_minutes: 25,
      reserved_minutes: 60,
      effective_remaining_minutes: 95,
      unreserved_minutes: 35,
      progress_write_required: true,
      review_reason: null,
    }],
    priorities: [{
      rank: 1,
      task_id: TASK,
      total_score: "12.5",
      available_minutes_before_deadline: 240,
      capacity_shortfall_minutes: 0,
      contributions: [{
        factor: "deadline",
        points: "12.5",
        reason: "Deadline affects recovery priority.",
      }],
    }],
    allocations: [{
      task_id: TASK,
      allocated_minutes: status === "partial" ? 20 : 35,
      unallocated_minutes: status === "partial" ? 15 : 0,
    }],
    unallocated_minutes: status === "partial" ? 15 : 0,
  };
}

function respond(route, status, body) {
  return route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

/**
 * Every /api/v1 request is intercepted.
 * Only the recovery-preview POST and explicitly submitted
 * session-report PUT are permitted as non-GET requests.
 */
async function mockApi(page, options = {}) {
  const requests = [];
  const previewRequests = [];
  const reportWrites = [];
  const storedReports = [];

  const fixtures = {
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
      estimated_effort_minutes: 120,
      remaining_effort_minutes: 120,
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

    if (
      method === "POST" &&
      [LATEST, OLDER].some((id) => path === previewPath(id))
    ) {
      const revisionId =
        path === previewPath(OLDER) ? OLDER : LATEST;

      const payload = request.postDataJSON();

      previewRequests.push({
        revisionId,
        path,
        method,
        payload,
      });

      if (options.failOnce && previewRequests.length === 1) {
        return respond(route, 503, {
          detail: "Recovery calculation temporarily unavailable.",
        });
      }

      const index = previewRequests.length - 1;
      const status =
        options.sequence?.[index] ??
        options.status ??
        (revisionId === OLDER ? "needs_review" : "ready");

      const response = makePreview(revisionId, status);

      if (Object.hasOwn(options, "proposalToken")) {
        response.proposal_token = options.proposalToken;
      }

      if (options.invalidResponse) {
        response.source_plan_id =
          "99999999-9999-4999-8999-999999999999";
      }

      if (options.unsafeReview) {
        response.status = "needs_review";
        response.can_propose_blocks = false;
        response.proposal_id = null;
        response.review_reasons = [
          "past_session_needs_confirmation",
        ];
        response.unallocated_minutes = null;
        // Deliberately retain proposed blocks and priorities.
      }

      return respond(route, 200, response);
    }

    if (
      method === "PUT" &&
      latestBlocks.some((block) => path === reportPath(block.id))
    ) {
      const block = latestBlocks.find(
        (item) => path === reportPath(item.id),
      );

      const payload = request.postDataJSON();

      reportWrites.push({ path, method, payload });

      const saved = {
        revision_id: LATEST,
        plan_id: PLAN,
        block_id: block.id,
        outcome: payload.outcome,
        planned_minutes: block.duration_minutes,
        completed_minutes: payload.completed_minutes,
        unfinished_minutes:
          block.duration_minutes - payload.completed_minutes,
        reported_at: payload.reported_at,
      };

      storedReports.push(saved);

      return respond(route, 200, saved);
    }

    if (method !== "GET") {
      return respond(route, 405, {
        detail: "Unexpected API write request.",
      });
    }

    if (path === "/api/v1/planning/plans/latest") {
      return respond(route, 200, savedPlan);
    }

    if (path === `/api/v1/planning/plans/${PLAN}/revisions`) {
      return respond(route, 200, revisions);
    }

    for (const revisionId of [LATEST, OLDER]) {
      if (path === `/api/v1/planning/revisions/${revisionId}`) {
        return respond(
          route,
          200,
          archivedRevision(revisionId),
        );
      }

      if (path === reportsPath(revisionId)) {
        return respond(route, 200, {
          revision_id: revisionId,
          reports: revisionId === LATEST
            ? storedReports
            : [],
        });
      }
    }

    if (Object.hasOwn(fixtures, path)) {
      return respond(route, 200, fixtures[path]);
    }

    return respond(route, 404, {
      detail: `Unexpected API path: ${path}`,
    });
  });

  return { requests, previewRequests, reportWrites };
}

async function openRecovery(page, options = {}) {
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
    name: "Revision 2 (Latest)",
  }).click();

  const recovery = page.getByRole("region", {
    name: "Adaptive recovery preview",
  });

  await expect(recovery).toBeVisible();

  return { ...trace, history, recovery };
}

function assertOnlyExpectedMutations(requests) {
  for (const request of requests) {
    if (request.method === "GET") continue;

    const isPreview =
      request.method === "POST" &&
      [LATEST, OLDER].some(
        (id) => request.path === previewPath(id),
      );

    const isReport =
      request.method === "PUT" &&
      latestBlocks.some(
        (block) => request.path === reportPath(block.id),
      );

    expect(isPreview || isReport).toBe(true);
  }
}

test(
  "mock recovery proposals reconcile block and allocation minutes",
  () => {
    for (const status of ["ready", "partial"]) {
      const result = makePreview(LATEST, status);

      const proposedMinutes = result.proposed_blocks.reduce(
        (sum, block) => sum + block.duration_minutes,
        0,
      );

      const allocatedMinutes = result.allocations.reduce(
        (sum, item) => sum + item.allocated_minutes,
        0,
      );

      const unallocatedMinutes = result.allocations.reduce(
        (sum, item) => sum + item.unallocated_minutes,
        0,
      );

      expect(proposedMinutes).toBe(allocatedMinutes);
      expect(unallocatedMinutes).toBe(result.unallocated_minutes);

      expect(
        allocatedMinutes + unallocatedMinutes,
      ).toBe(result.task_balances[0].unreserved_minutes);
    }
  },
);

test(
  "recovery is requested only explicitly and displays ready proposal",
  async ({ page }) => {
    const {
      recovery,
      requests,
      previewRequests,
      reportWrites,
    } = await openRecovery(page);

    expect(previewRequests).toHaveLength(0);

    await expect(
      recovery.getByRole("button", {
        name: "Generate recovery preview",
      }),
    ).toBeVisible();

    await recovery.getByRole("button", {
      name: "Generate recovery preview",
    }).click();

    await expect(
      recovery.getByRole("heading", {
        name: "Recovery proposal ready",
      }),
    ).toBeVisible();

    await expect(
      recovery.getByRole("list", {
        name: "Protected existing study sessions",
      }),
    ).toHaveCount(1);

    await expect(
      recovery.getByRole("list", {
        name: "New proposed study sessions",
      }),
    ).toContainText("35 min");

    await expect(
      recovery.getByRole("list", {
        name: "Recovery task balances",
      }),
    ).toContainText("Reported progress: 25 min.");

    await expect(
      recovery.getByRole("list", {
        name: "Recovery priorities",
      }),
    ).toContainText(
      "Deadline affects recovery priority.",
    );

    await expect(
      recovery.getByRole("list", {
        name: "Recovery allocations",
      }),
    ).toContainText("35 min allocated");

    expect(previewRequests).toHaveLength(1);
    expect(previewRequests[0].method).toBe("POST");
    expect(previewRequests[0].path).toBe(previewPath());

    expect(previewRequests[0].payload).toEqual({
      evaluated_at: previewRequests[0].payload.evaluated_at,
      max_block_minutes: 60,
      for_acceptance: true,
    });

    expect(
      Number.isNaN(
        Date.parse(previewRequests[0].payload.evaluated_at),
      ),
    ).toBe(false);

    expect(
      previewRequests[0].payload.evaluated_at,
    ).toMatch(/Z$/);

    expect(reportWrites).toHaveLength(0);

    await expect(
      recovery.getByRole("button", {
        name: /apply recovery/i,
      }),
    ).toHaveCount(0);

    assertOnlyExpectedMutations(requests);
  },
);

test(
  "partial recovery exposes unscheduled work without applying it",
  async ({ page }) => {
    const { recovery, requests, previewRequests } =
      await openRecovery(page, { status: "partial" });

    await recovery.getByRole("button", {
      name: "Generate recovery preview",
    }).click();

    await expect(
      recovery.getByRole("heading", {
        name: "Partial recovery proposal",
      }),
    ).toBeVisible();

    await expect(recovery).toContainText(
      "15 minutes of study work unscheduled",
    );

    await expect(
      recovery.getByRole("list", {
        name: "Recovery allocations",
      }),
    ).toContainText("15 min unallocated");

    await expect(
      recovery.getByRole("list", {
        name: "New proposed study sessions",
      }),
    ).toContainText("20 min");

    expect(previewRequests).toHaveLength(1);
    assertOnlyExpectedMutations(requests);
  },
);

test(
  "review-required recovery hides proposed schedules",
  async ({ page }) => {
    const { recovery, requests, previewRequests } =
      await openRecovery(page, {
        status: "needs_review",
      });

    await recovery.getByRole("button", {
      name: "Generate recovery preview",
    }).click();

    await expect(
      recovery.getByRole("heading", {
        name: "Student review required",
      }),
    ).toBeVisible();

    await expect(
      recovery.getByRole("list", {
        name: "Recovery review reasons",
      }),
    ).toContainText(
      "A past study session needs progress confirmation.",
    );

    await expect(
      recovery.getByRole("list", {
        name: "New proposed study sessions",
      }),
    ).toHaveCount(0);

    await expect(
      recovery.getByRole("list", {
        name: "Recovery priorities",
      }),
    ).toHaveCount(0);

    await expect(
      recovery.getByRole("button", {
        name: /apply recovery/i,
      }),
    ).toHaveCount(0);

    expect(previewRequests).toHaveLength(1);
    assertOnlyExpectedMutations(requests);
  },
);

test(
  "unrelated or unsafe response cannot be presented as a proposal",
  async ({ page }) => {
    const { recovery, requests } = await openRecovery(page, {
      invalidResponse: true,
    });

    await recovery.getByRole("button", {
      name: "Generate recovery preview",
    }).click();

    await expect(
      recovery.getByRole("alert"),
    ).toContainText(
      "Recovery preview returned an invalid or unrelated response.",
    );

    await expect(
      recovery.getByLabel("Recovery preview result"),
    ).toHaveCount(0);

    assertOnlyExpectedMutations(requests);
  },
);

test(
  "unsafe review-required payload cannot expose a proposed schedule",
  async ({ page }) => {
    const { recovery, requests } = await openRecovery(page, {
      unsafeReview: true,
    });

    await recovery.getByRole("button", {
      name: "Generate recovery preview",
    }).click();

    await expect(
      recovery.getByRole("alert"),
    ).toContainText(
      "Review-required recovery cannot contain an actionable schedule.",
    );

    await expect(
      recovery.getByRole("list", {
        name: "New proposed study sessions",
      }),
    ).toHaveCount(0);

    assertOnlyExpectedMutations(requests);
  },
);

test(
  "temporary recovery failure supports explicit retry",
  async ({ page }) => {
    const { recovery, previewRequests, requests } =
      await openRecovery(page, {
        failOnce: true,
      });

    await recovery.getByRole("button", {
      name: "Generate recovery preview",
    }).click();

    await expect(
      recovery.getByRole("alert"),
    ).toContainText(
      "Recovery calculation temporarily unavailable.",
    );

    await expect(
      recovery.getByLabel("Recovery preview result"),
    ).toHaveCount(0);

    await recovery.getByRole("button", {
      name: "Generate recovery preview",
    }).click();

    await expect(
      recovery.getByRole("heading", {
        name: "Recovery proposal ready",
      }),
    ).toBeVisible();

    expect(previewRequests).toHaveLength(2);
    assertOnlyExpectedMutations(requests);
  },
);

test(
  "switching revisions clears the previous proposal",
  async ({ page }) => {
    const {
      history,
      recovery,
      previewRequests,
      requests,
    } = await openRecovery(page);

    await recovery.getByRole("button", {
      name: "Generate recovery preview",
    }).click();

    await expect(
      recovery.getByRole("heading", {
        name: "Recovery proposal ready",
      }),
    ).toBeVisible();

    await history.getByRole("button", {
      name: "Revision 1",
    }).click();

    await expect(
      recovery.getByRole("button", {
        name: "Generate recovery preview",
      }),
    ).toBeVisible();

    await expect(
      recovery.getByLabel("Recovery preview result"),
    ).toHaveCount(0);

    // Revision changes must not automatically calculate recovery.
    expect(previewRequests).toHaveLength(1);

    await recovery.getByRole("button", {
      name: "Generate recovery preview",
    }).click();

    await expect(
      recovery.getByRole("heading", {
        name: "Student review required",
      }),
    ).toBeVisible();

    await expect(
      recovery.getByRole("list", {
        name: "Recovery review reasons",
      }),
    ).toContainText(
      "This revision is no longer the latest saved plan.",
    );

    expect(previewRequests).toHaveLength(2);
    expect(previewRequests[0].revisionId).toBe(LATEST);
    expect(previewRequests[1].revisionId).toBe(OLDER);

    assertOnlyExpectedMutations(requests);
  },
);

test(
  "saving session progress invalidates the previous recovery preview",
  async ({ page }) => {
    const {
      recovery,
      previewRequests,
      reportWrites,
      requests,
    } = await openRecovery(page);

    await recovery.getByRole("button", {
      name: "Generate recovery preview",
    }).click();

    await expect(
      recovery.getByRole("heading", {
        name: "Recovery proposal ready",
      }),
    ).toBeVisible();

    expect(previewRequests).toHaveLength(1);

    const progress = page.getByRole("region", {
      name: "Study session progress",
    });

    await progress.getByRole("button", {
      name: "Review session progress",
    }).click();

    const rows = progress.getByRole("list", {
      name: "Recorded study session progress",
    }).locator("li");

    await expect(rows).toHaveCount(2);

    await rows.nth(0).getByRole("button", {
      name: "Report progress",
    }).click();

    const form = rows.nth(0).getByRole("group", {
      name: `Report study session ${BLOCK_A}`,
    });

    await form.getByRole("combobox", {
      name: "Session outcome",
    }).selectOption("missed");

    await form.getByRole("button", {
      name: "Review report",
    }).click();

    await form.getByRole("button", {
      name: "Confirm and save report",
    }).click();

    await expect(rows.nth(0)).toContainText(
      "Missed: 0 of 60 min completed",
    );

    await expect(
      recovery.getByLabel("Recovery preview result"),
    ).toHaveCount(0);

    await expect(
      recovery.getByRole("button", {
        name: "Generate recovery preview",
      }),
    ).toBeVisible();

    // Invalidation must not start a recovery calculation.
    expect(previewRequests).toHaveLength(1);

    expect(reportWrites).toHaveLength(1);
    expect(reportWrites[0].path).toBe(reportPath(BLOCK_A));
    expect(reportWrites[0].payload.outcome).toBe("missed");
    expect(reportWrites[0].payload.completed_minutes).toBe(0);

    await recovery.getByRole("button", {
      name: "Generate recovery preview",
    }).click();

    await expect(
      recovery.getByRole("heading", {
        name: "Recovery proposal ready",
      }),
    ).toBeVisible();

    expect(previewRequests).toHaveLength(2);

    assertOnlyExpectedMutations(requests);
  },
);


// Signed proposal references enable explicit confirmation.
// Previewing remains read-only until the student accepts.

const SYNTHETIC_PROPOSAL_REFERENCE =
  "synthetic-recovery-reference-for-compatibility-tests-only";

for (const scenario of [
  {
    name: "ready with token",
    status: "ready",
    token: SYNTHETIC_PROPOSAL_REFERENCE,
    heading: "Recovery proposal ready",
    proposedMinutes: "35 min",
  },
  {
    name: "partial with token",
    status: "partial",
    token: SYNTHETIC_PROPOSAL_REFERENCE,
    heading: "Partial recovery proposal",
    proposedMinutes: "20 min",
  },
  {
    name: "ready with null token",
    status: "ready",
    token: null,
    heading: "Recovery proposal ready",
    proposedMinutes: "35 min",
  },
  {
    name: "review required with null token",
    status: "needs_review",
    token: null,
    heading: "Student review required",
    proposedMinutes: null,
  },
]) {
  test(
    `optional proposal token compatibility: ${scenario.name}`,
    async ({ page }) => {
      const {
        recovery,
        requests,
        previewRequests,
        reportWrites,
      } = await openRecovery(page, {
        status: scenario.status,
        proposalToken: scenario.token,
      });

      expect(previewRequests).toHaveLength(0);

      await recovery.getByRole("button", {
        name: "Generate recovery preview",
      }).click();

      await expect(
        recovery.getByRole("heading", {
          name: scenario.heading,
        }),
      ).toBeVisible();

      const proposed = recovery.getByRole("list", {
        name: "New proposed study sessions",
      });

      if (scenario.proposedMinutes === null) {
        await expect(proposed).toHaveCount(0);
      } else {
        await expect(proposed).toContainText(
          scenario.proposedMinutes,
        );
      }

      if (scenario.status === "partial") {
        await expect(recovery).toContainText(
          "15 minutes of study work unscheduled",
        );
      }

      await expect(
        page.locator("body"),
      ).not.toContainText(
        SYNTHETIC_PROPOSAL_REFERENCE,
      );

      await expect(
        recovery.getByRole("button", {
          name: /apply recovery|accept recovery/i,
        }),
      ).toHaveCount(scenario.token ? 1 : 0);

      if (scenario.token) {
        await expect(
          recovery.getByRole("button", {
            name: "Accept recovery plan",
          }),
        ).toBeDisabled();
      }

      expect(previewRequests).toHaveLength(1);

      expect(previewRequests[0].payload).toEqual({
        evaluated_at:
          previewRequests[0].payload.evaluated_at,
        max_block_minutes: 60,
        for_acceptance: true,
      });

      expect(
        Object.hasOwn(
          previewRequests[0].payload,
          "proposal_token",
        ),
      ).toBe(false);

      expect(reportWrites).toHaveLength(0);

      expect(
        requests.filter(
          (request) => request.method !== "GET",
        ),
      ).toEqual([
        {
          path: previewPath(),
          method: "POST",
        },
      ]);

      assertOnlyExpectedMutations(requests);
    },
  );
}


const ACCEPTED_REVISION =
  "88888888-8888-4888-8888-888888888888";

const ACCEPTANCE_PATH =
  `/api/v1/planning/revisions/${LATEST}/recovery/accept`;

async function acceptanceScenario(page, status = "ready", failures = []) {
  const trace = await openRecovery(page, {
    status,
    proposalToken: SYNTHETIC_PROPOSAL_REFERENCE,
  });

  const calls = [];
  const proposal = makePreview(LATEST, status);
  const scheduled = status === "partial" ? 80 : 95;

  const recovered = {
    ...savedPlan,
    evaluated_at: proposal.evaluated_at,
    blocks: [
      ...proposal.protected_blocks,
      ...proposal.proposed_blocks,
    ],
    total_scheduled_minutes: scheduled,
    priorities: proposal.priorities,
    allocations: [{
      task_id: TASK,
      allocated_minutes: scheduled,
      unallocated_minutes: proposal.unallocated_minutes,
    }],
  };

  await page.route(`**${ACCEPTANCE_PATH}`, async (route) => {
    calls.push(route.request().postDataJSON());

    const failure = failures.shift();

    if (failure) {
      return respond(route, failure, {
        detail: "Recovery acceptance could not be completed.",
      });
    }

    return respond(route, 200, {
      source_revision_id: LATEST,
      revision_id: ACCEPTED_REVISION,
      revision_number: 3,
      plan: recovered,
    });
  });

  await page.route(
    "**/api/v1/planning/plans/latest",
    (route) => respond(route, 200, recovered),
  );

  await page.route(
    "**/api/v1/scheduling-inputs/tasks",
    (route) => respond(route, 200, [{
      id: TASK,
      course_id: COURSE,
      title: "Example saved task",
      due_at: "2026-11-25T18:00:00Z",
      weight_percent: 25,
      estimated_effort_minutes: 120,
      remaining_effort_minutes: 95,
      difficulty: 3,
      source_assessment_id: null,
    }]),
  );

  await page.route(
    `**/api/v1/planning/plans/${PLAN}/revisions`,
    (route) => respond(route, 200, {
      plan_id: PLAN,
      revisions: [
        {
          revision_id: ACCEPTED_REVISION,
          revision_number: 3,
          generated_at: proposal.evaluated_at,
          recorded_at: proposal.evaluated_at,
          is_latest: true,
          snapshot_present: true,
        },
        ...revisions.revisions.map((revision) => ({
          ...revision,
          is_latest: false,
        })),
      ],
    }),
  );

  await trace.recovery.getByRole("button", {
    name: "Generate recovery preview",
  }).click();

  await expect(trace.recovery.getByRole("button", {
    name: "Accept recovery plan",
  })).toBeDisabled();

  return { ...trace, calls, scheduled };
}


for (const status of ["ready", "partial"]) {
  test(`explicit ${status} acceptance refreshes saved plan and history`, async ({ page }) => {
    const { recovery, calls, scheduled } =
      await acceptanceScenario(page, status);

    expect(calls).toHaveLength(0);

    await recovery.getByRole("checkbox", {
      name: "I confirm this recovery plan",
    }).check();

    await recovery.getByRole("button", {
      name: "Accept recovery plan",
    }).click();

    await expect(page.getByText(
      "Recovery saved successfully. Revision 3 was accepted.",
    )).toBeVisible();

    expect(calls).toEqual([{
      proposal_token: SYNTHETIC_PROPOSAL_REFERENCE,
      confirmed: true,
    }]);

    await expect(page.getByRole("region", {
      name: "Study plan summary",
    })).toContainText(`${scheduled} min`);

    await expect(page.locator(
      'input[type="number"][min="0"][step="1"]',
    )).toHaveValue("95");

    await expect(page.getByRole("region", {
      name: "Study plan history",
    }).getByRole("button", {
      name: "View plan history",
    })).toBeVisible();

    await page.getByRole("button", {
      name: "View plan history",
    }).click();

    await expect(page.getByRole("button", {
      name: "Revision 3 (Latest)",
    })).toBeVisible();

    await expect(page.locator("body")).not.toContainText(
      SYNTHETIC_PROPOSAL_REFERENCE,
    );
  });
}


test("cancelling recovery confirmation does not persist a plan", async ({ page }) => {
  const { recovery, calls } = await acceptanceScenario(page);

  await recovery.getByRole("checkbox", {
    name: "I confirm this recovery plan",
  }).check();

  await recovery.getByRole("button", {
    name: "Cancel confirmation",
  }).click();

  await expect(recovery.getByRole("button", {
    name: "Accept recovery plan",
  })).toBeDisabled();

  expect(calls).toHaveLength(0);
});


test("stale acceptance requires a fresh preview", async ({ page }) => {
  const { recovery, calls } = await acceptanceScenario(
    page, "ready", [409],
  );

  await recovery.getByRole("checkbox", {
    name: "I confirm this recovery plan",
  }).check();

  await recovery.getByRole("button", {
    name: "Accept recovery plan",
  }).click();

  await expect(recovery.getByRole("alert")).toContainText(
    "Generate a fresh preview",
  );

  await expect(recovery.getByRole("button", {
    name: "Accept recovery plan",
  })).toHaveCount(0);

  expect(calls).toHaveLength(1);
});


test("uncertain acceptance retries the exact same token", async ({ page }) => {
  const { recovery, calls } = await acceptanceScenario(
    page, "ready", [503],
  );

  await recovery.getByRole("checkbox", {
    name: "I confirm this recovery plan",
  }).check();

  await recovery.getByRole("button", {
    name: "Accept recovery plan",
  }).click();

  await expect(recovery.getByRole("alert")).toContainText(
    "could not be verified",
  );

  await expect(recovery.getByRole("button", {
    name: "Refresh recovery preview",
  })).toBeDisabled();

  await recovery.getByRole("button", {
    name: "Retry recovery acceptance",
  }).click();

  await expect(page.getByText(
    "Recovery saved successfully. Revision 3 was accepted.",
  )).toBeVisible();

  expect(calls).toHaveLength(2);
  expect(calls[0]).toEqual(calls[1]);
});
