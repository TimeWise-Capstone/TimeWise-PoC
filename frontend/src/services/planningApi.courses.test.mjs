import test from "node:test";
import assert from "node:assert/strict";

import { deleteCourse } from "./planningApi.js";

const COURSE_ID = "cccccccc-cccc-4ccc-8ccc-cccccccccccc";

test("FA1: course removal uses the DELETE course API path", async () => {
  const originalFetch = globalThis.fetch;
  const calls = [];

  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return { ok: true, status: 204, json: async () => null };
  };

  try {
    await deleteCourse(COURSE_ID);

    assert.deepEqual(calls, [{
      url: `/api/v1/courses/${COURSE_ID}`,
      options: { method: "DELETE" },
    }]);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("FA1: blocked course removal shows the API reason", async () => {
  const originalFetch = globalThis.fetch;

  globalThis.fetch = async () => ({
    ok: false,
    status: 409,
    json: async () => ({
      detail: "Courses with confirmed assessments or planned tasks cannot be removed.",
    }),
  });

  try {
    await assert.rejects(deleteCourse(COURSE_ID), (error) => {
      assert.equal(error.status, 409);
      assert.match(error.message, /cannot be removed/);
      return true;
    });
  } finally {
    globalThis.fetch = originalFetch;
  }
});