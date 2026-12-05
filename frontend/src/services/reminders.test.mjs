import test from "node:test";
import assert from "node:assert/strict";

import { describeWait, dueReminders } from "./reminders.js";

const NOW = new Date("2026-11-16T15:00:00Z");
const tasks = [
  { id: "t1", title: "Capstone report" },
  { id: "t2", title: "Cloud lab" },
];

function block(id, taskId, startMinutesFromNow, durationMinutes = 60) {
  const start = new Date(NOW.getTime() + startMinutesFromNow * 60000);
  const end = new Date(start.getTime() + durationMinutes * 60000);
  return {
    id,
    task_id: taskId,
    interval: { start_at: start.toISOString(), end_at: end.toISOString() },
  };
}

const prefs = { lead_time_minutes: 30, in_app_enabled: true };

test("FA3: blocks starting within the lead time are due, soonest first", () => {
  const plan = {
    blocks: [
      block("b-late", "t1", 25),
      block("b-soon", "t2", 10),
      block("b-far", "t1", 31),
      block("b-started", "t2", -5),
    ],
  };
  const due = dueReminders(plan, tasks, prefs, NOW);
  assert.deepEqual(due.map((r) => r.blockId), ["b-soon", "b-late"]);
  assert.equal(due[0].title, "Cloud lab");
  assert.equal(due[0].minutesUntil, 10);
});

test("FA3: lead time boundary is inclusive, start time is exclusive", () => {
  const plan = { blocks: [block("edge", "t1", 30), block("now", "t1", 0)] };
  assert.deepEqual(dueReminders(plan, tasks, prefs, NOW).map((r) => r.blockId), ["edge"]);
});

test("FA3: no reminders when in-app is off, lead is 0, or no plan", () => {
  const plan = { blocks: [block("b", "t1", 5)] };
  assert.deepEqual(dueReminders(plan, tasks, { ...prefs, in_app_enabled: false }, NOW), []);
  assert.deepEqual(dueReminders(plan, tasks, { ...prefs, lead_time_minutes: 0 }, NOW), []);
  assert.deepEqual(dueReminders(null, tasks, prefs, NOW), []);
  assert.deepEqual(dueReminders(plan, tasks, null, NOW), []);
});

test("FA3: dismissed blocks and malformed blocks are skipped", () => {
  const plan = {
    blocks: [
      block("b1", "t1", 5),
      block("b2", "missing-task", 6),
      { id: "bad", task_id: "t1", interval: { start_at: "nope", end_at: null } },
    ],
  };
  const due = dueReminders(plan, tasks, prefs, NOW, new Set(["b1"]));
  assert.deepEqual(due.map((r) => r.blockId), ["b2"]);
  assert.equal(due[0].title, "Study block");
});

test("FA3: wait text", () => {
  assert.equal(describeWait(1), "in 1 minute");
  assert.equal(describeWait(12), "in 12 minutes");
  assert.equal(describeWait(60), "in 1 hour");
  assert.equal(describeWait(75), "in 1 hour 15 min");
});
