import { useRef, useState } from "react";
import StudySessionProgress from "./StudySessionProgress.jsx";
import StudyPlanRecoveryPreview from "./StudyPlanRecoveryPreview.jsx";

import {
  listStudyPlanRevisions,
  getHistoricalStudyPlanRevision,
} from "../services/planningApi.js";

function formatHistoricalTime(value) {
  if (!value) return "Time unavailable";

  const date = new Date(value);

  if (!Number.isFinite(date.getTime())) {
    return "Time unavailable";
  }

  return date.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function HistoricalPlanningEvidence({ detail, taskById }) {
  const available =
    detail.explanation_available === true &&
    Array.isArray(detail.priorities) &&
    Array.isArray(detail.allocations);

  function taskTitle(taskId) {
    return taskById[taskId]?.title ?? `Study task (${taskId})`;
  }

  return (
    <section aria-label="Historical planning evidence">
      <h3>Historical Planning Evidence</h3>

      <p className="tp-panel-subtext">
        Original saved planning evidence for this revision.
        Task titles may reflect current academic records.
        Priority scores are not recalculated.
      </p>

      {Number.isInteger(detail.total_scheduled_minutes) && (
        <p>
          Scheduled effort: {detail.total_scheduled_minutes} min
        </p>
      )}

      {!available ? (
        <p className="tp-panel-subtext">
          Historical explanations are unavailable for this revision.
        </p>
      ) : (
        <>
          <p className="tp-panel-subtext">
            Original evaluation:{" "}
            {formatHistoricalTime(detail.evaluated_at)}
          </p>

          <p>
            Unallocated effort:{" "}
            {detail.allocations.reduce(
              (total, item) => total + item.unallocated_minutes,
              0,
            )} min
          </p>

          <h4>Original Priority Rankings</h4>

          {detail.priorities.length === 0 ? (
            <p className="tp-panel-subtext">
              No priority rankings were recorded for this revision.
            </p>
          ) : (
            <ol aria-label="Original priority rankings">
              {detail.priorities.map((priority) => (
                <li key={priority.task_id}>
                  <strong>
                    Rank {priority.rank}: {taskTitle(priority.task_id)}
                  </strong>

                  <p>Priority score: {priority.total_score}</p>

                  <p className="tp-panel-subtext">
                    Available before deadline:{" "}
                    {priority.available_minutes_before_deadline} min
                    {" ? "}
                    Capacity shortfall:{" "}
                    {priority.capacity_shortfall_minutes} min
                  </p>

                  <ul>
                    {priority.contributions.map((contribution) => (
                      <li key={contribution.factor}>
                        <strong>
                          {contribution.factor.replaceAll("_", " ")}
                          {": "}
                          {contribution.points} points
                        </strong>
                        <div>{contribution.reason}</div>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ol>
          )}

          <h4>Original Task Allocations</h4>

          {detail.allocations.length === 0 ? (
            <p className="tp-panel-subtext">
              No task allocations were recorded for this revision.
            </p>
          ) : (
            <ul aria-label="Original task allocations">
              {detail.allocations.map((allocation) => (
                <li key={allocation.task_id}>
                  <strong>{taskTitle(allocation.task_id)}</strong>
                  <div>
                    Allocated: {allocation.allocated_minutes} min
                  </div>
                  <div>
                    Unallocated: {allocation.unallocated_minutes} min
                  </div>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}

/**
 * FA2 — Read-only, student-owned historical study plan explorer.
 *
 * The parent supplies a persisted plan ID. No requests are sent until
 * the student explicitly opens the panel.
 *
 * The parent uses a key based on planId so a newly selected/generated
 * plan gets a fresh history component.
 */
export default function StudyPlanHistory({
  planId,
  taskById = {},
  canAccept = false,
  acceptanceBusy = false,
  onAcceptanceBusyChange,
  onAccepted,
}) {
  const acceptanceBusyRef = useRef(false);

  function changeAcceptanceBusy(value) {
    acceptanceBusyRef.current = value;
    onAcceptanceBusyChange?.(value);
  }
  const [expanded, setExpanded] = useState(false);

  const [history, setHistory] = useState(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState("");

  const [selectedRevisionId, setSelectedRevisionId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  const [progressVersion, setProgressVersion] = useState(0);

  async function loadHistory() {
    if (historyLoading) return;

    setHistoryLoading(true);
    setHistoryError("");

    try {
      const result = await listStudyPlanRevisions(planId);

      if (
        !result ||
        result.plan_id !== planId ||
        !Array.isArray(result.revisions)
      ) {
        throw new Error(
          "Study-plan history returned an invalid response.",
        );
      }

      setHistory(result.revisions);
    } catch (error) {
      setHistoryError(
        error instanceof Error
          ? error.message
          : "Could not retrieve study-plan history.",
      );
    } finally {
      setHistoryLoading(false);
    }
  }

  function toggleHistory() {
    if (expanded) {
      setExpanded(false);
      return;
    }

    setExpanded(true);

    if (history === null && !historyLoading) {
      void loadHistory();
    }
  }

  async function selectRevision(revisionId) {
    if (detailLoading) return;

    setSelectedRevisionId(revisionId);
    setDetail(null);
    setDetailError("");
    setDetailLoading(true);

    try {
      const result = await getHistoricalStudyPlanRevision(revisionId);

      if (
        !result ||
        result.plan_id !== planId ||
        result.revision_id !== revisionId ||
        !Array.isArray(result.blocks)
      ) {
        throw new Error(
          "Historical revision returned an invalid response.",
        );
      }

      setDetail(result);
    } catch (error) {
      setDetailError(
        error instanceof Error
          ? error.message
          : "Could not retrieve the archived study sessions.",
      );
    } finally {
      setDetailLoading(false);
    }
  }

  return (
    <section
      className="panel tp-panel"
      aria-label="Study plan history"
    >
      <h2>Study Plan History</h2>

      <p className="tp-panel-subtext">
        Review earlier versions of your saved schedule and the
        original study-session times. Viewing history does not
        modify your current study plan.
      </p>

      <button
        className="btn"
        type="button"
        onClick={toggleHistory}
        disabled={acceptanceBusy}
        aria-expanded={expanded}
      >
        {expanded ? "Hide plan history" : "View plan history"}
      </button>

      {expanded && (
        <div className="tw-history-content">
          {historyLoading && (
            <p role="status" className="tp-panel-subtext">
              Loading saved study-plan revisions...
            </p>
          )}

          {historyError && (
            <div>
              <p role="alert" className="tw-error">
                {historyError}
              </p>

              <button
                className="btn"
                type="button"
                disabled={historyLoading}
                onClick={() => void loadHistory()}
              >
                Retry history
              </button>
            </div>
          )}

          {history !== null && history.length === 0 && (
            <p className="tp-panel-subtext">
              No historical revisions are available for this plan.
            </p>
          )}

          {history !== null && history.length > 0 && (
            <div>
              <h3>Saved Revisions</h3>

              <ul aria-label="Saved study plan revisions">
                {history.map((revision) => (
                  <li key={revision.revision_id}>
                    <button
                      className="btn"
                      type="button"
                      disabled={detailLoading || acceptanceBusy}
                      aria-pressed={
                        selectedRevisionId === revision.revision_id
                      }
                      onClick={() =>
                        void selectRevision(revision.revision_id)
                      }
                    >
                      Revision {revision.revision_number}
                      {revision.is_latest ? " (Latest)" : ""}
                    </button>

                    <span className="tp-panel-subtext">
                      {" "}
                      Generated:{" "}
                      {formatHistoricalTime(
                        revision.generated_at ??
                          revision.recorded_at,
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {detailLoading && (
            <p role="status" className="tp-panel-subtext">
              Loading archived study sessions...
            </p>
          )}

          {detailError && (
            <p role="alert" className="tw-error">
              {detailError}
            </p>
          )}

          {detail && (
            <div aria-label="Archived study sessions">
              <h3>
                Revision {detail.revision_number} — Archived
                Study Sessions
              </h3>

              <p className="tp-panel-subtext">
                These are the original scheduled intervals.
                Task titles may reflect current academic records.
              </p>

              {detail.blocks.length === 0 ? (
                <p className="tp-panel-subtext">
                  This revision contains no study blocks.
                </p>
              ) : (
                <ul>
                  {detail.blocks.map((block) => (
                    <li key={block.id}>
                      <strong>
                        {taskById[block.task_id]?.title ??
                          "Study task"}
                      </strong>

                      <div className="tp-panel-subtext">
                        {formatHistoricalTime(
                          block.interval?.start_at,
                        )}
                        {" to "}
                        {formatHistoricalTime(
                          block.interval?.end_at,
                        )}
                        {" — "}
                        {block.duration_minutes} min
                      </div>
                    </li>
                  ))}
                </ul>
              )}

              <HistoricalPlanningEvidence
                detail={detail}
                taskById={taskById}
              />

              <fieldset
                className="tw-planning-fieldset"
                disabled={acceptanceBusy}
              >
              <StudySessionProgress
                key={detail.revision_id}
                revisionId={detail.revision_id}
                planId={planId}
                blocks={detail.blocks}
                taskById={taskById}
                onReportSaved={() => {
                  if (!acceptanceBusyRef.current) {
                    setProgressVersion((value) => value + 1);
                  }
                }}
              />
              </fieldset>

              <StudyPlanRecoveryPreview
                key={`${detail.revision_id}:${progressVersion}`}
                revisionId={detail.revision_id}
                planId={planId}
                revisionNumber={detail.revision_number}
                taskById={taskById}
                canAccept={canAccept}
                onAcceptanceBusyChange={changeAcceptanceBusy}
                onAccepted={onAccepted}
              />
            </div>
          )}
        </div>
      )}
    </section>
  );
}
