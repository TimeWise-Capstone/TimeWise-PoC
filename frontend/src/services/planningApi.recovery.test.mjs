import test from "node:test";
import assert from "node:assert/strict";

import {
  previewHistoricalStudyPlanRecovery,
  acceptHistoricalStudyPlanRecovery,
} from "./planningApi.js";

const REVISION_ID = "11111111-1111-4111-8111-111111111111";
const PLAN_ID = "22222222-2222-4222-8222-222222222222";
const PROPOSAL_ID = "33333333-3333-4333-8333-333333333333";

const API_PATH =
  `/api/v1/planning/revisions/${REVISION_ID}/recovery/preview`;

const REQUEST = {
  evaluated_at: "2026-11-24T12:00:00Z",
  max_block_minutes: 60,
};

const READY_PREVIEW = {
  source_revision_id: REVISION_ID,
  source_plan_id: PLAN_ID,
  source_revision_number: 2,
  evaluated_at: REQUEST.evaluated_at,
  status: "ready",
  can_propose_blocks: true,
  proposal_id: PROPOSAL_ID,
  review_reasons: [],
  protected_blocks: [],
  proposed_blocks: [],
  task_balances: [],
  priorities: [],
  allocations: [],
  unallocated_minutes: 0,
};

const REVIEW_PREVIEW = {
  source_revision_id: REVISION_ID,
  source_plan_id: PLAN_ID,
  source_revision_number: 2,
  evaluated_at: REQUEST.evaluated_at,
  status: "needs_review",
  can_propose_blocks: false,
  proposal_id: null,
  review_reasons: [
    "past_session_needs_confirmation",
  ],
  protected_blocks: [],
  proposed_blocks: [],
  task_balances: [],
  priorities: [],
  allocations: [],
  unallocated_minutes: null,
};

function okJson(data) {
  return {
    ok: true,
    status: 200,
    json: async () => data,
  };
}

async function withMockFetch(mock, action) {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = mock;

  try {
    return await action();
  } finally {
    globalThis.fetch = originalFetch;
  }
}

test("FA2: recovery preview uses the registered POST endpoint", async () => {
  const calls = [];

  await withMockFetch(
    async (url, options) => {
      calls.push({ url, options });
      return okJson(READY_PREVIEW);
    },
    async () => {
      const result = await previewHistoricalStudyPlanRecovery(
        REVISION_ID,
        REQUEST,
      );

      assert.deepEqual(result, READY_PREVIEW);
    },
  );

  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, API_PATH);
  assert.equal(calls[0].options.method, "POST");

  assert.deepEqual(calls[0].options.headers, {
    "Content-Type": "application/json",
  });

  assert.deepEqual(
    JSON.parse(calls[0].options.body),
    REQUEST,
  );
});

test("FA2: historical revision ID is safely URL-encoded", async () => {
  const calls = [];

  await withMockFetch(
    async (url, options) => {
      calls.push({ url, options });
      return okJson(READY_PREVIEW);
    },
    async () => {
      await previewHistoricalStudyPlanRecovery(
        "revision/with space",
        REQUEST,
      );
    },
  );

  assert.equal(
    calls[0].url,
    "/api/v1/planning/revisions/revision%2Fwith%20space/recovery/preview",
  );

  assert.equal(calls[0].options.method, "POST");
});

test("FA2: optional maximum block length remains server-controlled", async () => {
  let sentBody;

  await withMockFetch(
    async (_url, options) => {
      sentBody = JSON.parse(options.body);
      return okJson(READY_PREVIEW);
    },
    async () => {
      await previewHistoricalStudyPlanRecovery(
        REVISION_ID,
        {
          evaluated_at: REQUEST.evaluated_at,
        },
      );
    },
  );

  assert.deepEqual(sentBody, {
    evaluated_at: REQUEST.evaluated_at,
  });

  assert.equal(
    Object.hasOwn(sentBody, "max_block_minutes"),
    false,
  );
});

test("FA2: request does not add student or proposal identities", async () => {
  const input = structuredClone(REQUEST);
  let sentBody;

  await withMockFetch(
    async (_url, options) => {
      sentBody = JSON.parse(options.body);
      return okJson(READY_PREVIEW);
    },
    async () => {
      await previewHistoricalStudyPlanRecovery(
        REVISION_ID,
        input,
      );
    },
  );

  assert.deepEqual(input, REQUEST);
  assert.deepEqual(sentBody, REQUEST);

  for (const field of [
    "student_id",
    "plan_id",
    "revision_id",
    "proposal_id",
    "reports",
    "tasks",
    "availability",
    "commitments",
  ]) {
    assert.equal(
      Object.hasOwn(sentBody, field),
      false,
    );
  }
});

test("FA2: review-required results are preserved without blocks", async () => {
  await withMockFetch(
    async () => okJson(REVIEW_PREVIEW),
    async () => {
      const result = await previewHistoricalStudyPlanRecovery(
        REVISION_ID,
        REQUEST,
      );

      assert.deepEqual(result, REVIEW_PREVIEW);
      assert.equal(result.status, "needs_review");
      assert.equal(result.can_propose_blocks, false);
      assert.equal(result.proposal_id, null);
      assert.deepEqual(result.proposed_blocks, []);
      assert.equal(result.review_reasons.length, 1);
    },
  );
});

test("FA2: partial proposals preserve unallocated effort", async () => {
  const partial = {
    ...READY_PREVIEW,
    status: "partial",
    unallocated_minutes: 35,
  };

  await withMockFetch(
    async () => okJson(partial),
    async () => {
      const result = await previewHistoricalStudyPlanRecovery(
        REVISION_ID,
        REQUEST,
      );

      assert.equal(result.status, "partial");
      assert.equal(result.can_propose_blocks, true);
      assert.equal(result.unallocated_minutes, 35);
      assert.equal(result.proposal_id, PROPOSAL_ID);
    },
  );
});

test("FA2: HTTP authentication and validation errors retain status", async () => {
  for (const status of [401, 404, 422, 503]) {
    await withMockFetch(
      async () => ({
        ok: false,
        status,
        json: async () => ({
          detail: `Recovery preview error ${status}`,
        }),
      }),
      async () => {
        await assert.rejects(
          () => previewHistoricalStudyPlanRecovery(
            REVISION_ID,
            REQUEST,
          ),
          (error) => {
            assert.equal(error.status, status);
            assert.match(
              error.message,
              /Recovery preview error/,
            );
            return true;
          },
        );
      },
    );
  }
});

test("FA2: recovery preview preserves existing network error handling", async () => {
  await withMockFetch(
    async () => {
      throw new Error("Network disconnected");
    },
    async () => {
      await assert.rejects(
        () => previewHistoricalStudyPlanRecovery(
          REVISION_ID,
          REQUEST,
        ),
        /Cannot reach the TimeWise API/,
      );
    },
  );
});

test("FA2: invalid JSON does not produce a misleading proposal", async () => {
  await withMockFetch(
    async () => ({
      ok: true,
      status: 200,
      json: async () => {
        throw new SyntaxError("Invalid JSON");
      },
    }),
    async () => {
      await assert.rejects(
        () => previewHistoricalStudyPlanRecovery(
          REVISION_ID,
          REQUEST,
        ),
        /invalid JSON response/,
      );
    },
  );
});


// M9.6.2J.1: The read-only API client must remain compatible
// with the additive authenticated proposal-token contract.

const SYNTHETIC_PROPOSAL_REFERENCE =
  "synthetic-recovery-reference-for-compatibility-tests-only";

for (const scenario of [
  {
    name: "ready with token",
    preview: READY_PREVIEW,
    token: SYNTHETIC_PROPOSAL_REFERENCE,
  },
  {
    name: "partial with token",
    preview: {
      ...READY_PREVIEW,
      status: "partial",
      unallocated_minutes: 35,
    },
    token: SYNTHETIC_PROPOSAL_REFERENCE,
  },
  {
    name: "ready with null token",
    preview: READY_PREVIEW,
    token: null,
  },
  {
    name: "review required with null token",
    preview: REVIEW_PREVIEW,
    token: null,
  },
]) {
  test(
    `FA2 token compatibility: ${scenario.name}`,
    async () => {
      const payload = {
        ...scenario.preview,
        proposal_token: scenario.token,
      };

      let calls = 0;

      await withMockFetch(
        async (url, options) => {
          calls += 1;

          assert.equal(url, API_PATH);
          assert.equal(options.method, "POST");

          const request = JSON.parse(options.body);

          assert.deepEqual(request, REQUEST);
          assert.equal(
            Object.hasOwn(request, "proposal_token"),
            false,
          );

          return okJson(payload);
        },
        async () => {
          const result =
            await previewHistoricalStudyPlanRecovery(
              REVISION_ID,
              REQUEST,
            );

          assert.deepEqual(result, payload);

          assert.equal(
            result.proposal_token,
            scenario.token,
          );
        },
      );

      assert.equal(calls, 1);
    },
  );
}


test("FA2: acceptance sends only the signed token and confirmation", async () => {
  const calls = [];
  const accepted = {
    source_revision_id: REVISION_ID,
    revision_id: "accepted-revision",
    revision_number: 3,
    plan: { plan_id: PLAN_ID },
  };

  await withMockFetch(
    async (url, options) => {
      calls.push({ url, options });
      return okJson(accepted);
    },
    async () => {
      assert.deepEqual(
        await acceptHistoricalStudyPlanRecovery(
          REVISION_ID,
          "synthetic-test-reference",
        ),
        accepted,
      );
    },
  );

  assert.equal(calls.length, 1);
  assert.equal(
    calls[0].url,
    `/api/v1/planning/revisions/${REVISION_ID}/recovery/accept`,
  );
  assert.equal(calls[0].options.method, "POST");
  assert.deepEqual(JSON.parse(calls[0].options.body), {
    proposal_token: "synthetic-test-reference",
    confirmed: true,
  });
});


test("FA2: acceptance preserves stale-proposal HTTP status", async () => {
  await withMockFetch(
    async () => ({
      ok: false,
      status: 409,
      json: async () => ({
        detail: "Recovery proposal is no longer eligible.",
      }),
    }),
    async () => {
      await assert.rejects(
        acceptHistoricalStudyPlanRecovery(
          REVISION_ID,
          "synthetic-test-reference",
        ),
        (error) => error.status === 409,
      );
    },
  );
});
