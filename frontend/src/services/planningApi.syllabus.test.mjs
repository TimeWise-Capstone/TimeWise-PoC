import test from "node:test";
import assert from "node:assert/strict";

import { extractSyllabus } from "./planningApi.js";

test("FA1: course outline upload posts the PDF bytes to the extract API", async () => {
  const originalFetch = globalThis.fetch;
  const calls = [];
  const file = { name: "syllabus.pdf" };
  const fixture = {
    course: { code: "INFO49635", name: "Capstone", term: "Fall 2026" },
    candidates: [
      { title: "Midterm", weight_percent: "25", due_date: "2026-10-21", issues: [] },
    ],
  };

  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return { ok: true, status: 200, json: async () => fixture };
  };

  try {
    const result = await extractSyllabus(file);

    assert.deepEqual(result, fixture);
    assert.deepEqual(calls, [{
      url: "/api/v1/syllabus/extract",
      options: {
        method: "POST",
        headers: { "Content-Type": "application/pdf" },
        body: file,
      },
    }]);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("FA1: unreadable PDF shows the API reason", async () => {
  const originalFetch = globalThis.fetch;

  globalThis.fetch = async () => ({
    ok: false,
    status: 422,
    json: async () => ({ detail: "No readable text found. Scanned PDFs are not supported." }),
  });

  try {
    await assert.rejects(extractSyllabus({}), (error) => {
      assert.equal(error.status, 422);
      assert.match(error.message, /Scanned PDFs/);
      return true;
    });
  } finally {
    globalThis.fetch = originalFetch;
  }
});
