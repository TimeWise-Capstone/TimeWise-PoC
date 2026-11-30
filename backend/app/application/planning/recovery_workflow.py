
"""Read-only FA2 recovery proposals assembled from existing planning policies."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from uuid import UUID

from app.application.planning.prioritize_tasks import prioritize_tasks
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.capacity import StudyCapacity, calculate_study_capacity
from app.domain.planning.commitment import Commitment
from app.domain.planning.recovery_capacity import subtract_protected_blocks
from app.domain.planning.recovery_effort import (
    RecoveryEffortResult,
    reconcile_recovery_effort,
)
from app.domain.planning.study_allocator import (
    AllocationResult,
    TaskAllocation,
    allocate_study_blocks,
)
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.study_session_report import StudySessionReport
from app.domain.planning.task_ranking import RankedTask
from app.domain.planning.time_interval import TimeInterval


class RecoveryProposalStatus(str, Enum):
    READY = "ready"
    PARTIAL = "partial"
    NEEDS_REVIEW = "needs_review"


@dataclass(frozen=True, slots=True)
class RecoveryProposal:
    """Not a saved plan: allocation contains new blocks only."""

    proposal_id: UUID
    source_plan_id: UUID
    evaluated_at: datetime
    status: RecoveryProposalStatus
    reconciliation: RecoveryEffortResult
    protected_blocks: tuple[StudyBlock, ...]
    ranked_tasks: tuple[RankedTask, ...] = ()
    allocation: AllocationResult | None = None
    review_reasons: tuple[str, ...] = ()

    @property
    def proposed_blocks(self) -> tuple[StudyBlock, ...]:
        return () if self.allocation is None else self.allocation.plan.blocks

    @property
    def unallocated_minutes(self) -> int | None:
        if self.allocation is None:
            return None

        return sum(
            entry.unallocated_minutes
            for entry in self.allocation.task_allocations
        )


def _protected_blocks_fit_current_capacity(
    blocks: tuple[StudyBlock, ...],
    capacity: StudyCapacity,
) -> bool:
    """Catch changed commitments or availability before proposing edits."""

    for block in blocks:
        start = block.interval.start_at.astimezone(timezone.utc)
        end = block.interval.end_at.astimezone(timezone.utc)
        covered = timedelta()

        for window in capacity.free_windows:
            left = max(
                start,
                window.start_at.astimezone(timezone.utc),
            )
            right = min(
                end,
                window.end_at.astimezone(timezone.utc),
            )

            if right > left:
                covered += right - left

        if covered != block.duration:
            return False

    return True


def generate_recovery_proposal(
    *,
    student_id: UUID,
    source_plan: StudyPlan,
    proposal_id: UUID,
    tasks: Iterable[AcademicTask],
    reports: Iterable[StudySessionReport],
    generation_allocations: Iterable[TaskAllocation],
    availability: Iterable[AvailabilityWindow],
    commitments: Iterable[Commitment],
    evaluated_at: datetime,
    max_block_minutes: int = 60,
    scheduling_not_before: datetime | None = None,
) -> RecoveryProposal:
    """Suggest new study blocks; never mutate or persist the source plan.

    The caller must load an authenticated student's inputs and allocation
    snapshot for this exact source-plan revision. This function does not
    check database revision freshness or authorize acceptance.

    scheduling_not_before optionally restricts newly available
    scheduling capacity without changing the evaluation instant,
    historical progress classification or protected sessions.
    """

    if not isinstance(student_id, UUID):
        raise ValueError("Student ID must be a UUID")

    if not isinstance(source_plan, StudyPlan):
        raise TypeError("Expected a StudyPlan")

    if source_plan.student_id != student_id:
        raise ValueError("Source plan belongs to another student")

    if not isinstance(proposal_id, UUID) or proposal_id == source_plan.id:
        raise ValueError("Proposal ID must differ from the saved plan ID")

    if type(max_block_minutes) is not int or max_block_minutes <= 0:
        raise ValueError("max_block_minutes must be positive")

    # Evaluation controls triage and priority scoring.
    # The optional scheduling floor controls only new blocks.
    if (
        not isinstance(evaluated_at, datetime)
        or evaluated_at.tzinfo is None
        or evaluated_at.utcoffset() is None
    ):
        raise ValueError("Recovery evaluation time must be timezone-aware")

    scheduling_floor = None

    if scheduling_not_before is not None:
        if (
            not isinstance(scheduling_not_before, datetime)
            or scheduling_not_before.tzinfo is None
            or scheduling_not_before.utcoffset() is None
        ):
            raise ValueError("Scheduling start must be timezone-aware")

        scheduling_floor = scheduling_not_before.astimezone(
            timezone.utc
        )

        if scheduling_floor < evaluated_at.astimezone(timezone.utc):
            raise ValueError(
                "Scheduling start cannot precede evaluation time"
            )

    task_items = tuple(tasks)

    result = reconcile_recovery_effort(
        plan=source_plan,
        tasks=task_items,
        reports=reports,
        generation_allocations=generation_allocations,
        evaluated_at=evaluated_at,
    )

    triage = result.triage

    protected = tuple(
        sorted(
            (*triage.active_blocks, *triage.future_blocks),
            key=lambda block: (
                block.interval.start_at.astimezone(timezone.utc),
                block.id.int,
            ),
        )
    )

    capacity = calculate_study_capacity(
        student_id=student_id,
        availability=availability,
        commitments=commitments,
    )

    reasons = tuple(
        f"{item.task_id}:{item.review_reason}"
        for item in result.tasks
        if item.review_reason is not None
    )

    if not _protected_blocks_fit_current_capacity(protected, capacity):
        reasons += ("protected_blocks_conflict_with_current_calendar",)

    if reasons:
        return RecoveryProposal(
            proposal_id=proposal_id,
            source_plan_id=source_plan.id,
            evaluated_at=evaluated_at,
            status=RecoveryProposalStatus.NEEDS_REVIEW,
            reconciliation=result,
            protected_blocks=protected,
            review_reasons=reasons,
        )

    available = subtract_protected_blocks(
        capacity=capacity,
        student_id=student_id,
        protected_blocks=protected,
    )

    # Apply the floor only after validating and subtracting
    # protected sessions. Existing sessions remain untouched.
    #
    # Both priority scoring and allocation must see the reduced
    # capacity, while retaining the original evaluation instant.
    if scheduling_floor is not None:
        available = StudyCapacity(
            free_windows=tuple(
                TimeInterval(
                    max(
                        window.start_at.astimezone(timezone.utc),
                        scheduling_floor,
                    ),
                    window.end_at.astimezone(timezone.utc),
                )
                for window in available.free_windows
                if window.end_at.astimezone(timezone.utc)
                > scheduling_floor
            )
        )

    unreserved_by_task = {
        item.task_id: item.unreserved_minutes
        for item in result.tasks
    }

    # Reconciliation excludes completed non-generation tasks.
    # Allocate only work represented by reconciled task balances.
    pending = tuple(
        task.with_remaining_effort(unreserved_by_task[task.id])
        for task in task_items
        if task.id in unreserved_by_task
        and unreserved_by_task[task.id] > 0
    )

    ranked = prioritize_tasks(
        pending,
        capacity=available,
        evaluated_at=evaluated_at,
    )

    allocation = allocate_study_blocks(
        ranked,
        student_id=student_id,
        plan_id=proposal_id,
        capacity=available,
        evaluated_at=evaluated_at,
        max_block_minutes=max_block_minutes,
    )

    shortage = sum(
        item.unallocated_minutes
        for item in allocation.task_allocations
    )

    return RecoveryProposal(
        proposal_id=proposal_id,
        source_plan_id=source_plan.id,
        evaluated_at=evaluated_at,
        status=(
            RecoveryProposalStatus.PARTIAL
            if shortage
            else RecoveryProposalStatus.READY
        ),
        reconciliation=result,
        protected_blocks=protected,
        ranked_tasks=ranked,
        allocation=allocation,
    )
