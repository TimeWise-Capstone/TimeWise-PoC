import test from "node:test";
import assert from "node:assert/strict";

import {
  listStudyPlanRevisions,
  getHistoricalStudyPlanRevision,
} from "./planningApi.js";

test("FA2: revision listing uses the existing GET API path", async () => {
  const originalFetch = globalThis.fetch;
  const calls = [];

  const fixture = {
    plan_id: "11111111-1111-4111-8111-111111111111",
    revisions: [],
  };

  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });

    return {
      ok: true,
      status: 200,
      json: async () => fixture,
    };
  };

  try {
    const result = await listStudyPlanRevisions(fixture.plan_id);

    assert.deepEqual(result, fixture);

    assert.deepEqual(calls, [{
      url: `/api/v1/planning/plans/${fixture.plan_id}/revisions`,
      options: {},
    }]);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("FA2: archived revision detail uses the existing GET API path", async () => {
  const originalFetch = globalThis.fetch;
  const calls = [];

  const revisionId = "22222222-2222-4222-8222-222222222222";

  const fixture = {
    plan_id: "11111111-1111-4111-8111-111111111111",
    revision_id: revisionId,
    revision_number: 2,
    generated_at: "2026-11-24T08:00:00Z",
    snapshot_present: true,
    blocks: [],
  };

  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });

    return {
      ok: true,
      status: 200,
      json: async () => fixture,
    };
  };

  try {
    const result = await getHistoricalStudyPlanRevision(revisionId);

    assert.deepEqual(result, fixture);

    assert.deepEqual(calls, [{
      url: `/api/v1/planning/revisions/${revisionId}`,
      options: {},
    }]);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("FA2: revision IDs are safely URL-encoded", async () => {
  const originalFetch = globalThis.fetch;
  const urls = [];

  globalThis.fetch = async (url) => {
    urls.push(url);

    return {
      ok: true,
      status: 200,
      json: async () => ({}),
    };
  };

  try {
    await listStudyPlanRevisions("plan/with space");
    await getHistoricalStudyPlanRevision("revision/with space");

    assert.deepEqual(urls, [
      "/api/v1/planning/plans/plan%2Fwith%20space/revisions",
      "/api/v1/planning/revisions/revision%2Fwith%20space",
    ]);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("FA2: existing API error status is preserved", async () => {
  const originalFetch = globalThis.fetch;

  globalThis.fetch = async () => ({
    ok: false,
    status: 404,
    json: async () => ({
      detail: "Study plan revision not found.",
    }),
  });

  try {
    await assert.rejects(
      () => getHistoricalStudyPlanRevision(
        "33333333-3333-4333-8333-333333333333"
      ),
      (error) => {
        assert.equal(error.status, 404);
        assert.match(
          error.message,
          /Study plan revision not found/
        );
        return true;
      },
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("FA2: network errors retain existing API failure handling", async () => {
  const originalFetch = globalThis.fetch;

  globalThis.fetch = async () => {
    throw new Error("Network unavailable");
  };

  try {
    await assert.rejects(
      () => listStudyPlanRevisions(
        "11111111-1111-4111-8111-111111111111"
      ),
      /Cannot reach the TimeWise API/,
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});
