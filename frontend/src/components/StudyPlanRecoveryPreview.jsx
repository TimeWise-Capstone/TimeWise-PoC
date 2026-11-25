import { useRef, useState } from "react";

import {
  previewHistoricalStudyPlanRecovery,
  acceptHistoricalStudyPlanRecovery,
} from "../services/planningApi.js";

const STATUS_LABELS = {
  ready: "Recovery proposal ready",
  partial: "Partial recovery proposal",
  needs_review: "Student review required",
};

const REASON_LABELS = {
  source_plan_revision_is_outdated:
    "This revision is no longer the latest saved plan.",
  historical_generation_evidence_invalid:
    "Historical planning evidence requires review.",
  past_session_needs_confirmation:
    "A past study session needs progress confirmation.",
  stored_task_effort_requires_review:
    "Current task effort differs from the original planning evidence.",
  protected_blocks_conflict_with_current_calendar:
    "Protected study sessions conflict with current availability.",
  reserved_block_exceeds_task_deadline:
    "A protected session extends beyond its task deadline.",
  reported_progress_exceeds_generation_effort:
    "Reported progress exceeds the original effort estimate.",
  reserved_blocks_exceed_remaining_effort:
    "Protected sessions exceed remaining task effort.",
  deadline_passed_for_unreserved_work:
    "Some remaining work has passed its deadline.",
};

function explainReason(reason) {
  if (typeof reason !== "string") {
    return "An unspecified condition requires review.";
  }

  const separator = reason.indexOf(":");

  const code =
    separator >= 0 ? reason.slice(separator + 1) : reason;

  const label =
    REASON_LABELS[code] ?? code.replaceAll("_", " ");

  return separator >= 0
    ? `${label} (Task ${reason.slice(0, separator)})`
    : label;
}

function formatTime(value) {
  const date = new Date(value);

  if (!Number.isFinite(date.getTime())) {
    return "Time unavailable";
  }

  return date.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function validBlock(block) {
  return (
    block &&
    typeof block.id === "string" &&
    typeof block.task_id === "string" &&
    Number.isSafeInteger(block.duration_minutes) &&
    block.duration_minutes > 0 &&
    typeof block.interval?.start_at === "string" &&
    typeof block.interval?.end_at === "string"
  );
}

function validatePreview(
  result,
  revisionId,
  planId,
  revisionNumber,
) {
  if (
    !result ||
    result.source_revision_id !== revisionId ||
    result.source_plan_id !== planId ||
    result.source_revision_number !== revisionNumber ||
    !Object.hasOwn(STATUS_LABELS, result.status) ||
    typeof result.can_propose_blocks !== "boolean" ||
    !Array.isArray(result.review_reasons) ||
    !Array.isArray(result.protected_blocks) ||
    !Array.isArray(result.proposed_blocks) ||
    !Array.isArray(result.task_balances) ||
    !Array.isArray(result.priorities) ||
    !Array.isArray(result.allocations) ||
    !Number.isFinite(Date.parse(result.evaluated_at))
  ) {
    throw new Error(
      "Recovery preview returned an invalid or unrelated response.",
    );
  }

  if (
    ![
      ...result.protected_blocks,
      ...result.proposed_blocks,
    ].every(validBlock) ||
    !result.task_balances.every(
      (item) => item && typeof item.task_id === "string",
    ) ||
    !result.priorities.every(
      (item) =>
        item &&
        typeof item.task_id === "string" &&
        Array.isArray(item.contributions),
    ) ||
    !result.allocations.every(
      (item) => item && typeof item.task_id === "string",
    )
  ) {
    throw new Error(
      "Recovery preview contains invalid scheduling evidence.",
    );
  }

  if (result.status === "needs_review") {
    if (
      result.can_propose_blocks ||
      result.proposal_id !== null ||
      result.review_reasons.length === 0 ||
      result.proposed_blocks.length > 0 ||
      result.priorities.length > 0 ||
      result.allocations.length > 0 ||
      result.unallocated_minutes !== null
    ) {
      throw new Error(
        "Review-required recovery cannot contain an actionable schedule.",
      );
    }
  } else if (
    !result.can_propose_blocks ||
    typeof result.proposal_id !== "string" ||
    result.proposal_id === planId ||
    result.review_reasons.length !== 0 ||
    !Number.isSafeInteger(result.unallocated_minutes) ||
    result.unallocated_minutes < 0 ||
    (result.status === "ready" &&
      result.unallocated_minutes !== 0) ||
    (result.status === "partial" &&
      result.unallocated_minutes === 0)
  ) {
    throw new Error(
      "Recovery proposal contains inconsistent allocation information.",
    );
  }

  return result;
}

function RecoveryBlocks({ title, blocks, taskById }) {
  return (
    <div>
      <h4>{title}</h4>

      {blocks.length === 0 ? (
        <p className="tp-panel-subtext">
          No study sessions in this category.
        </p>
      ) : (
        <ul aria-label={title}>
          {blocks.map((block) => (
            <li key={block.id}>
              <strong>
                {taskById[block.task_id]?.title ?? "Study task"}
              </strong>

              <div className="tp-panel-subtext">
                {formatTime(block.interval.start_at)}
                {" to "}
                {formatTime(block.interval.end_at)}
                {" — "}
                {block.duration_minutes} min
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/**
 * FA2 recovery preview and explicit student acceptance.
 *
 * Previewing remains read-only. Only confirmed acceptance
 * can persist a server-authenticated recovery proposal.
 */
export default function StudyPlanRecoveryPreview({
  revisionId,
  planId,
  revisionNumber,
  taskById = {},
  canAccept = false,
  onAcceptanceBusyChange,
  onAccepted,
}) {
  const [preview, setPreview] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [accepting, setAccepting] = useState(false);
  const [uncertain, setUncertain] = useState(false);
  const acceptingRef = useRef(false);

  const hasAcceptanceToken =
    preview?.can_propose_blocks === true &&
    ["ready", "partial"].includes(preview.status) &&
    typeof preview.proposal_token === "string" &&
    preview.proposal_token.length > 0 &&
    preview.proposal_token.length <= 4096;

  async function acceptPreview() {
    if (
      acceptingRef.current ||
      !hasAcceptanceToken ||
      !confirmed ||
      !canAccept
    ) return;

    acceptingRef.current = true;
    setAccepting(true);
    setError("");
    onAcceptanceBusyChange?.(true);

    let releaseInputs = true;

    try {
      const result = await acceptHistoricalStudyPlanRecovery(
        revisionId,
        preview.proposal_token,
      );

      if (
        !result ||
        result.source_revision_id !== revisionId ||
        typeof result.revision_id !== "string" ||
        result.revision_id === revisionId ||
        result.revision_number !== revisionNumber + 1 ||
        result.plan?.plan_id !== planId ||
        !Array.isArray(result.plan.blocks) ||
        !Array.isArray(result.plan.priorities) ||
        !Array.isArray(result.plan.allocations)
      ) {
        throw new Error("Invalid acceptance response.");
      }

      setPreview(null);
      setConfirmed(false);
      setUncertain(false);

      await onAccepted?.(result);
    } catch (failure) {
      if (failure?.status === 409) {
        setPreview(null);
        setConfirmed(false);
        setUncertain(false);
        setError(
          "This recovery proposal is no longer eligible. Generate a fresh preview.",
        );
      } else {
        // A transport failure does not establish whether
        // the database transaction committed. Retry the
        // exact token rather than creating another proposal.
        releaseInputs = false;
        setUncertain(true);
        setError(
          "Recovery acceptance could not be verified. Retry the same confirmation or reload the page to check your saved plan.",
        );
      }
    } finally {
      acceptingRef.current = false;
      setAccepting(false);

      if (releaseInputs) {
        onAcceptanceBusyChange?.(false);
      }
    }
  }

  async function generatePreview() {
    if (loading || acceptingRef.current || uncertain) return;

    setConfirmed(false);
    setLoading(true);
    setError("");
    setPreview(null);

    try {
      const response = await previewHistoricalStudyPlanRecovery(
        revisionId,
        {
          evaluated_at: new Date().toISOString(),
          max_block_minutes: 60,
          for_acceptance: true,
        },
      );

      setPreview(
        validatePreview(
          response,
          revisionId,
          planId,
          revisionNumber,
        ),
      );
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Could not calculate a recovery preview.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <section
      className="tw-recovery-preview"
      aria-label="Adaptive recovery preview"
    >
      <h3>Adaptive Recovery Preview</h3>

      <p className="tp-panel-subtext">
        Examine how your study schedule could adapt to recorded
        progress. This calculation does not change your saved
        study plan or update your academic tasks.
      </p>

      <button
        className="btn"
        type="button"
        disabled={loading || accepting || uncertain}
        onClick={() => void generatePreview()}
      >
        {loading
          ? "Calculating recovery..."
          : preview
            ? "Refresh recovery preview"
            : "Generate recovery preview"}
      </button>

      {loading && (
        <p role="status" className="tp-panel-subtext">
          Evaluating your latest scheduling evidence...
        </p>
      )}

      {error && (
        <p role="alert" className="tw-error">
          {error}
        </p>
      )}

      {preview && (
        <div aria-label="Recovery preview result">
          <h4>{STATUS_LABELS[preview.status]}</h4>

          <p className="tp-panel-subtext">
            Evaluated: {formatTime(preview.evaluated_at)}
          </p>

          <p className="tp-panel-subtext">
            This is an unsaved calculation. No recovery
            proposal has been applied to your current plan.
          </p>

          {preview.status === "needs_review" && (
            <div>
              <p role="status">
                TimeWise cannot safely propose replacement
                study sessions until the following conditions
                are reviewed.
              </p>

              <ul aria-label="Recovery review reasons">
                {preview.review_reasons.map((reason, index) => (
                  <li key={`${index}-${reason}`}>
                    {explainReason(reason)}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {preview.status === "partial" && (
            <p role="status">
              This preview leaves{" "}
              {preview.unallocated_minutes} minutes
              of study work unscheduled.
            </p>
          )}

          {preview.status === "ready" && (
            <p role="status">
              All work considered by this recovery proposal
              has been allocated.
            </p>
          )}

          <RecoveryBlocks
            title="Protected existing study sessions"
            blocks={preview.protected_blocks}
            taskById={taskById}
          />

          {preview.status !== "needs_review" && (
            <RecoveryBlocks
              title="New proposed study sessions"
              blocks={preview.proposed_blocks}
              taskById={taskById}
            />
          )}

          {preview.task_balances.length > 0 && (
            <div>
              <h4>Task Recovery Balances</h4>

              <ul aria-label="Recovery task balances">
                {preview.task_balances.map((balance) => (
                  <li key={balance.task_id}>
                    <strong>
                      {taskById[balance.task_id]?.title ??
                        "Study task"}
                    </strong>

                    <div className="tp-panel-subtext">
                      Reported progress:{" "}
                      {balance.reported_completed_minutes} min.
                      Protected time:{" "}
                      {balance.reserved_minutes} min.
                      Remaining effort:{" "}
                      {balance.effective_remaining_minutes ??
                        "Needs review"} min.
                    </div>

                    {balance.review_reason && (
                      <p className="tp-panel-subtext">
                        {explainReason(balance.review_reason)}
                      </p>
                    )}

                    {balance.progress_write_required === true && (
                      <p className="tp-panel-subtext">
                        Confirming recovery will reconcile
                        this reported academic progress.
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {preview.priorities.length > 0 && (
            <div>
              <h4>Explainable Recovery Priorities</h4>

              <ol aria-label="Recovery priorities">
                {preview.priorities.map((priority) => (
                  <li key={priority.task_id}>
                    <strong>
                      {taskById[priority.task_id]?.title ??
                        "Study task"}
                    </strong>

                    <div className="tp-panel-subtext">
                      Rank {priority.rank} — Score{" "}
                      {priority.total_score}
                    </div>

                    {priority.contributions.length > 0 && (
                      <ul>
                        {priority.contributions.map(
                          (contribution, index) => (
                            <li key={`${index}-${contribution.factor}`}>
                              {contribution.reason}
                            </li>
                          ),
                        )}
                      </ul>
                    )}
                  </li>
                ))}
              </ol>
            </div>
          )}

          {preview.allocations.length > 0 && (
            <div>
              <h4>Suggested Work Allocation</h4>

              <ul aria-label="Recovery allocations">
                {preview.allocations.map((allocation) => (
                  <li key={allocation.task_id}>
                    {taskById[allocation.task_id]?.title ??
                      "Study task"}
                    {": "}
                    {allocation.allocated_minutes} min allocated,
                    {" "}
                    {allocation.unallocated_minutes} min unallocated
                  </li>
                ))}
              </ul>
            </div>
          )}

          {hasAcceptanceToken && (
            <div className="tp-capacity-note">
              <h4>Confirm Recovery Plan</h4>

              <p>
                Accepting will save the proposed schedule,
                preserve protected sessions and reconcile
                reported study progress.
              </p>

              {preview.status === "partial" && (
                <p>
                  {preview.unallocated_minutes} minutes will
                  remain unscheduled after acceptance.
                </p>
              )}

              {!canAccept && (
                <p className="tp-panel-subtext">
                  Wait until saved academic inputs are available
                  before confirming recovery.
                </p>
              )}

              <label className="tw-checkbox">
                <input
                  type="checkbox"
                  checked={confirmed}
                  disabled={accepting || uncertain || !canAccept}
                  onChange={(event) =>
                    setConfirmed(event.target.checked)
                  }
                />
                {" "}
                I confirm this recovery plan
              </label>

              <div className="tp-action-row">
                <button
                  className="btn primary"
                  type="button"
                  disabled={!confirmed || accepting || !canAccept}
                  onClick={() => void acceptPreview()}
                >
                  {accepting
                    ? "Saving recovery..."
                    : uncertain
                      ? "Retry recovery acceptance"
                      : "Accept recovery plan"}
                </button>

                <button
                  className="btn"
                  type="button"
                  disabled={accepting || uncertain}
                  onClick={() => setConfirmed(false)}
                >
                  Cancel confirmation
                </button>
              </div>

              {accepting && (
                <p role="status">
                  Saving your confirmed recovery plan...
                </p>
              )}
            </div>
          )}

          {preview.can_propose_blocks && !hasAcceptanceToken && (
            <p className="tp-panel-subtext">
              This preview cannot currently be accepted.
              Refresh the preview to obtain an eligible proposal.
            </p>
          )}

          <p className="tp-panel-subtext">
            If study progress or availability changes,
            generate a fresh preview. Previewing alone never
            authorizes or saves a replacement schedule.
          </p>
        </div>
      )}
    </section>
  );
}
