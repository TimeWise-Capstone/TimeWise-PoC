
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.recovery_effort import (
    reconcile_recovery_effort,
)
from app.domain.planning.study_allocator import TaskAllocation
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.study_session_report import (
    StudySessionOutcome,
    StudySessionReport,
)
from app.domain.planning.time_interval import TimeInterval


STUDENT = UUID(int=1)
PLAN = UUID(int=2)
TASK = UUID(int=3)
NOW = datetime(2026, 11, 24, 12, tzinfo=timezone.utc)


def at(hour):
    return datetime(
        2026, 11, 24, hour, tzinfo=timezone.utc
    )


def task(minutes=180, task_id=TASK):
    return AcademicTask(
        id=task_id,
        course_id=UUID(int=4),
        title="Project",
        due_at=at(23),
        weight_percent=Decimal("25"),
        estimated_effort_minutes=180,
        remaining_effort_minutes=minutes,
        difficulty=3,
    )


def block(identifier, start, end, task_id=TASK):
    return StudyBlock(
        id=UUID(int=identifier),
        student_id=STUDENT,
        task_id=task_id,
        interval=TimeInterval(at(start), at(end)),
    )


def report(item, outcome, completed):
    return StudySessionReport(
        student_id=STUDENT,
        plan_id=PLAN,
        block_id=item.id,
        outcome=outcome,
        planned_minutes=60,
        completed_minutes=completed,
        reported_at=at(12),
    )


def run(blocks, reports=(), tasks=None, allocations=None):
    if tasks is None:
        tasks = (task(),)

    if allocations is None:
        allocated = sum(
            int(item.duration.total_seconds() // 60)
            for item in blocks
        )
        allocations = (
            TaskAllocation(
                task_id=TASK,
                allocated_minutes=allocated,
                unallocated_minutes=180 - allocated,
            ),
        )

    return reconcile_recovery_effort(
        plan=StudyPlan(
            id=PLAN,
            student_id=STUDENT,
            blocks=tuple(blocks),
        ),
        tasks=tasks,
        reports=reports,
        generation_allocations=allocations,
        evaluated_at=NOW,
    )


def test_completed_missed_and_future_blocks():
    a = block(10, 8, 9)
    b = block(11, 9, 10)
    c = block(12, 13, 14)

    result = run(
        (a, b, c),
        (
            report(a, StudySessionOutcome.COMPLETED, 60),
            report(b, StudySessionOutcome.MISSED, 0),
        ),
    )

    balance = result.tasks[0]

    assert balance.reported_completed_minutes == 60
    assert balance.effective_remaining_minutes == 120
    assert balance.reserved_minutes == 60
    assert balance.unreserved_minutes == 60
    assert balance.progress_write_required is True
    assert result.ready_for_proposal


def test_partial_and_missed_work_not_double_counted():
    a = block(10, 8, 9)
    b = block(11, 9, 10)
    c = block(12, 13, 14)

    result = run(
        (a, b, c),
        (
            report(
                a,
                StudySessionOutcome.PARTIALLY_COMPLETED,
                25,
            ),
            report(b, StudySessionOutcome.MISSED, 0),
        ),
    )

    assert result.tasks[0].unreserved_minutes == 95


def test_already_updated_task_effort_not_subtracted_twice():
    a = block(10, 8, 9)
    b = block(11, 9, 10)
    c = block(12, 13, 14)

    result = run(
        (a, b, c),
        (
            report(a, StudySessionOutcome.COMPLETED, 60),
            report(b, StudySessionOutcome.MISSED, 0),
        ),
        tasks=(task(120),),
    )

    assert result.tasks[0].effective_remaining_minutes == 120
    assert result.tasks[0].unreserved_minutes == 60
    assert result.tasks[0].progress_write_required is False


def test_conflicting_manual_effort_requires_review():
    a = block(10, 8, 9)
    b = block(11, 9, 10)
    c = block(12, 13, 14)

    result = run(
        (a, b, c),
        (
            report(a, StudySessionOutcome.COMPLETED, 60),
            report(b, StudySessionOutcome.MISSED, 0),
        ),
        tasks=(task(90),),
    )

    assert (
        result.tasks[0].review_reason
        == "stored_task_effort_requires_review"
    )
    assert result.tasks[0].unreserved_minutes is None
    assert not result.ready_for_proposal


def test_unreported_past_requires_confirmation():
    result = run(
        (
            block(10, 8, 9),
            block(11, 13, 14),
        )
    )

    assert (
        result.tasks[0].review_reason
        == "past_session_needs_confirmation"
    )
    assert result.tasks[0].unreserved_minutes is None


def test_originally_unallocated_work_is_identified():
    result = run((block(11, 13, 14),))

    assert result.tasks[0].unreserved_minutes == 120
    assert result.triage.missed_reports == ()


def test_active_block_remains_reserved():
    result = run((block(10, 11, 13),))

    assert result.tasks[0].reserved_minutes == 120
    assert result.tasks[0].unreserved_minutes == 60


def test_fully_completed_plan_needs_no_more_blocks():
    items = (
        block(10, 8, 9),
        block(11, 9, 10),
        block(12, 10, 11),
    )

    result = run(
        items,
        tuple(
            report(item, StudySessionOutcome.COMPLETED, 60)
            for item in items
        ),
        tasks=(task(0),),
    )

    assert result.tasks[0].effective_remaining_minutes == 0
    assert result.tasks[0].unreserved_minutes == 0
    assert result.ready_for_proposal


def test_snapshot_allocation_mismatch_rejected():
    with pytest.raises(
        ValueError,
        match="generation allocation",
    ):
        run(
            (block(11, 13, 14),),
            allocations=(
                TaskAllocation(TASK, 120, 60),
            ),
        )


def test_missing_generation_task_rejected():
    with pytest.raises(
        ValueError,
        match="saved generation snapshot",
    ):
        run((), allocations=())


def test_duplicate_allocations_rejected():
    with pytest.raises(
        ValueError,
        match="Duplicate generation",
    ):
        run(
            (),
            allocations=(
                TaskAllocation(TASK, 0, 180),
                TaskAllocation(TASK, 0, 180),
            ),
        )


def test_unknown_task_block_rejected():
    with pytest.raises(
        ValueError,
        match="unknown academic task",
    ):
        run(
            (block(11, 13, 14, UUID(int=50)),),
        )


def test_inputs_are_not_mutated():
    blocks = (block(11, 13, 14),)
    tasks = (task(),)
    allocations = (TaskAllocation(TASK, 60, 120),)

    first = run(
        blocks,
        tasks=tasks,
        allocations=allocations,
    )
    second = run(
        blocks,
        tasks=tasks,
        allocations=allocations,
    )

    assert first == second
    assert tasks[0].remaining_effort_minutes == 180
    assert blocks[0].interval.start_at == at(13)


def test_empty_plan_and_tasks():
    result = run(
        (),
        tasks=(),
        allocations=(),
    )

    assert result.tasks == ()
    assert result.ready_for_proposal


def test_expired_deadline_prevents_proposal():
    old = block(10, 8, 9)

    result = run(
        (old,),
        reports=(
            report(old, StudySessionOutcome.MISSED, 0),
        ),
        tasks=(
            replace(task(), due_at=at(11)),
        ),
    )

    assert (
        result.tasks[0].review_reason
        == "deadline_passed_for_unreserved_work"
    )
    assert result.tasks[0].unreserved_minutes is None
    assert not result.ready_for_proposal


def test_future_block_after_changed_deadline_requires_review():
    result = run(
        (block(11, 13, 14),),
        tasks=(
            replace(task(), due_at=at(13)),
        ),
    )

    assert (
        result.tasks[0].review_reason
        == "reserved_block_exceeds_task_deadline"
    )
    assert not result.ready_for_proposal


# FA2-FIX-01: Exclude completed non-generation tasks only.


@pytest.mark.parametrize("completed_count", [1, 2])
def test_completed_task_outside_generation_preserves_balance(
    completed_count,
):
    original = task()

    completed = tuple(
        task(
            0,
            task_id=UUID(int=50 + index),
        )
        for index in range(completed_count)
    )

    past = block(10, 8, 9)
    future = block(11, 13, 14)

    reports = (
        report(
            past,
            StudySessionOutcome.PARTIALLY_COMPLETED,
            25,
        ),
    )

    control = run(
        (past, future),
        reports=reports,
        tasks=(original,),
    )

    result = run(
        (past, future),
        reports=reports,
        tasks=(original, *completed),
    )

    # Extra completed records must not affect recovery.
    assert result == control
    assert result.ready_for_proposal

    assert len(result.tasks) == 1

    balance = result.tasks[0]

    assert balance.task_id == TASK
    assert balance.generated_remaining_minutes == 180
    assert balance.reported_completed_minutes == 25
    assert balance.effective_remaining_minutes == 155
    assert balance.reserved_minutes == 60
    assert balance.unreserved_minutes == 95

    assert original.remaining_effort_minutes == 180
    assert all(item.is_complete for item in completed)


def test_completed_tasks_outside_empty_generation_are_ignored():
    completed = (
        task(0, task_id=UUID(int=50)),
        task(0, task_id=UUID(int=51)),
    )

    result = run(
        (),
        tasks=completed,
        allocations=(),
    )

    assert result.tasks == ()
    assert result.ready_for_proposal


def test_historical_task_completion_requires_valid_progress():
    past = block(10, 8, 9)

    result = run(
        (past,),
        reports=(
            report(
                past,
                StudySessionOutcome.PARTIALLY_COMPLETED,
                25,
            ),
        ),
        tasks=(task(0),),
    )

    assert len(result.tasks) == 1
    assert result.tasks[0].task_id == TASK
    assert result.tasks[0].review_reason == (
        "stored_task_effort_requires_review"
    )
    assert not result.ready_for_proposal
