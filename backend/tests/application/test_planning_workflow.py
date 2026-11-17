
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from app.application.planning.planning_workflow import (
    PlanningWorkflowResult,
    run_planning_workflow,
)
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.commitment import Commitment
from app.domain.planning.time_interval import TimeInterval


STUDENT = UUID(int=1)
PLAN = UUID(int=2)
COURSE = UUID(int=3)
NOW = datetime(2026, 11, 4, 9, tzinfo=timezone.utc)


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(
        2026, 11, 4, hour, minute, tzinfo=timezone.utc
    )


def task(
    identifier: int,
    *,
    weight: str = "25",
    remaining: int = 90,
) -> AcademicTask:
    return AcademicTask(
        id=UUID(int=identifier),
        course_id=COURSE,
        title=f"Task {identifier}",
        due_at=at(15),
        weight_percent=Decimal(weight),
        estimated_effort_minutes=180,
        remaining_effort_minutes=remaining,
        difficulty=3,
    )


def free_window(start: int, end: int) -> AvailabilityWindow:
    return AvailabilityWindow(
        id=UUID(int=20),
        student_id=STUDENT,
        interval=TimeInterval(at(start), at(end)),
    )


def lecture(*, confirmed: bool = True) -> Commitment:
    return Commitment(
        id=UUID(int=21),
        student_id=STUDENT,
        title="Lecture",
        interval=TimeInterval(at(10), at(11)),
        confirmed=confirmed,
    )


def workflow(
    tasks,
    *,
    availability=(),
    commitments=(),
) -> PlanningWorkflowResult:
    return run_planning_workflow(
        student_id=STUDENT,
        plan_id=PLAN,
        evaluated_at=NOW,
        tasks=tasks,
        availability=availability,
        commitments=commitments,
    )


def test_workflow_generates_ranked_nonoverlapping_plan():
    result = workflow(
        [task(11), task(10, weight="90")],
        availability=[free_window(9, 12)],
        commitments=[lecture()],
    )

    assert isinstance(result, PlanningWorkflowResult)

    assert [
        item.task.id for item in result.ranked_tasks
    ] == [
        UUID(int=10),
        UUID(int=11),
    ]

    plan = result.allocation.plan

    assert plan.student_id == STUDENT
    assert plan.id == PLAN
    assert plan.total_duration == timedelta(minutes=120)

    assert [
        (block.interval.start_at, block.interval.end_at)
        for block in plan.blocks
    ] == [
        (at(9), at(10)),
        (at(11), at(11, 30)),
        (at(11, 30), at(12)),
    ]

    assert [
        item.unallocated_minutes
        for item in result.allocation.task_allocations
    ] == [0, 60]


def test_unconfirmed_commitment_does_not_block_time():
    result = workflow(
        [task(10)],
        availability=[free_window(9, 11)],
        commitments=[lecture(confirmed=False)],
    )

    assert result.allocation.plan.total_duration == (
        timedelta(minutes=90)
    )
    assert (
        result.allocation.task_allocations[0]
        .unallocated_minutes == 0
    )


def test_no_availability_reports_unallocated_effort():
    result = workflow([task(10)])

    assert result.allocation.plan.blocks == ()
    assert (
        result.allocation.task_allocations[0]
        .unallocated_minutes == 90
    )


def test_empty_tasks_generate_empty_plan():
    result = workflow(
        [],
        availability=[free_window(9, 12)],
    )

    assert result.ranked_tasks == ()
    assert result.allocation.plan.blocks == ()
    assert result.allocation.task_allocations == ()


def test_workflow_is_deterministic():
    tasks = [task(10, weight="90"), task(11)]
    availability = [free_window(9, 12)]
    commitments = [lecture()]

    first = workflow(
        tasks,
        availability=availability,
        commitments=commitments,
    )

    second = workflow(
        list(reversed(tasks)),
        availability=availability,
        commitments=commitments,
    )

    assert first == second
