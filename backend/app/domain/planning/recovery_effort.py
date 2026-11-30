
"""Read-only reconciliation of saved plans, session reports, and task effort.

Generation allocations must belong to the same saved plan snapshot.
No stored task or study block is changed by this module.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.recovery_triage import (
    RecoveryTriage,
    triage_study_plan,
)
from app.domain.planning.study_allocator import TaskAllocation
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.study_session_report import StudySessionReport


MINUTE = timedelta(minutes=1)


@dataclass(frozen=True, slots=True)
class TaskRecoveryBalance:
    task_id: UUID
    generated_remaining_minutes: int
    stored_remaining_minutes: int
    reported_completed_minutes: int
    reserved_minutes: int
    effective_remaining_minutes: int | None
    unreserved_minutes: int | None
    progress_write_required: bool | None
    review_reason: str | None

    @property
    def requires_review(self) -> bool:
        return self.review_reason is not None


@dataclass(frozen=True, slots=True)
class RecoveryEffortResult:
    triage: RecoveryTriage
    tasks: tuple[TaskRecoveryBalance, ...]

    @property
    def ready_for_proposal(self) -> bool:
        return all(not item.requires_review for item in self.tasks)


def reconcile_recovery_effort(
    *,
    plan: StudyPlan,
    tasks: Iterable[AcademicTask],
    reports: Iterable[StudySessionReport],
    generation_allocations: Iterable[TaskAllocation],
    evaluated_at: datetime,
) -> RecoveryEffortResult:
    """Calculate unscheduled work without modifying stored effort.

    Allocated + unallocated minutes from the original generation
    snapshot establish each task's historical effort baseline.

    Unexplained changes to stored task effort require review.
    """

    triage = triage_study_plan(
        plan=plan,
        reports=reports,
        evaluated_at=evaluated_at,
    )

    task_list = tuple(tasks)
    allocation_list = tuple(generation_allocations)

    if not all(isinstance(x, AcademicTask) for x in task_list):
        raise TypeError("Expected AcademicTask entries")

    if not all(isinstance(x, TaskAllocation) for x in allocation_list):
        raise TypeError("Expected TaskAllocation entries")

    task_ids = [x.id for x in task_list]
    allocation_ids = [x.task_id for x in allocation_list]

    if len(set(task_ids)) != len(task_ids):
        raise ValueError("Duplicate task IDs")

    if len(set(allocation_ids)) != len(allocation_ids):
        raise ValueError("Duplicate generation allocations")

    # Check duplicates above using the complete input set.
    # Ignore only completed tasks absent from this generation.
    historical_task_ids = set(allocation_ids)

    task_list = tuple(
        item
        for item in task_list
        if item.id in historical_task_ids or not item.is_complete
    )

    task_ids = [item.id for item in task_list]

    if set(task_ids) != historical_task_ids:
        raise ValueError(
            "Tasks differ from the saved generation snapshot"
        )

    by_task = {item.id: item for item in task_list}
    allocated_blocks = {task_id: 0 for task_id in task_ids}
    reserved = {task_id: 0 for task_id in task_ids}
    completed = {task_id: 0 for task_id in task_ids}

    unreported = set()
    reserved_after_deadline = set()

    for block in plan.blocks:
        if block.task_id not in by_task:
            raise ValueError(
                "Plan contains an unknown academic task"
            )

        minutes, remainder = divmod(block.duration, MINUTE)

        if remainder:
            raise ValueError(
                "Study block duration must use whole minutes"
            )

        allocated_blocks[block.task_id] += minutes

    block_task_ids = {
        block.id: block.task_id
        for block in plan.blocks
    }

    for report in (
        *triage.completed_reports,
        *triage.partial_reports,
    ):
        completed[
            block_task_ids[report.block_id]
        ] += report.completed_minutes

    for block in (
        *triage.active_blocks,
        *triage.future_blocks,
    ):
        reserved[block.task_id] += block.duration // MINUTE

        if block.interval.end_at > by_task[block.task_id].due_at:
            reserved_after_deadline.add(block.task_id)

    unreported.update(
        block.task_id
        for block in triage.unreported_past_blocks
    )

    results = []

    for allocation in sorted(
        allocation_list,
        key=lambda item: item.task_id.int,
    ):
        task_id = allocation.task_id
        task = by_task[task_id]

        if (
            type(allocation.allocated_minutes) is not int
            or type(allocation.unallocated_minutes) is not int
            or min(
                allocation.allocated_minutes,
                allocation.unallocated_minutes,
            ) < 0
        ):
            raise ValueError(
                "Invalid generation allocation minutes"
            )

        generated = (
            allocation.allocated_minutes
            + allocation.unallocated_minutes
        )

        if allocated_blocks[task_id] != allocation.allocated_minutes:
            raise ValueError(
                "Saved blocks differ from the generation allocation"
            )

        done = completed[task_id]
        kept = reserved[task_id]
        current = task.remaining_effort_minutes

        effective = None
        unreserved = None
        progress_write_required = None
        reason = None

        if task_id in unreported:
            reason = "past_session_needs_confirmation"

        elif task_id in reserved_after_deadline:
            reason = "reserved_block_exceeds_task_deadline"

        elif done > generated:
            reason = "reported_progress_exceeds_generation_effort"

        elif current not in (
            generated,
            generated - done,
        ):
            reason = "stored_task_effort_requires_review"

        else:
            effective = generated - done

            progress_write_required = (
                done > 0 and current == generated
            )

            if kept > effective:
                reason = "reserved_blocks_exceed_remaining_effort"

            elif effective > kept and task.due_at <= evaluated_at:
                reason = "deadline_passed_for_unreserved_work"

            else:
                unreserved = effective - kept

        results.append(
            TaskRecoveryBalance(
                task_id=task_id,
                generated_remaining_minutes=generated,
                stored_remaining_minutes=current,
                reported_completed_minutes=done,
                reserved_minutes=kept,
                effective_remaining_minutes=effective,
                unreserved_minutes=unreserved,
                progress_write_required=progress_write_required,
                review_reason=reason,
            )
        )

    return RecoveryEffortResult(
        triage=triage,
        tasks=tuple(results),
    )
