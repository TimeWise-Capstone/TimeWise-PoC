import { test, expect } from "@playwright/test";

// Stateless scheduling API: no PostgreSQL writes.
const ENDPOINT = "/api/v1/demo/planning/generate";

const STUDENT = "00000000-0000-0000-0000-000000000001";
const PLAN = "00000000-0000-0000-0000-000000000002";
const COURSE = "00000000-0000-0000-0000-000000000003";

function futureDate() {
  const date = new Date();
  date.setUTCDate(date.getUTCDate() + 2);
  return date.toISOString().slice(0, 10);
}

function at(date, hour) {
  return `${date}T${String(hour).padStart(2, "0")}:00:00Z`;
}

function task(id, title, weight, dueAt, remaining = 90) {
  return {
    id,
    course_id: COURSE,
    title,
    due_at: dueAt,
    weight_percent: weight,
    estimated_effort_minutes: 180,
    remaining_effort_minutes: remaining,
    difficulty: 3,
  };
}

function payload(tasks, availability, commitments = []) {
  return {
    student_id: STUDENT,
    plan_id: PLAN,
    evaluated_at: new Date().toISOString(),
    max_block_minutes: 60,
    tasks,
    availability,
    commitments,
  };
}

test("live scheduler: conflict-free explainable plan @live", async ({
  request,
}) => {
  test.skip(process.env.TIMEWISE_LIVE_API !== "1");

  const date = futureDate();

  const body = payload(
    [
      task(
        "00000000-0000-0000-0000-00000000000b",
        "Complete Lab Report",
        25,
        at(date, 15),
      ),
      task(
        "00000000-0000-0000-0000-00000000000a",
        "Prepare for Midterm",
        90,
        at(date, 15),
      ),
    ],
    [
      {
        id: "00000000-0000-0000-0000-000000000014",
        interval: { start_at: at(date, 9), end_at: at(date, 12) },
      },
    ],
    [
      {
        id: "00000000-0000-0000-0000-000000000015",
        title: "Lecture",
        confirmed: true,
        interval: { start_at: at(date, 10), end_at: at(date, 11) },
      },
    ],
  );

  const response = await request.post(ENDPOINT, { data: body });
  expect(response.status(), await response.text()).toBe(200);

  const result = await response.json();

  expect(result.priorities).toHaveLength(2);
  expect(result.blocks).toHaveLength(3);
  expect(result.total_scheduled_minutes).toBe(120);
  expect(
    result.allocations.reduce((sum, item) => sum + item.unallocated_minutes, 0),
  ).toBe(60);

  expect(result.priorities[0].task_id).toBe(body.tasks[1].id);
  expect(result.priorities[0].contributions).toHaveLength(5);

  const lectureStart = Date.parse(at(date, 10));
  const lectureEnd = Date.parse(at(date, 11));

  for (const block of result.blocks) {
    const start = Date.parse(block.interval.start_at);
    const end = Date.parse(block.interval.end_at);

    expect(end <= lectureStart || start >= lectureEnd).toBeTruthy();
  }
});

test("live scheduler: revised remaining effort @live", async ({ request }) => {
  test.skip(process.env.TIMEWISE_LIVE_API !== "1");

  const date = futureDate();

  const body = payload(
    [
      task(
        "00000000-0000-0000-0000-00000000000a",
        "Revised Study Estimate",
        25,
        at(date, 15),
        240,
      ),
    ],
    [
      {
        id: "00000000-0000-0000-0000-000000000014",
        interval: { start_at: at(date, 9), end_at: at(date, 15) },
      },
    ],
  );

  const response = await request.post(ENDPOINT, { data: body });
  expect(response.status(), await response.text()).toBe(200);

  const result = await response.json();

  expect(result.total_scheduled_minutes).toBe(240);
  expect(result.allocations).toHaveLength(1);
  expect(result.allocations[0].unallocated_minutes).toBe(0);
  expect(result.blocks).toHaveLength(4);
});
