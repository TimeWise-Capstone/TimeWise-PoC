import { useState } from "react";
import { generateDemoStudyPlan } from "../services/planningApi.js";
import "./TaskPriority.css";

const newTask = () => ({
  id: crypto.randomUUID(),
  course: "",
  title: "",
  dueAt: "",
  weight: "",
  estimatedMinutes: "",
  remainingMinutes: "",
  difficulty: "3",
});

const newWindow = () => ({ id: crypto.randomUUID(), startAt: "", endAt: "" });
const newCommitment = () => ({
  id: crypto.randomUUID(),
  title: "",
  startAt: "",
  endAt: "",
  confirmed: true,
});

function timestamp(value, label) {
  const date = new Date(value);
  if (!value || !Number.isFinite(date.getTime())) {
    throw new Error(`Enter a valid date and time for ${label}.`);
  }
  return date.toISOString();
}

function validMinutes(value, label, allowZero = false) {
  const number = Number(value);
  if (
    value === "" ||
    !Number.isInteger(number) ||
    number < (allowZero ? 0 : 1)
  ) {
    throw new Error(
      `${label} must be ${allowZero ? "zero or a positive" : "a positive"} whole number.`,
    );
  }
  return number;
}

function interval(startAt, endAt, label) {
  const start = timestamp(startAt, `${label} start`);
  const end = timestamp(endAt, `${label} end`);
  if (new Date(end) <= new Date(start)) {
    throw new Error(`${label} must end after it starts.`);
  }
  return { start_at: start, end_at: end };
}

function makeRequest(tasks, windows, commitments) {
  if (!tasks.length) throw new Error("Add at least one academic task.");
  if (!windows.length) throw new Error("Add at least one availability window.");

  const courseIds = new Map();
  const taskInputs = tasks.map((task, index) => {
    const name = task.title.trim();
    const course = task.course.trim();
    if (!name || !course) {
      throw new Error(`Task ${index + 1}: enter a course and task title.`);
    }
    const weight = Number(task.weight);
    if (
      task.weight === "" ||
      !Number.isFinite(weight) ||
      weight < 0 ||
      weight > 100
    ) {
      throw new Error(
        `Task ${index + 1}: grade weight must be between 0 and 100%.`,
      );
    }
    const estimated = validMinutes(
      task.estimatedMinutes,
      `Task ${index + 1} estimated effort`,
    );
    const remaining = validMinutes(
      task.remainingMinutes,
      `Task ${index + 1} remaining effort`,
      true,
    );
    const difficulty = validMinutes(
      task.difficulty,
      `Task ${index + 1} difficulty`,
    );
    if (difficulty > 5)
      throw new Error(`Task ${index + 1}: difficulty must be between 1 and 5.`);
    const courseKey = course.toLowerCase();
    if (!courseIds.has(courseKey))
      courseIds.set(courseKey, crypto.randomUUID());
    return {
      id: task.id,
      course_id: courseIds.get(courseKey),
      title: name,
      due_at: timestamp(task.dueAt, `Task ${index + 1} deadline`),
      weight_percent: weight,
      estimated_effort_minutes: estimated,
      remaining_effort_minutes: remaining,
      difficulty,
    };
  });

  return {
    student_id: crypto.randomUUID(),
    plan_id: crypto.randomUUID(),
    evaluated_at: new Date().toISOString(),
    tasks: taskInputs,
    availability: windows.map((window, index) => ({
      id: window.id,
      interval: interval(
        window.startAt,
        window.endAt,
        `Availability ${index + 1}`,
      ),
    })),
    commitments: commitments.map((commitment, index) => {
      if (!commitment.title.trim()) {
        throw new Error(`Commitment ${index + 1}: enter a title.`);
      }
      return {
        id: commitment.id,
        title: commitment.title.trim(),
        confirmed: commitment.confirmed,
        interval: interval(
          commitment.startAt,
          commitment.endAt,
          `Commitment ${index + 1}`,
        ),
      };
    }),
    max_block_minutes: 60,
  };
}

function localTime(iso) {
  return new Date(iso).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export default function TaskPriority() {
  const [tasks, setTasks] = useState([]);
  const [windows, setWindows] = useState([]);
  const [commitments, setCommitments] = useState([]);
  const [plan, setPlan] = useState(null);
  const [selectedTaskId, setSelectedTaskId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  function invalidatePlan() {
    setPlan(null);
    setSelectedTaskId(null);
    setError("");
  }

  function add(setter, factory) {
    invalidatePlan();
    setter((items) => [...items, factory()]);
  }

  function update(setter, id, field, value) {
    invalidatePlan();
    setter((items) =>
      items.map((item) =>
        item.id === id ? { ...item, [field]: value } : item,
      ),
    );
  }

  function remove(setter, id) {
    invalidatePlan();
    setter((items) => items.filter((item) => item.id !== id));
  }

  async function generate(event) {
    event.preventDefault();
    setError("");
    setPlan(null);
    setSelectedTaskId(null);

    let request;
    try {
      request = makeRequest(tasks, windows, commitments);
    } catch (failure) {
      setError(failure.message);
      return;
    }

    setLoading(true);
    try {
      const result = await generateDemoStudyPlan(request);
      setPlan(result);
    } catch (failure) {
      setError(failure.message || "Could not generate a study plan.");
    } finally {
      setLoading(false);
    }
  }

  const taskById = Object.fromEntries(tasks.map((task) => [task.id, task]));
  const selectedPriority = plan?.priorities.find(
    (priority) => priority.task_id === selectedTaskId,
  );
  const unallocated =
    plan?.allocations.reduce(
      (sum, item) => sum + item.unallocated_minutes,
      0,
    ) ?? 0;

  return (
    <section className="tp-page" aria-labelledby="tp-title">
      <div className="tp-page-head">
        <div>
          <h1 id="tp-title">Priority / Study Plan</h1>
          <div className="subtext tp-subtext">
            Enter your workload and availability. TimeWise generates explainable
            priorities and feasible study blocks from the scheduling API.
          </div>
        </div>
      </div>

      <form onSubmit={generate} className="panel tp-panel tw-planning-form">
        <fieldset disabled={loading} className="tw-planning-fieldset">
          <div className="tw-section-heading">
            <div>
              <h2>Academic Tasks</h2>
              <p className="tp-panel-subtext">No sample tasks are preloaded.</p>
            </div>
            <button
              className="btn"
              type="button"
              onClick={() => add(setTasks, newTask)}
            >
              Add Task
            </button>
          </div>
          {tasks.length === 0 && (
            <p className="tw-empty">Add a task to begin creating your plan.</p>
          )}
          {tasks.map((task, index) => (
            <div className="tw-entry" key={task.id}>
              <div className="tw-section-heading">
                <strong>Task {index + 1}</strong>
                <button
                  className="btn"
                  type="button"
                  onClick={() => remove(setTasks, task.id)}
                >
                  Remove
                </button>
              </div>
              <div className="tw-form-grid">
                <label>
                  Course
                  <input
                    required
                    value={task.course}
                    placeholder="Course code or name"
                    onChange={(event) =>
                      update(setTasks, task.id, "course", event.target.value)
                    }
                  />
                </label>
                <label>
                  Task title
                  <input
                    required
                    value={task.title}
                    placeholder="Assignment or assessment"
                    onChange={(event) =>
                      update(setTasks, task.id, "title", event.target.value)
                    }
                  />
                </label>
                <label>
                  Deadline
                  <input
                    required
                    type="datetime-local"
                    value={task.dueAt}
                    onChange={(event) =>
                      update(setTasks, task.id, "dueAt", event.target.value)
                    }
                  />
                </label>
                <label>
                  Grade weight (%)
                  <input
                    required
                    type="number"
                    min="0"
                    max="100"
                    step="0.01"
                    value={task.weight}
                    onChange={(event) =>
                      update(setTasks, task.id, "weight", event.target.value)
                    }
                  />
                </label>
                <label>
                  Estimated effort (minutes)
                  <input
                    required
                    type="number"
                    min="1"
                    step="1"
                    value={task.estimatedMinutes}
                    onChange={(event) =>
                      update(
                        setTasks,
                        task.id,
                        "estimatedMinutes",
                        event.target.value,
                      )
                    }
                  />
                </label>
                <label>
                  Remaining effort (minutes)
                  <input
                    required
                    type="number"
                    min="0"
                    step="1"
                    value={task.remainingMinutes}
                    onChange={(event) =>
                      update(
                        setTasks,
                        task.id,
                        "remainingMinutes",
                        event.target.value,
                      )
                    }
                  />
                </label>
                <label>
                  Difficulty (1–5)
                  <input
                    required
                    type="number"
                    min="1"
                    max="5"
                    step="1"
                    value={task.difficulty}
                    onChange={(event) =>
                      update(
                        setTasks,
                        task.id,
                        "difficulty",
                        event.target.value,
                      )
                    }
                  />
                </label>
              </div>
            </div>
          ))}

          <div className="tw-section-heading tw-section-divider">
            <div>
              <h2>Study Availability</h2>
              <p className="tp-panel-subtext">
                Add the periods in which you can study.
              </p>
            </div>
            <button
              className="btn"
              type="button"
              onClick={() => add(setWindows, newWindow)}
            >
              Add Availability
            </button>
          </div>
          {windows.length === 0 && (
            <p className="tw-empty">No available study time entered yet.</p>
          )}
          {windows.map((window, index) => (
            <div className="tw-entry" key={window.id}>
              <div className="tw-section-heading">
                <strong>Window {index + 1}</strong>
                <button
                  className="btn"
                  type="button"
                  onClick={() => remove(setWindows, window.id)}
                >
                  Remove
                </button>
              </div>
              <div className="tw-form-grid">
                <label>
                  Available from
                  <input
                    required
                    type="datetime-local"
                    value={window.startAt}
                    onChange={(event) =>
                      update(
                        setWindows,
                        window.id,
                        "startAt",
                        event.target.value,
                      )
                    }
                  />
                </label>
                <label>
                  Available until
                  <input
                    required
                    type="datetime-local"
                    value={window.endAt}
                    onChange={(event) =>
                      update(setWindows, window.id, "endAt", event.target.value)
                    }
                  />
                </label>
              </div>
            </div>
          ))}

          <div className="tw-section-heading tw-section-divider">
            <div>
              <h2>Commitments</h2>
              <p className="tp-panel-subtext">
                Optional classes, work, or other blocked periods.
              </p>
            </div>
            <button
              className="btn"
              type="button"
              onClick={() => add(setCommitments, newCommitment)}
            >
              Add Commitment
            </button>
          </div>
          {commitments.map((commitment, index) => (
            <div className="tw-entry" key={commitment.id}>
              <div className="tw-section-heading">
                <strong>Commitment {index + 1}</strong>
                <button
                  className="btn"
                  type="button"
                  onClick={() => remove(setCommitments, commitment.id)}
                >
                  Remove
                </button>
              </div>
              <div className="tw-form-grid">
                <label>
                  Commitment title
                  <input
                    required
                    value={commitment.title}
                    onChange={(event) =>
                      update(
                        setCommitments,
                        commitment.id,
                        "title",
                        event.target.value,
                      )
                    }
                  />
                </label>
                <label>
                  Starts
                  <input
                    required
                    type="datetime-local"
                    value={commitment.startAt}
                    onChange={(event) =>
                      update(
                        setCommitments,
                        commitment.id,
                        "startAt",
                        event.target.value,
                      )
                    }
                  />
                </label>
                <label>
                  Ends
                  <input
                    required
                    type="datetime-local"
                    value={commitment.endAt}
                    onChange={(event) =>
                      update(
                        setCommitments,
                        commitment.id,
                        "endAt",
                        event.target.value,
                      )
                    }
                  />
                </label>
                <label className="tw-checkbox">
                  <input
                    type="checkbox"
                    checked={commitment.confirmed}
                    onChange={(event) =>
                      update(
                        setCommitments,
                        commitment.id,
                        "confirmed",
                        event.target.checked,
                      )
                    }
                  />{" "}
                  Confirmed (blocks study time)
                </label>
              </div>
            </div>
          ))}

          <div className="tw-generate-row">
            <button className="btn primary" type="submit">
              {loading ? "Generating…" : "Generate Study Plan"}
            </button>
            <span className="tp-panel-subtext">
              PoC planning is stateless. This plan is not saved to an account.
            </span>
          </div>
        </fieldset>
      </form>

      {error && (
        <p role="alert" className="tw-error">
          {error}
        </p>
      )}

      {!plan && !error && (
        <p className="tw-empty tw-results-empty">
          No study plan generated yet. Enter your own academic data above.
        </p>
      )}

      {plan && (
        <div aria-label="Generated study plan" aria-live="polite">
          <section className="tp-summary-grid" aria-label="Study plan summary">
            <article className="tp-summary-card">
              <div className="tp-summary-label">Tasks Prioritized</div>
              <div className="tp-summary-value">{plan.priorities.length}</div>
            </article>
            <article className="tp-summary-card">
              <div className="tp-summary-label">Scheduled Study Time</div>
              <div className="tp-summary-value">
                {plan.total_scheduled_minutes} min
              </div>
            </article>
            <article className="tp-summary-card">
              <div className="tp-summary-label">Unallocated Study Work</div>
              <div className="tp-summary-value">{unallocated} min</div>
            </article>
            <article className="tp-summary-card">
              <div className="tp-summary-label">Plan Status</div>
              <div className="tp-summary-value tp-summary-value-long">
                {unallocated ? "Partially scheduled" : "All effort scheduled"}
              </div>
            </article>
          </section>

          <section className="tp-main-grid">
            <div className="panel tp-panel">
              <h2>Prioritized Academic Work</h2>
              <p className="tp-panel-subtext">
                Scores and factors are calculated by the TimeWise scheduling
                engine.
              </p>
              {plan.priorities.length === 0 && (
                <p>No tasks currently require prioritization.</p>
              )}
              {plan.priorities.map((priority) => {
                const task = taskById[priority.task_id];
                const allocation = plan.allocations.find(
                  (item) => item.task_id === priority.task_id,
                );
                return (
                  <article className="tp-task-card" key={priority.task_id}>
                    <div className="tp-task-top">
                      <div
                        className="tp-rank"
                        aria-label={`Priority rank ${priority.rank}`}
                      >
                        {priority.rank}
                      </div>
                      <div>
                        <div className="tp-task-title">
                          {task?.title || "Academic task"}
                        </div>
                        <div className="tp-task-meta">
                          {task?.course} · Due{" "}
                          {task?.dueAt &&
                            localTime(timestamp(task.dueAt, "deadline"))}
                        </div>
                      </div>
                      <div className="tp-priority-badge">
                        Score {priority.total_score}
                      </div>
                    </div>
                    <div className="tp-task-details">
                      <div className="tp-detail">
                        <span>Weight</span>
                        {task?.weight}%
                      </div>
                      <div className="tp-detail">
                        <span>Remaining Effort</span>
                        {task?.remainingMinutes} min
                      </div>
                      <div className="tp-detail">
                        <span>Allocated</span>
                        {allocation?.allocated_minutes ?? 0} min
                      </div>
                      <div className="tp-detail">
                        <span>Unallocated</span>
                        {allocation?.unallocated_minutes ?? 0} min
                      </div>
                    </div>
                    <div className="tp-action-row">
                      <button
                        className="btn primary"
                        type="button"
                        onClick={() =>
                          setSelectedTaskId((current) =>
                            current === priority.task_id
                              ? null
                              : priority.task_id,
                          )
                        }
                        aria-expanded={selectedTaskId === priority.task_id}
                      >
                        Why this?
                      </button>
                    </div>
                    {selectedTaskId === priority.task_id && (
                      <div className="tw-explanation">
                        <h3>Calculated priority factors</h3>
                        {priority.contributions.map((item) => (
                          <div className="tw-factor-row" key={item.factor}>
                            <strong>
                              {item.factor.replaceAll("_", " ")}: {item.points}{" "}
                              points
                            </strong>
                            <span>{item.reason}</span>
                          </div>
                        ))}
                        <p className="tp-panel-subtext">
                          Available study time before deadline:{" "}
                          {priority.available_minutes_before_deadline} min.
                          Individual capacity shortfall:{" "}
                          {priority.capacity_shortfall_minutes} min.
                        </p>
                      </div>
                    )}
                  </article>
                );
              })}
            </div>

            <div className="panel tp-panel">
              <h2>Recommended Study Blocks</h2>
              <p className="tp-panel-subtext">
                Blocks are generated within availability and exclude confirmed
                commitments.
              </p>
              {plan.blocks.length === 0 && (
                <p>No feasible study blocks were generated.</p>
              )}
              {plan.blocks.map((block) => (
                <article className="tp-block" key={block.id}>
                  <div className="tp-block-time">
                    {localTime(block.interval.start_at)} –{" "}
                    {localTime(block.interval.end_at)}
                  </div>
                  <div className="tp-block-task">
                    {taskById[block.task_id]?.title || "Academic task"} ·{" "}
                    {block.duration_minutes} min
                  </div>
                </article>
              ))}
              {unallocated > 0 && (
                <div className="tp-capacity-note">
                  {unallocated} minutes of required effort could not be
                  scheduled. Increase availability or review your workload.
                </div>
              )}
              <div className="tp-capacity-note">
                This is an unsaved planning result. Plan acceptance and manual
                block adjustment will be implemented with persistence and
                recovery workflows.
              </div>
            </div>
          </section>
        </div>
      )}
    </section>
  );
}
