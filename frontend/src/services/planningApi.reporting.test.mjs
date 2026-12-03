import test from "node:test";
import assert from "node:assert/strict";

import {
  listStudySessionReports,
  getStudySessionReport,
  submitStudySessionReport,
} from "./planningApi.js";

const REVISION_ID = "11111111-1111-4111-8111-111111111111";
const BLOCK_ID = "22222222-2222-4222-8222-222222222222";

const BASE =
  `/api/v1/planning/revisions/${REVISION_ID}`;

const reportRequest = {
  outcome: "partially_completed",
  completed_minutes: 25,
  reported_at: "2026-11-24T15:00:00Z",
};

const savedReport = {
  revision_id: REVISION_ID,
  plan_id: "33333333-3333-4333-8333-333333333333",
  block_id: BLOCK_ID,
  outcome: "partially_completed",
  planned_minutes: 60,
  completed_minutes: 25,
  unfinished_minutes: 35,
  reported_at: reportRequest.reported_at,
};

function okJson(data) {
  return {
    ok: true,
    status: 200,
    json: async () => data,
  };
}

async function withMockFetch(mock, operation) {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = mock;

  try {
    return await operation();
  } finally {
    globalThis.fetch = originalFetch;
  }
}

test("FA2: report listing uses authenticated GET API path", async () => {
  const calls = [];
  const fixture = {
    revision_id: REVISION_ID,
    reports: [savedReport],
  };

  await withMockFetch(
    async (url, options) => {
      calls.push({ url, options });
      return okJson(fixture);
    },
    async () => {
      const result = await listStudySessionReports(REVISION_ID);

      assert.deepEqual(result, fixture);
    },
  );

  assert.deepEqual(calls, [{
    url: `${BASE}/reports`,
    options: {},
  }]);
});

test("FA2: individual report retrieval uses GET", async () => {
  const calls = [];

  await withMockFetch(
    async (url, options) => {
      calls.push({ url, options });
      return okJson(savedReport);
    },
    async () => {
      const result = await getStudySessionReport(
        REVISION_ID,
        BLOCK_ID,
      );

      assert.deepEqual(result, savedReport);
    },
  );

  assert.deepEqual(calls, [{
    url: `${BASE}/blocks/${BLOCK_ID}/report`,
    options: {},
  }]);
});

test("FA2: progress submission uses PUT and exact request body", async () => {
  const calls = [];

  await withMockFetch(
    async (url, options) => {
      calls.push({ url, options });
      return okJson(savedReport);
    },
    async () => {
      const result = await submitStudySessionReport(
        REVISION_ID,
        BLOCK_ID,
        reportRequest,
      );

      assert.deepEqual(result, savedReport);
    },
  );

  assert.equal(calls.length, 1);
  assert.equal(
    calls[0].url,
    `${BASE}/blocks/${BLOCK_ID}/report`,
  );

  assert.equal(calls[0].options.method, "PUT");

  assert.deepEqual(calls[0].options.headers, {
    "Content-Type": "application/json",
  });

  assert.deepEqual(
    JSON.parse(calls[0].options.body),
    reportRequest,
  );

  assert.equal(
    Object.hasOwn(
      JSON.parse(calls[0].options.body),
      "student_id",
    ),
    false,
  );

  assert.equal(
    Object.hasOwn(
      JSON.parse(calls[0].options.body),
      "planned_minutes",
    ),
    false,
  );
});

test("FA2: all report URL identifiers are encoded", async () => {
  const calls = [];
  const revision = "revision/with space";
  const block = "block/with space";

  await withMockFetch(
    async (url, options) => {
      calls.push({ url, options });
      return okJson({});
    },
    async () => {
      await listStudySessionReports(revision);
      await getStudySessionReport(revision, block);
      await submitStudySessionReport(
        revision,
        block,
        reportRequest,
      );
    },
  );

  assert.deepEqual(
    calls.map((call) => call.url),
    [
      "/api/v1/planning/revisions/revision%2Fwith%20space/reports",
      "/api/v1/planning/revisions/revision%2Fwith%20space/blocks/block%2Fwith%20space/report",
      "/api/v1/planning/revisions/revision%2Fwith%20space/blocks/block%2Fwith%20space/report",
    ],
  );

  assert.deepEqual(
    calls.map((call) => call.options.method ?? "GET"),
    ["GET", "GET", "PUT"],
  );
});

test("FA2: conflicting report preserves HTTP 409", async () => {
  await withMockFetch(
    async () => ({
      ok: false,
      status: 409,
      json: async () => ({
        detail: "A different report already exists for this block.",
      }),
    }),
    async () => {
      await assert.rejects(
        () => submitStudySessionReport(
          REVISION_ID,
          BLOCK_ID,
          reportRequest,
        ),
        (error) => {
          assert.equal(error.status, 409);
          assert.match(
            error.message,
            /different report already exists/,
          );
          return true;
        },
      );
    },
  );
});

test("FA2: API authentication and validation failures are visible", async () => {
  const statuses = [401, 404, 422];

  for (const status of statuses) {
    await withMockFetch(
      async () => ({
        ok: false,
        status,
        json: async () => ({
          detail: `Reporting failure ${status}`,
        }),
      }),
      async () => {
        await assert.rejects(
          () => submitStudySessionReport(
            REVISION_ID,
            BLOCK_ID,
            reportRequest,
          ),
          (error) => {
            assert.equal(error.status, status);
            assert.match(
              error.message,
              /Reporting failure/,
            );
            return true;
          },
        );
      },
    );
  }
});

test("FA2: network errors retain existing failure handling", async () => {
  await withMockFetch(
    async () => {
      throw new Error("Network unavailable");
    },
    async () => {
      await assert.rejects(
        () => listStudySessionReports(REVISION_ID),
        /Cannot reach the TimeWise API/,
      );
    },
  );
});

test("FA2: invalid JSON responses are rejected", async () => {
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
        () => getStudySessionReport(
          REVISION_ID,
          BLOCK_ID,
        ),
        /invalid JSON response/,
      );
    },
  );
});
