import { useState } from "react";

import {
  listStudySessionReports,
  submitStudySessionReport,
} from "../services/planningApi.js";

const OUTCOME_LABELS = {
  completed: "Completed",
  partially_completed: "Partially completed",
  missed: "Missed",
};

function validateReports(result, revisionId, planId, blocks) {
  if (
    !result ||
    result.revision_id !== revisionId ||
    !Array.isArray(result.reports)
  ) {
    throw new Error("Session reports returned an invalid response.");
  }

  const historicalBlocks = new Map(
    blocks.map((block) => [block.id, block]),
  );

  const seen = new Set();

  for (const report of result.reports) {
    if (
      !report ||
      report.revision_id !== revisionId ||
      report.plan_id !== planId ||
      !historicalBlocks.has(report.block_id) ||
      seen.has(report.block_id) ||
      !Object.hasOwn(OUTCOME_LABELS, report.outcome)
    ) {
      throw new Error("Session reports contain inconsistent records.");
    }

    const block = historicalBlocks.get(report.block_id);

    if (
      !Number.isInteger(report.planned_minutes) ||
      !Number.isInteger(report.completed_minutes) ||
      !Number.isInteger(report.unfinished_minutes) ||
      report.planned_minutes !== block.duration_minutes ||
      report.completed_minutes < 0 ||
      report.unfinished_minutes < 0 ||
      report.completed_minutes + report.unfinished_minutes !==
        report.planned_minutes ||
      (report.outcome === "completed" &&
        report.unfinished_minutes !== 0) ||
      (report.outcome === "missed" &&
        report.completed_minutes !== 0) ||
      (report.outcome === "partially_completed" &&
        (report.completed_minutes <= 0 ||
          report.unfinished_minutes <= 0))
    ) {
      throw new Error("Session reports contain invalid progress.");
    }

    seen.add(report.block_id);
  }

  return result.reports;
}

function completedMinutesFor(outcome, partialMinutes, plannedMinutes) {
  if (!Number.isSafeInteger(plannedMinutes) || plannedMinutes <= 0) {
    return null;
  }

  if (outcome === "completed") return plannedMinutes;
  if (outcome === "missed") return 0;

  if (outcome !== "partially_completed") return null;

  const value = partialMinutes.trim();

  if (!/^\d+$/.test(value)) return null;

  const completed = Number(value);

  if (
    !Number.isSafeInteger(completed) ||
    completed <= 0 ||
    completed >= plannedMinutes
  ) {
    return null;
  }

  return completed;
}

/**
 * FA2 session progress.
 *
 * Supports read-only review and explicitly confirmed reporting.
 * Reports load only after explicit student interaction.
 * The parent keys this component by revision ID.
 */
export default function StudySessionProgress({
  revisionId,
  planId,
  blocks,
  taskById = {},
  onReportSaved,
}) {
  const [expanded, setExpanded] = useState(false);
  const [reports, setReports] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [activeBlockId, setActiveBlockId] = useState(null);
  const [outcome, setOutcome] = useState("");
  const [partialMinutes, setPartialMinutes] = useState("");
  const [reviewReady, setReviewReady] = useState(false);
  const [reviewedAt, setReviewedAt] = useState("");
  const [saving, setSaving] = useState(false);
  const [submissionError, setSubmissionError] = useState("");
  const [submissionSuccess, setSubmissionSuccess] = useState("");

  async function loadReports() {
    if (loading) return;

    setLoading(true);
    setError("");

    try {
      const result = await listStudySessionReports(revisionId);

      setReports(
        validateReports(result, revisionId, planId, blocks),
      );
      setSubmissionError("");
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Could not retrieve study-session progress.",
      );
    } finally {
      setLoading(false);
    }
  }

  function toggleProgress() {
    if (expanded) {
      setExpanded(false);
      return;
    }

    setExpanded(true);

    if (reports === null && !loading) {
      void loadReports();
    }
  }

  function beginReport(blockId) {
    if (saving) return;

    setActiveBlockId(blockId);
    setOutcome("");
    setPartialMinutes("");
    setReviewReady(false);
    setReviewedAt("");
    setSubmissionError("");
    setSubmissionSuccess("");
  }

  function cancelReport() {
    if (saving) return;

    setActiveBlockId(null);
    setOutcome("");
    setPartialMinutes("");
    setReviewReady(false);
    setReviewedAt("");
    setSubmissionError("");
  }

  function reviewReport(block) {
    if (saving) return;

    const minutes = completedMinutesFor(
      outcome,
      partialMinutes,
      block.duration_minutes,
    );

    if (minutes === null) {
      setSubmissionError(
        "Choose a valid outcome and completed-minute count.",
      );
      setReviewReady(false);
      setReviewedAt("");
      return;
    }

    setSubmissionError("");
    setReviewedAt(new Date().toISOString());
    setReviewReady(true);
  }

  async function confirmReport(block) {
    if (
      saving ||
      !reviewReady ||
      !reviewedAt ||
      activeBlockId !== block.id ||
      reports === null ||
      reports.some((item) => item.block_id === block.id)
    ) {
      return;
    }

    const minutes = completedMinutesFor(
      outcome,
      partialMinutes,
      block.duration_minutes,
    );

    if (minutes === null) {
      setSubmissionError(
        "Progress has changed. Review the report again.",
      );
      setReviewReady(false);
      return;
    }

    setSaving(true);
    setSubmissionError("");

    try {
      const saved = await submitStudySessionReport(
        revisionId,
        block.id,
        {
          outcome,
          completed_minutes: minutes,
          reported_at: reviewedAt,
        },
      );

      if (
        !saved ||
        saved.outcome !== outcome ||
        saved.completed_minutes !== minutes ||
        saved.block_id !== block.id
      ) {
        throw new Error(
          "The saved report could not be verified. Reload saved reports.",
        );
      }

      const updated = validateReports(
        {
          revision_id: revisionId,
          reports: [...reports, saved],
        },
        revisionId,
        planId,
        blocks,
      );

      setReports(updated);
      onReportSaved?.();
      setSubmissionSuccess(
        "Study-session progress recorded. Your saved plan was not changed.",
      );
      setActiveBlockId(null);
      setOutcome("");
      setPartialMinutes("");
      setReviewReady(false);
      setReviewedAt("");
    } catch (failure) {
      const message =
        failure instanceof Error
          ? failure.message
          : "Could not record study-session progress.";

      setSubmissionError(
        failure?.status === 409
          ? `${message} Reload saved reports to see the current status.`
          : message,
      );

      // Preserve the reviewed outcome, completed minutes and
      // timestamp so a retry submits the same logical report.
    } finally {
      setSaving(false);
    }
  }

  const reportsByBlock = new Map(
    (reports ?? []).map((report) => [report.block_id, report]),
  );

  return (
    <section
      className="tw-history-progress"
      aria-label="Study session progress"
    >
      <h3>Study Session Progress</h3>

      <p className="tp-panel-subtext">
        Review the progress recorded against the original study
        sessions. Sessions without reports remain unreported,
        not missed.
      </p>

      <button
        className="btn"
        type="button"
        onClick={toggleProgress}
        disabled={saving}
        aria-expanded={expanded}
      >
        {expanded
          ? "Hide session progress"
          : "Review session progress"}
      </button>

      {expanded && (
        <div>
          {loading && (
            <p role="status" className="tp-panel-subtext">
              Loading study-session reports...
            </p>
          )}

          {error && (
            <div>
              <p role="alert" className="tw-error">
                {error}
              </p>

              <button
                className="btn"
                type="button"
                disabled={loading}
                onClick={() => void loadReports()}
              >
                Retry reports
              </button>
            </div>
          )}

          {reports !== null && (
            <div>
              {submissionSuccess && (
                <p role="status" className="tp-panel-subtext">
                  {submissionSuccess}
                </p>
              )}

              {blocks.length === 0 ? (
                <p className="tp-panel-subtext">
                  This revision has no study sessions to report.
                </p>
              ) : (
                <ul aria-label="Recorded study session progress">
                  {blocks.map((block) => {
                    const report = reportsByBlock.get(block.id);

                    return (
                      <li key={block.id}>
                        <strong>
                          {taskById[block.task_id]?.title ??
                            "Study task"}
                        </strong>

                        <div className="tp-panel-subtext">
                          {report ? (
                            <>
                              {OUTCOME_LABELS[report.outcome]}
                              {": "}
                              {report.completed_minutes} of{" "}
                              {report.planned_minutes} min completed
                              {" ("}
                              {report.unfinished_minutes} min unfinished
                              {")"}
                            </>
                          ) : (
                            <>Unreported</>
                          )}
                        </div>

                        {!report && (
                          <div className="tw-session-report-controls">
                            <button
                              className="btn"
                              type="button"
                              disabled={saving}
                              onClick={() => beginReport(block.id)}
                            >
                              Report progress
                            </button>

                            {activeBlockId === block.id && (
                              <div
                                role="group"
                                aria-label={`Report study session ${block.id}`}
                              >
                                <p className="tp-panel-subtext">
                                  This report will be attached to the
                                  selected historical revision. Once
                                  recorded, conflicting changes are
                                  not permitted.
                                </p>

                                <label htmlFor={`report-outcome-${block.id}`}>
                                  Session outcome
                                </label>

                                <select
                                  id={`report-outcome-${block.id}`}
                                  value={outcome}
                                  disabled={saving}
                                  onChange={(event) => {
                                    setOutcome(event.target.value);
                                    setPartialMinutes("");
                                    setReviewReady(false);
                                    setReviewedAt("");
                                    setSubmissionError("");
                                  }}
                                >
                                  <option value="">Select outcome</option>
                                  <option value="completed">
                                    Completed
                                  </option>
                                  <option value="partially_completed">
                                    Partially completed
                                  </option>
                                  <option value="missed">
                                    Missed
                                  </option>
                                </select>

                                {outcome === "partially_completed" && (
                                  <div>
                                    <label
                                      htmlFor={`report-minutes-${block.id}`}
                                    >
                                      Completed minutes
                                    </label>

                                    <input
                                      id={`report-minutes-${block.id}`}
                                      type="number"
                                      min="1"
                                      max={block.duration_minutes - 1}
                                      step="1"
                                      value={partialMinutes}
                                      disabled={saving}
                                      onChange={(event) => {
                                        setPartialMinutes(event.target.value);
                                        setReviewReady(false);
                                        setReviewedAt("");
                                        setSubmissionError("");
                                      }}
                                    />

                                    <p className="tp-panel-subtext">
                                      Enter a whole number greater than
                                      zero and less than{" "}
                                      {block.duration_minutes}.
                                    </p>
                                  </div>
                                )}

                                {submissionError && (
                                  <div>
                                    <p role="alert" className="tw-error">
                                      {submissionError}
                                    </p>

                                    <button
                                      className="btn"
                                      type="button"
                                      disabled={loading || saving}
                                      onClick={() => void loadReports()}
                                    >
                                      Reload saved reports
                                    </button>
                                  </div>
                                )}

                                {!reviewReady ? (
                                  <button
                                    className="btn"
                                    type="button"
                                    disabled={saving}
                                    onClick={() => reviewReport(block)}
                                  >
                                    Review report
                                  </button>
                                ) : (
                                  <div
                                    role="group"
                                    aria-label="Report confirmation"
                                  >
                                    <p className="tp-panel-subtext">
                                      Confirm:{" "}
                                      {OUTCOME_LABELS[outcome]} -{" "}
                                      {completedMinutesFor(
                                        outcome,
                                        partialMinutes,
                                        block.duration_minutes,
                                      )}{" "}
                                      of {block.duration_minutes}{" "}
                                      minutes completed. This cannot
                                      be changed to a conflicting
                                      report afterward.
                                    </p>

                                    <button
                                      className="btn"
                                      type="button"
                                      disabled={saving}
                                      onClick={() =>
                                        void confirmReport(block)
                                      }
                                    >
                                      {saving
                                        ? "Saving report..."
                                        : "Confirm and save report"}
                                    </button>
                                  </div>
                                )}

                                <button
                                  className="btn"
                                  type="button"
                                  disabled={saving}
                                  onClick={cancelReport}
                                >
                                  Cancel report
                                </button>
                              </div>
                            )}
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}

              <p className="tp-panel-subtext">
                Viewing progress does not change your saved plan
                or create a recovery proposal.
              </p>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
