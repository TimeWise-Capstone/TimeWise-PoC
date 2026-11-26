"""Compose a complete accepted recovery plan without persistence."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta, timezone
from uuid import UUID

from app.application.planning.planning_snapshot import (
    build_planning_snapshot,
)
from app.application.planning.recovery_orchestration import (
    CollectedRecoveryEvidence,
)
from app.domain.planning.recovery_effort import (
    reconcile_recovery_effort,
)
from app.application.planning.planning_workflow import (
    PlanningWorkflowResult,
)
from app.application.planning.recovery_workflow import (
    RecoveryProposal,
    RecoveryProposalStatus,
)
from app.domain.planning.study_allocator import (
    AllocationResult,
    TaskAllocation,
)
from app.domain.planning.study_plan import StudyPlan


MINUTE = timedelta(minutes=1)


def _minutes_by_task(blocks):
    totals = defaultdict(int)

    for block in blocks:
        minutes, remainder = divmod(block.duration, MINUTE)

        if minutes <= 0 or remainder:
            raise ValueError(
                "Study blocks must use positive whole minutes."
            )

        totals[block.task_id] += minutes

    return dict(totals)


def compose_accepted_plan(
    *,
    source_plan: StudyPlan,
    proposal: RecoveryProposal,
) -> PlanningWorkflowResult:
    """Combine protected and newly proposed sessions.

    The caller must supply an authenticated, freshly verified
    proposal and its exact source plan before eventual persistence.

    The original plan ID and protected block identities survive.
    Historical sessions are not included in the new current plan.

    Allocations account for all reconciled tasks. Priority
    explanations retain the proposal's unreserved-work ranking.

    This operation performs no progress writes, authentication,
    lineage persistence, or database access.
    """

    if not isinstance(source_plan, StudyPlan):
        raise TypeError("Expected a StudyPlan.")

    if not isinstance(proposal, RecoveryProposal):
        raise TypeError("Expected a RecoveryProposal.")

    if (
        proposal.status not in (
            RecoveryProposalStatus.READY,
            RecoveryProposalStatus.PARTIAL,
        )
        or proposal.allocation is None
        or proposal.review_reasons
        or not proposal.reconciliation.ready_for_proposal
    ):
        raise ValueError("Recovery proposal requires review.")

    if (
        proposal.source_plan_id != source_plan.id
        or proposal.proposal_id == source_plan.id
        or proposal.allocation.plan.id != proposal.proposal_id
        or proposal.allocation.plan.student_id
            != source_plan.student_id
    ):
        raise ValueError("Recovery proposal identity mismatch.")

    triage = proposal.reconciliation.triage

    expected_protected = StudyPlan(
        id=source_plan.id,
        student_id=source_plan.student_id,
        blocks=(
            *triage.active_blocks,
            *triage.future_blocks,
        ),
    ).blocks

    if proposal.protected_blocks != expected_protected:
        raise ValueError("Protected sessions were changed.")

    original_blocks = {
        block.id: block for block in source_plan.blocks
    }

    for block in proposal.protected_blocks:
        if original_blocks.get(block.id) != block:
            raise ValueError(
                "Protected session differs from the source plan."
            )

    for block in proposal.proposed_blocks:
        if block.id in original_blocks:
            raise ValueError(
                "New session reuses a source block identity."
            )

        if block.interval.start_at < proposal.evaluated_at:
            raise ValueError(
                "New session precedes recovery evaluation."
            )

    # The existing StudyPlan validates student ownership,
    # duplicate identities, chronological order and overlap.
    accepted_plan = StudyPlan(
        id=source_plan.id,
        student_id=source_plan.student_id,
        blocks=(
            *proposal.protected_blocks,
            *proposal.proposed_blocks,
        ),
    )

    protected_minutes = _minutes_by_task(
        proposal.protected_blocks
    )

    new_minutes = _minutes_by_task(
        proposal.proposed_blocks
    )

    balances = {
        item.task_id: item
        for item in proposal.reconciliation.tasks
    }

    if len(balances) != len(proposal.reconciliation.tasks):
        raise ValueError("Duplicate recovery task balances.")

    new_allocations = {
        item.task_id: item
        for item in proposal.allocation.task_allocations
    }

    if len(new_allocations) != len(
        proposal.allocation.task_allocations
    ):
        raise ValueError("Duplicate recovery allocations.")

    if not (
        set(protected_minutes)
        | set(new_minutes)
        | set(new_allocations)
    ) <= set(balances):
        raise ValueError("Unknown task in recovery allocation.")

    expected_new_tasks = {
        item.task_id
        for item in balances.values()
        if item.unreserved_minutes is not None
        and item.unreserved_minutes > 0
    }

    if set(new_allocations) != expected_new_tasks:
        raise ValueError("Recovery allocation task mismatch.")

    complete_allocations = []

    for task_id in sorted(balances, key=lambda value: value.int):
        balance = balances[task_id]

        effective = balance.effective_remaining_minutes
        unreserved = balance.unreserved_minutes

        if (
            type(effective) is not int
            or type(unreserved) is not int
            or effective < 0
            or unreserved < 0
        ):
            raise ValueError("Invalid reconciled effort.")

        kept = protected_minutes.get(task_id, 0)
        added = new_minutes.get(task_id, 0)

        if kept != balance.reserved_minutes:
            raise ValueError("Protected effort mismatch.")

        allocation = new_allocations.get(task_id)

        if allocation is None:
            allocated = 0
            shortage = 0
        else:
            allocated = allocation.allocated_minutes
            shortage = allocation.unallocated_minutes

        if (
            type(allocated) is not int
            or type(shortage) is not int
            or allocated < 0
            or shortage < 0
            or allocated != added
            or added + shortage != unreserved
            or kept + added + shortage != effective
        ):
            raise ValueError("Recovery effort does not balance.")

        complete_allocations.append(
            TaskAllocation(
                task_id=task_id,
                allocated_minutes=kept + added,
                unallocated_minutes=shortage,
            )
        )

    total_shortage = sum(
        item.unallocated_minutes
        for item in complete_allocations
    )

    expected_status = (
        RecoveryProposalStatus.PARTIAL
        if total_shortage
        else RecoveryProposalStatus.READY
    )

    if proposal.status is not expected_status:
        raise ValueError("Recovery allocation status mismatch.")

    return PlanningWorkflowResult(
        ranked_tasks=proposal.ranked_tasks,
        allocation=AllocationResult(
            plan=accepted_plan,
            task_allocations=tuple(complete_allocations),
        ),
    )


@dataclass(frozen=True, slots=True)
class RemainingEffortUpdate:
    """An absolute effort update, not an incremental deduction."""

    task_id: UUID
    expected_remaining_minutes: int
    remaining_minutes: int


@dataclass(frozen=True, slots=True)
class PreparedRecoveryAcceptance:
    """Complete in-memory result for a future acceptance transaction."""

    result: PlanningWorkflowResult
    effort_updates: tuple[RemainingEffortUpdate, ...]
    result_snapshot: dict


def prepare_recovery_acceptance(
    *,
    evidence: CollectedRecoveryEvidence,
    proposal: RecoveryProposal,
) -> PreparedRecoveryAcceptance:
    """Prepare the plan, progress updates and revision lineage.

    The caller must authenticate and reconstruct the proposal
    under the shared student transaction lock before calling
    this function.

    This function does not write, commit or resolve report aliases.
    """

    if not isinstance(evidence, CollectedRecoveryEvidence):
        raise TypeError("Expected collected recovery evidence.")

    if (
        evidence.student_id != evidence.source_plan.student_id
        or evidence.current_plan_id != evidence.source_plan.id
        or proposal.evaluated_at != evidence.evaluated_at
        or proposal.source_plan_id != evidence.source_plan.id
    ):
        raise ValueError("Acceptance evidence identity mismatch.")

    if not isinstance(evidence.source_revision_id, UUID):
        raise ValueError("Invalid source revision identity.")

    # Reuse the existing reconciliation policy. The preparation
    # must describe exactly the same confirmed progress.
    reconciled = reconcile_recovery_effort(
        plan=evidence.source_plan,
        tasks=evidence.current_inputs.tasks,
        reports=evidence.reports,
        generation_allocations=evidence.generation.allocations,
        evaluated_at=evidence.evaluated_at,
    )

    if reconciled != proposal.reconciliation:
        raise ValueError("Recovery progress evidence mismatch.")

    if evidence.scheduling_not_before is not None and any(
        block.interval.start_at < evidence.scheduling_not_before
        for block in proposal.proposed_blocks
    ):
        raise ValueError("New session precedes scheduling floor.")

    result = compose_accepted_plan(
        source_plan=evidence.source_plan,
        proposal=proposal,
    )

    updates = []

    for balance in reconciled.tasks:
        effective = balance.effective_remaining_minutes
        stored = balance.stored_remaining_minutes

        if type(effective) is not int:
            raise ValueError("Missing effective remaining effort.")

        if balance.progress_write_required:
            if not 0 <= effective < stored:
                raise ValueError("Invalid progress update.")

            updates.append(
                RemainingEffortUpdate(
                    task_id=balance.task_id,
                    expected_remaining_minutes=stored,
                    remaining_minutes=effective,
                )
            )

        elif stored != effective:
            raise ValueError(
                "Remaining effort is inconsistent."
            )

    previous_allocations = {
        item.task_id: item
        for item in evidence.generation.allocations
    }

    accepted_allocations = {
        item.task_id: item
        for item in result.allocation.task_allocations
    }

    if (
        not updates
        and result.allocation.plan.blocks
            == evidence.source_plan.blocks
        and accepted_allocations == previous_allocations
    ):
        raise ValueError("Recovery would make no meaningful change.")

    snapshot = build_planning_snapshot(
        result,
        evaluated_at=proposal.evaluated_at,
    )

    # Explicit parent-revision linkage. A repeated block UUID
    # alone is not proof that two revisions share one session.
    #
    # Historical report resolution will follow these retained
    # identities only after validating the archived blocks.
    snapshot["recovery_acceptance"] = {
        "source_revision_id": str(evidence.source_revision_id),
        "proposal_id": str(proposal.proposal_id),
        "retained_block_ids": [
            str(block.id)
            for block in proposal.protected_blocks
        ],
        "consumed_reports": [
            {
                "block_id": str(report.block_id),
                "outcome": report.outcome.value,
                "completed_minutes": report.completed_minutes,
                "reported_at": report.reported_at.astimezone(
                    timezone.utc
                ).isoformat(),
            }
            for report in sorted(
                evidence.reports,
                key=lambda item: item.block_id.int,
            )
        ],
    }

    return PreparedRecoveryAcceptance(
        result=result,
        effort_updates=tuple(updates),
        result_snapshot=snapshot,
    )
