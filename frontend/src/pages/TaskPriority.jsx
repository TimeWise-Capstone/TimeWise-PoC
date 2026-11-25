import { useEffect, useState } from "react";
import {
  generatePersistentStudyPlan,
  getLatestPersistentStudyPlan,
  listCourses,
  listAcademicTasks,
  saveAcademicTask,
  listStudyAvailability,
  saveStudyAvailability,
  listStudentCommitments,
  saveStudentCommitment,
} from "../services/planningApi.js";
import "./TaskPriority.css";
import StudyPlanHistory from "../components/StudyPlanHistory.jsx";

const newTask = () => ({
  id: crypto.randomUUID(),
  persisted: false,
  dirty: true,
  course: "",
  title: "",
  dueAt: "",
  weight: "",
  estimatedMinutes: "",
  remainingMinutes: "",
  difficulty: "3",
});

const newWindow = () => ({
  id: crypto.randomUUID(),
  startAt: "",
  endAt: "",
  persisted: false,
  dirty: true,
});
const newCommitment = () => ({
  id: crypto.randomUUID(),
  persisted: false,
  dirty: true,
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

function academicTaskPayload(task, index) {
  const name = task.title.trim();
  const courseId = task.course.trim();

  if (!name || !courseId) {
    throw new Error(
      `Task ${index + 1}: select a course and enter a task title.`,
    );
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

  if (difficulty > 5) {
    throw new Error(
      `Task ${index + 1}: difficulty must be between 1 and 5.`,
    );
  }

  return {
    course_id: courseId,
    title: name,
    due_at: timestamp(task.dueAt, `Task ${index + 1} deadline`),
    weight_percent: weight,
    estimated_effort_minutes: estimated,
    remaining_effort_minutes: remaining,
    difficulty,
    source_assessment_id: task.sourceAssessmentId ?? null,
  };
}

function datetimeLocal(iso) {
  const date = new Date(iso);

  if (!Number.isFinite(date.getTime())) {
    throw new Error("Saved academic task has an invalid deadline.");
  }

  const local = new Date(
    date.getTime() - date.getTimezoneOffset() * 60000,
  );

  return local.toISOString().slice(0, 16);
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
  const [tasksLoading, setTasksLoading] = useState(true);
  const [tasksError, setTasksError] = useState("");
  const [taskSaveError, setTaskSaveError] = useState("");
  const [savingTaskId, setSavingTaskId] = useState(null);

  const [availabilityLoading, setAvailabilityLoading] = useState(true);
  const [availabilityError, setAvailabilityError] = useState("");
  const [availabilitySaveError, setAvailabilitySaveError] = useState("");
  const [savingWindowId, setSavingWindowId] = useState(null);

  const [commitmentsLoading, setCommitmentsLoading] = useState(true);
  const [commitmentsError, setCommitmentsError] = useState("");
  const [commitmentSaveError, setCommitmentSaveError] = useState("");
  const [savingCommitmentId, setSavingCommitmentId] = useState(null);

  const [courses, setCourses] = useState([]);
  const [coursesLoading, setCoursesLoading] = useState(true);
  const [coursesError, setCoursesError] = useState("");

  useEffect(() => {
    let active = true;

    listCourses()
      .then((records) => {
        if (!Array.isArray(records)) {
          throw new Error("Courses API returned an invalid list.");
        }

        if (active) {
          setCourses(records);
        }
      })
      .catch((failure) => {
        if (active) {
          setCoursesError(failure.message || "Could not load saved courses.");
        }
      })
      .finally(() => {
        if (active) {
          setCoursesLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;

    listAcademicTasks()
      .then((records) => {
        if (!Array.isArray(records)) {
          throw new Error("Academic tasks API returned an invalid list.");
        }

        const savedTasks = records.map((record) => ({
          id: record.id,
          course: record.course_id,
          title: record.title,
          dueAt: datetimeLocal(record.due_at),
          weight: String(record.weight_percent),
          estimatedMinutes: String(record.estimated_effort_minutes),
          remainingMinutes: String(record.remaining_effort_minutes),
          difficulty: String(record.difficulty),
          sourceAssessmentId: record.source_assessment_id ?? null,
          persisted: true,
          dirty: false,
        }));

        if (active) setTasks(savedTasks);
      })
      .catch((failure) => {
        if (active) {
          setTasksError(
            failure.message || "Could not load saved tasks.",
          );
        }
      })
      .finally(() => {
        if (active) setTasksLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;

    listStudyAvailability()
      .then((records) => {
        if (!Array.isArray(records)) {
          throw new Error("Availability API returned an invalid list.");
        }

        const savedWindows = records.map((record) => ({
          id: record.id,
          startAt: datetimeLocal(record.interval.start_at),
          endAt: datetimeLocal(record.interval.end_at),
          persisted: true,
          dirty: false,
        }));

        if (active) {
          setWindows(savedWindows);
        }
      })
      .catch((failure) => {
        if (active) {
          setAvailabilityError(
            failure.message || "Could not load saved availability.",
          );
        }
      })
      .finally(() => {
        if (active) {
          setAvailabilityLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;

    listStudentCommitments()
      .then((records) => {
        if (!Array.isArray(records)) {
          throw new Error("Commitments API returned an invalid list.");
        }

        const savedCommitments = records.map((record) => ({
          id: record.id,
          title: record.title,
          startAt: datetimeLocal(record.interval.start_at),
          endAt: datetimeLocal(record.interval.end_at),
          confirmed: record.confirmed,
          persisted: true,
          dirty: false,
        }));

        if (active) {
          setCommitments(savedCommitments);
        }
      })
      .catch((failure) => {
        if (active) {
          setCommitmentsError(
            failure.message || "Could not load saved commitments.",
          );
        }
      })
      .finally(() => {
        if (active) {
          setCommitmentsLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, []);

  const [plan, setPlan] = useState(null);
  const [acceptanceBusy, setAcceptanceBusy] = useState(false);
  const [acceptanceNotice, setAcceptanceNotice] = useState("");
  const [historyVersion, setHistoryVersion] = useState(0);
  // Retain the same ID when regenerating, even if edits hide the old result.
  const [persistedPlanId, setPersistedPlanId] = useState(null);
  const [planOrigin, setPlanOrigin] = useState(null);
  const [recoveryLoading, setRecoveryLoading] = useState(true);
  const [recoveryError, setRecoveryError] = useState("");
  const [recoveredPlanHidden, setRecoveredPlanHidden] = useState(false);
  const [selectedTaskId, setSelectedTaskId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Read-only recovery. React StrictMode may replay this effect in development.
  useEffect(() => {
    let active = true;

    getLatestPersistentStudyPlan()
      .then((saved) => {
        if (
          !saved ||
          typeof saved.plan_id !== "string" ||
          !Array.isArray(saved.blocks) ||
          !Array.isArray(saved.priorities) ||
          !Array.isArray(saved.allocations) ||
          !Number.isFinite(saved.total_scheduled_minutes) ||
          typeof saved.explanation_available !== "boolean"
        ) {
          throw new Error("Saved plan API returned an invalid response.");
        }

        if (active) {
          setPlan(saved);
          setPersistedPlanId(saved.plan_id);
          setPlanOrigin("saved");
        }
      })
      .catch((failure) => {
        // A missing plan is an expected first-use state, not a failure.
        if (active && failure.status !== 404) {
          setRecoveryError(
            failure.message || "Could not load the latest saved plan.",
          );
        }
      })
      .finally(() => {
        if (active) setRecoveryLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  function invalidatePlan() {
    if (planOrigin === "saved") setRecoveredPlanHidden(true);
    setPlan(null);
    setPlanOrigin(null);
    setSelectedTaskId(null);
    setError("");
    // A failed recovery must remain visible until a fresh page load.
  }

  function add(setter, factory) {
    invalidatePlan();
    setter((items) => [...items, factory()]);
  }

  function update(setter, id, field, value) {
    invalidatePlan();
    setter((items) =>
      items.map((item) =>
        item.id === id ? { ...item, [field]: value, dirty: true } : item,
      ),
    );
  }

  function remove(setter, id) {
    invalidatePlan();
    setter((items) => items.filter((item) => item.id !== id));
  }

  async function saveTask(taskId) {
    const task = tasks.find((item) => item.id === taskId);
    if (!task) return;

    setTaskSaveError("");

    let payload;

    try {
      payload = academicTaskPayload(task, tasks.indexOf(task));
    } catch (failure) {
      setTaskSaveError(failure.message);
      return;
    }

    setSavingTaskId(taskId);

    try {
      const saved = await saveAcademicTask(taskId, payload);

      if (saved.id !== taskId) {
        throw new Error("Unexpected task ID returned by API.");
      }

      setTasks((items) =>
        items.map((item) =>
          item.id === taskId
            ? { ...item, persisted: true, dirty: false }
            : item,
        ),
      );
    } catch (failure) {
      setTaskSaveError(
        failure.message || "Could not save academic task.",
      );
    } finally {
      setSavingTaskId(null);
    }
  }

  async function saveAvailability(windowId) {
    const availability = windows.find((item) => item.id === windowId);
    if (!availability) return;

    setAvailabilitySaveError("");

    let payload;

    try {
      payload = {
        interval: interval(
          availability.startAt,
          availability.endAt,
          "Study availability",
        ),
      };
    } catch (failure) {
      setAvailabilitySaveError(failure.message);
      return;
    }

    setSavingWindowId(windowId);

    try {
      const saved = await saveStudyAvailability(windowId, payload);

      if (saved.id !== windowId) {
        throw new Error("Unexpected availability ID returned by API.");
      }

      setWindows((items) =>
        items.map((item) =>
          item.id === windowId
            ? { ...item, persisted: true, dirty: false }
            : item,
        ),
      );
    } catch (failure) {
      setAvailabilitySaveError(
        failure.message || "Could not save study availability.",
      );
    } finally {
      setSavingWindowId(null);
    }
  }

  async function saveCommitment(commitmentId) {
    const commitment = commitments.find(
      (item) => item.id === commitmentId,
    );

    if (!commitment) return;

    setCommitmentSaveError("");

    let payload;

    try {
      if (!commitment.title.trim()) {
        throw new Error("Enter a commitment title.");
      }

      payload = {
        title: commitment.title.trim(),
        interval: interval(
          commitment.startAt,
          commitment.endAt,
          "Commitment",
        ),
        confirmed: Boolean(commitment.confirmed),
      };
    } catch (failure) {
      setCommitmentSaveError(failure.message);
      return;
    }

    setSavingCommitmentId(commitmentId);

    try {
      const saved = await saveStudentCommitment(
        commitmentId,
        payload,
      );

      if (saved.id !== commitmentId) {
        throw new Error("Unexpected commitment ID returned by API.");
      }

      setCommitments((items) =>
        items.map((item) =>
          item.id === commitmentId
            ? { ...item, persisted: true, dirty: false }
            : item,
        ),
      );
    } catch (failure) {
      setCommitmentSaveError(
        failure.message || "Could not save commitment.",
      );
    } finally {
      setSavingCommitmentId(null);
    }
  }

  const hasUnsavedInputs = [...tasks, ...windows, ...commitments].some(
    (item) => !item.persisted || item.dirty,
  );

  async function refreshAfterAcceptance(accepted) {
    setAcceptanceNotice(
      `Recovery saved successfully. Revision ${accepted.revision_number} was accepted.`,
    );

    try {
      // Reload authoritative saved state rather than subtracting
      // effort again in JavaScript or treating the receipt as
      // necessarily the current plan.
      const [saved, records] = await Promise.all([
        getLatestPersistentStudyPlan(),
        listAcademicTasks(),
      ]);

      if (
        !saved ||
        typeof saved.plan_id !== "string" ||
        !Array.isArray(saved.blocks) ||
        !Array.isArray(saved.priorities) ||
        !Array.isArray(saved.allocations) ||
        !Number.isFinite(saved.total_scheduled_minutes) ||
        typeof saved.explanation_available !== "boolean" ||
        !Array.isArray(records)
      ) {
        throw new Error("Invalid saved state.");
      }

      const refreshedTasks = records.map((record) => ({
        id: record.id,
        course: record.course_id,
        title: record.title,
        dueAt: datetimeLocal(record.due_at),
        weight: String(record.weight_percent),
        estimatedMinutes: String(record.estimated_effort_minutes),
        remainingMinutes: String(record.remaining_effort_minutes),
        difficulty: String(record.difficulty),
        sourceAssessmentId: record.source_assessment_id ?? null,
        persisted: true,
        dirty: false,
      }));

      setTasks(refreshedTasks);
      setPlan(saved);
      setPersistedPlanId(saved.plan_id);
      setPlanOrigin("saved");
      setSelectedTaskId(null);
      setRecoveredPlanHidden(false);
      setRecoveryError("");
      setTasksError("");
      setHistoryVersion((version) => version + 1);
    } catch {
      // Acceptance succeeded, but the local display could
      // not be refreshed. Prevent stale task saves.
      setPlan(null);
      setTasksError("Recovery was saved. Reload to refresh academic effort.");
      setRecoveryError("Recovery was saved. Reload to retrieve the updated plan.");
    }
  }

  async function generate(event) {
    event.preventDefault();
    if (acceptanceBusy) return;
    setError("");

    if (recoveryLoading || recoveryError) {
      setError("Saved-plan recovery must succeed before generating. Refresh to retry.");
      return;
    }
    if (hasUnsavedInputs) {
      setError("Save every task, availability window, and commitment before generating.");
      return;
    }
    if (!tasks.length) {
      setError("Add and save at least one academic task.");
      return;
    }
    if (!windows.length) {
      setError("Add and save at least one availability window.");
      return;
    }

    // The backend reads validated inputs from PostgreSQL. Never send a
    // fabricated student ID or override saved inputs with unsaved UI values.
    const planId = persistedPlanId ?? crypto.randomUUID();
    const request = {
      evaluated_at: new Date().toISOString(),
      max_block_minutes: 60,
    };

    setLoading(true);
    setRecoveredPlanHidden(false);
    setPlan(null);
    setPlanOrigin(null);
    setSelectedTaskId(null);
    try {
      const result = await generatePersistentStudyPlan(planId, request);
      if (
        !result ||
        result.plan_id !== planId ||
        !Array.isArray(result.blocks) ||
        !Array.isArray(result.priorities) ||
        !Array.isArray(result.allocations) ||
        !Number.isFinite(result.total_scheduled_minutes) ||
        result.explanation_available !== true
      ) {
        throw new Error(
          "Saved plan response was invalid. Refresh to recover the persisted result.",
        );
      }
      setPersistedPlanId(planId);
      setPlan(result);
      setPlanOrigin("generated");
    } catch (failure) {
      setError(failure.message || "Could not save the generated study plan.");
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
        <fieldset
          disabled={
            acceptanceBusy ||
            loading ||
            recoveryLoading ||
            tasksLoading ||
            availabilityLoading ||
            Boolean(tasksError) ||
            Boolean(availabilityError) ||
            Boolean(savingTaskId) ||
            Boolean(savingWindowId) ||
            commitmentsLoading ||
            Boolean(commitmentsError) ||
            Boolean(savingCommitmentId)
          }
          className="tw-planning-fieldset"
        >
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

          {coursesError && (
            <p role="alert" className="tw-error">
              Could not load courses: {coursesError}
            </p>
          )}
          {!coursesLoading && !coursesError && courses.length === 0 && (
            <p className="tp-panel-subtext">
              Create a course in Academic Intake before adding academic tasks.
            </p>
          )}

          {tasksLoading && (
            <p className="tp-panel-subtext">Loading saved tasks...</p>
          )}
          {tasksError && (
            <p role="alert" className="tw-error">
              Could not load tasks: {tasksError}. Refresh to retry.
            </p>
          )}
          {taskSaveError && (
            <p role="alert" className="tw-error">{taskSaveError}</p>
          )}
          {!tasksLoading && !tasksError && tasks.length === 0 && (
            <p className="tw-empty">Add a task to begin creating your plan.</p>
          )}
          {tasks.map((task, index) => (
            <div className="tw-entry" key={task.id}>
              <div className="tw-section-heading">
                <strong>Task {index + 1}</strong>
                <div className="tp-action-row">
                  {!task.persisted && (
                    <button
                      className="btn"
                      type="button"
                      onClick={() => remove(setTasks, task.id)}
                    >
                      Remove Draft
                    </button>
                  )}
                  <button
                    className="btn"
                    type="button"
                    onClick={() => saveTask(task.id)}
                  >
                    {savingTaskId === task.id
                      ? "Saving..."
                      : task.persisted
                        ? "Save Changes"
                        : "Save Task"}
                  </button>
                </div>
              </div>
              {task.persisted && (
                <p className="tp-panel-subtext">
                  Course cannot be changed after saving.
                  Other edits require Save Changes.
                  Permanent deletion is not supported yet.
                </p>
              )}
              <div className="tw-form-grid">
                <label>
                  Course
                  <select
                    required
                    disabled={
                      task.persisted ||
                      coursesLoading ||
                      Boolean(coursesError) ||
                      courses.length === 0
                    }
                    value={task.course}
                    onChange={(event) =>
                      update(setTasks, task.id, "course", event.target.value)
                    }
                  >
                    <option value="">
                      {coursesLoading
                        ? "Loading courses..."
                        : courses.length === 0
                          ? "No saved courses"
                          : "Select a saved course"}
                    </option>
                    {courses.map((course) => (
                      <option key={course.id} value={course.id}>
                        {course.code} — {course.name}
                      </option>
                    ))}
                  </select>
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
          {availabilityLoading && (
            <p className="tp-panel-subtext">
              Loading saved availability...
            </p>
          )}

          {availabilityError && (
            <p role="alert" className="tw-error">
              Could not load availability: {availabilityError}.
              Refresh to retry.
            </p>
          )}

          {availabilitySaveError && (
            <p role="alert" className="tw-error">
              {availabilitySaveError}
            </p>
          )}

          {!availabilityLoading &&
            !availabilityError &&
            windows.length === 0 && (
              <p className="tw-empty">
                No available study time entered yet.
              </p>
            )}
          {windows.map((window, index) => (
            <div className="tw-entry" key={window.id}>
              <div className="tw-section-heading">
                <strong>Window {index + 1}</strong>
                <div className="tp-action-row">
                  {!window.persisted && (
                    <button
                      className="btn"
                      type="button"
                      onClick={() => remove(setWindows, window.id)}
                    >
                      Remove Draft
                    </button>
                  )}
                  <button
                    className="btn"
                    type="button"
                    onClick={() => saveAvailability(window.id)}
                  >
                    {savingWindowId === window.id
                      ? "Saving..."
                      : window.persisted
                        ? "Save Changes"
                        : "Save Availability"}
                  </button>
                </div>
              </div>

              {window.persisted && (
                <p className="tp-panel-subtext">
                  Previously saved. Edits require Save Changes.
                  Permanent deletion is not supported yet.
                </p>
              )}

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
          {commitmentsLoading && (
            <p className="tp-panel-subtext">
              Loading saved commitments...
            </p>
          )}

          {commitmentsError && (
            <p role="alert" className="tw-error">
              Could not load commitments: {commitmentsError}.
              Refresh to retry.
            </p>
          )}

          {commitmentSaveError && (
            <p role="alert" className="tw-error">
              {commitmentSaveError}
            </p>
          )}

          {commitments.map((commitment, index) => (
            <div className="tw-entry" key={commitment.id}>
              <div className="tw-section-heading">
                <strong>Commitment {index + 1}</strong>
                <div className="tp-action-row">
                  {!commitment.persisted && (
                    <button
                      className="btn"
                      type="button"
                      onClick={() =>
                        remove(setCommitments, commitment.id)
                      }
                    >
                      Remove Draft
                    </button>
                  )}
                  <button
                    className="btn"
                    type="button"
                    onClick={() => saveCommitment(commitment.id)}
                  >
                    {savingCommitmentId === commitment.id
                      ? "Saving..."
                      : commitment.persisted
                        ? "Save Changes"
                        : "Save Commitment"}
                  </button>
                </div>
              </div>

              {commitment.persisted && (
                <p className="tp-panel-subtext">
                  Previously saved. Edits require Save Changes.
                  Permanent deletion is not supported yet.
                </p>
              )}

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
            <button
              className="btn primary"
              type="submit"
              disabled={hasUnsavedInputs || Boolean(recoveryError)}
            >
              {loading ? "Generating…" : "Generate Study Plan"}
            </button>
            <span className="tp-panel-subtext">
              {recoveryError
                ? "Cannot safely generate while the latest saved plan is unavailable. Refresh to retry."
                : hasUnsavedInputs
                  ? "Save every new or edited input before generating a plan."
                  : "Generation saves this plan and its explanations to PostgreSQL."}
            </span>
          </div>
        </fieldset>
      </form>

      {recoveryLoading && (
        <p role="status" className="tp-panel-subtext">
          Loading your latest saved study plan...
        </p>
      )}
      {recoveryError && (
        <p role="alert" className="tw-error">
          Could not recover saved plan: {recoveryError}
        </p>
      )}
      {error && (
        <p role="alert" className="tw-error">
          {error}
        </p>
      )}

      {!plan && !error && !recoveryLoading && !recoveryError && (
        <p className="tw-empty tw-results-empty">
          {recoveredPlanHidden
            ? "The recovered plan is hidden because you changed the inputs. Your previously saved plan remains in PostgreSQL; refresh to recover it. Save edited inputs before generating a new plan."
            : "No study plan generated yet. Save your academic data above, then generate."}
        </p>
      )}

      {acceptanceNotice && (
        <p role="status" className="tp-panel-subtext">
          {acceptanceNotice}
        </p>
      )}

      {plan && (
        <div aria-label="Generated study plan" aria-live="polite">
          {planOrigin === "saved" && (
            <p role="status" className="tp-panel-subtext">
              Recovered saved study plan
              {plan.evaluated_at && (
                <> (evaluated {localTime(plan.evaluated_at)})</>
              )}.
              Priority explanations and allocations reflect that saved run;
              task titles, weight, and remaining effort reflect current records.
            </p>
          )}
          {planOrigin === "generated" && (
            <p role="status" className="tp-panel-subtext">
              Study plan saved to PostgreSQL. Refresh to verify recovery.
            </p>
          )}
          {planOrigin === "saved" && !plan.explanation_available && (
            <p className="tp-panel-subtext">
              This older saved plan has no stored priority explanations.
            </p>
          )}
          {persistedPlanId && (
            <StudyPlanHistory
              key={`${persistedPlanId}:${historyVersion}`}
              planId={persistedPlanId}
              taskById={taskById}
              canAccept={
                !hasUnsavedInputs &&
                !loading &&
                !tasksLoading &&
                !availabilityLoading &&
                !commitmentsLoading &&
                !tasksError &&
                !availabilityError &&
                !commitmentsError &&
                !recoveryError &&
                !savingTaskId &&
                !savingWindowId &&
                !savingCommitmentId
              }
              acceptanceBusy={acceptanceBusy}
              onAcceptanceBusyChange={setAcceptanceBusy}
              onAccepted={refreshAfterAcceptance}
            />
          )}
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
                          {courses.find((course) => course.id === task?.course)
                            ?.code || "Course"}{" "}
                          · Due{" "}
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
                        <span>{planOrigin === "saved" ? "Current Weight" : "Weight"}</span>
                        {task?.weight}%
                      </div>
                      <div className="tp-detail">
                        <span>{planOrigin === "saved" ? "Current Remaining Effort" : "Remaining Effort"}</span>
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
                {planOrigin === "saved"
                  ? "Recovered from PostgreSQL. Use plan history to review and confirm adaptive recovery. Manual block adjustment is not implemented yet."
                  : "Saved to PostgreSQL. Use plan history to review and confirm adaptive recovery. Manual block adjustment is not implemented yet."}
              </div>
            </div>
          </section>
        </div>
      )}
    </section>
  );
}
