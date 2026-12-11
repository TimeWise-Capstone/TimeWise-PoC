import test from "node:test";
import assert from "node:assert/strict";

import { dateForWeek } from "./weekDates.js";

test("FA1: week 1 is due on the Friday of the first week", () => {
  assert.equal(dateForWeek("2026-01-05", 1), "2026-01-09");
});

test("FA1: later weeks count forward in whole weeks, across months", () => {
  assert.equal(dateForWeek("2026-01-05", 7), "2026-02-20");
  assert.equal(dateForWeek("2026-01-05", 14), "2026-04-10");
});

test("FA1: no date without a valid start date or week", () => {
  assert.equal(dateForWeek("", 3), "");
  assert.equal(dateForWeek("2026-01-05", null), "");
  assert.equal(dateForWeek("not a date", 3), "");
});
