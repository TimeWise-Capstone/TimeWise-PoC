
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.planning.prioritize_tasks import prioritize_tasks
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.capacity import (
    StudyCapacity,
    calculate_study_capacity,
)
from app.domain.planning.commitment import Commitment
from app.domain.planning.study_allocator import allocate_study_blocks
from app.domain.planning.time_interval import TimeInterval


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
COURSE = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
PLAN = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
NOW = datetime(2026, 11, 4, 9, tzinfo=timezone.utc)


def at(hour: int) -> datetime:
    return datetime(2026, 11, 4, hour, tzinfo=timezone.utc)


def task(
    identifier: int,
    *,
    remaining: int = 90,
    due_at: datetime | None = None,
) -> AcademicTask:
    return AcademicTask(
        id=UUID(int=identifier),
        course_id=COURSE,
        title=f"Task {identifier}",
        due_at=due_at if due_at is not None else at(15),
        weight_percent=Decimal("25"),
        estimated_effort_minutes=180,
        remaining_effort_minutes=remaining,
        difficulty=3,
    )


def capacity(*periods: tuple[int, int]) -> StudyCapacity:
    return StudyCapacity(
        free_windows=tuple(
            TimeInterval(at(start), at(end))
            for start, end in periods
        )
    )


def schedule(
    tasks,
    free_capacity,
    *,
    evaluated_at=NOW,
    max_block_minutes=60,
):
    ranked = prioritize_tasks(
        tasks,
        capacity=free_capacity,
        evaluated_at=evaluated_at,
    )

    return allocate_study_blocks(
        ranked,
        student_id=STUDENT,
        plan_id=PLAN,
        capacity=free_capacity,
        evaluated_at=evaluated_at,
        max_block_minutes=max_block_minutes,
    )


def test_competing_tasks_share_finite_capacity() -> None:
    result = schedule([task(1), task(2)], capacity((9, 11)))

    by_id = {
        item.task_id: item for item in result.task_allocations
    }

    assert result.plan.total_duration == timedelta(hours=2)
    assert by_id[UUID(int=1)].allocated_minutes == 90
    assert by_id[UUID(int=2)].allocated_minutes == 30
    assert by_id[UUID(int=2)].unallocated_minutes == 60


def test_confirmed_commitments_are_never_scheduled_over() -> None:
    blocked = TimeInterval(at(10), at(11))

    free_capacity = calculate_study_capacity(
        student_id=STUDENT,
        availability=[
            AvailabilityWindow(
                uuid4(),
                STUDENT,
                TimeInterval(at(9), at(12)),
            )
        ],
        commitments=[
            Commitment(
                uuid4(),
                STUDENT,
                "Lecture",
                blocked,
                True,
            )
        ],
    )

    result = schedule([task(1), task(2)], free_capacity)

    assert result.plan.total_duration == timedelta(hours=2)

    assert all(
        not block.interval.overlaps(blocked)
        for block in result.plan.blocks
    )


def test_blocks_end_before_task_deadline() -> None:
    early = task(1, remaining=120, due_at=at(10))

    result = schedule([early], capacity((9, 12)))

    assert len(result.plan.blocks) == 1
    assert result.plan.blocks[0].interval.end_at == at(10)
    assert result.task_allocations[0].unallocated_minutes == 60


def test_overdue_task_has_no_future_allocation() -> None:
    overdue = task(
        1,
        remaining=120,
        due_at=NOW - timedelta(days=1),
    )

    result = schedule([overdue], capacity((9, 12)))

    assert result.plan.blocks == ()
    assert result.task_allocations[0].unallocated_minutes == 120


def test_no_available_time_reports_unallocated_work() -> None:
    result = schedule([task(1)], capacity())

    assert result.plan.blocks == ()
    assert result.task_allocations[0].unallocated_minutes == 90


def test_scheduler_excludes_past_hours() -> None:
    result = schedule(
        [task(1)],
        capacity((9, 12)),
        evaluated_at=at(10),
    )

    assert result.plan.blocks[0].interval.start_at == at(10)


def test_repeated_allocation_is_deterministic() -> None:
    tasks = [task(1), task(2)]
    free_capacity = capacity((9, 12))

    first = schedule(tasks, free_capacity)
    second = schedule(tasks, free_capacity)

    assert first == second


def test_maximum_block_length_is_respected() -> None:
    result = schedule(
        [task(1)],
        capacity((9, 12)),
        max_block_minutes=45,
    )

    assert len(result.plan.blocks) == 2
    assert all(
        block.duration <= timedelta(minutes=45)
        for block in result.plan.blocks
    )


def test_completed_tasks_are_not_allocated() -> None:
    result = schedule([task(1, remaining=0)], capacity((9, 12)))

    assert result.plan.blocks == ()
    assert result.task_allocations == ()


def test_overlapping_free_windows_are_rejected() -> None:
    ranked = prioritize_tasks(
        [task(1)],
        capacity=capacity((9, 12)),
        evaluated_at=NOW,
    )

    with pytest.raises(ValueError, match="Overlapping"):
        allocate_study_blocks(
            ranked,
            student_id=STUDENT,
            plan_id=PLAN,
            capacity=capacity((9, 11), (10, 12)),
            evaluated_at=NOW,
        )


def test_inconsistent_evaluation_time_is_rejected() -> None:
    free_capacity = capacity((9, 12))
    ranked = prioritize_tasks(
        [task(1)],
        capacity=free_capacity,
        evaluated_at=NOW,
    )

    with pytest.raises(ValueError, match="evaluation instant"):
        allocate_study_blocks(
            ranked,
            student_id=STUDENT,
            plan_id=PLAN,
            capacity=free_capacity,
            evaluated_at=at(10),
        )


def test_nonconsecutive_ranks_are_rejected() -> None:
    free_capacity = capacity((9, 12))
    ranked = prioritize_tasks(
        [task(1)],
        capacity=free_capacity,
        evaluated_at=NOW,
    )

    invalid = replace(ranked[0], rank=2)

    with pytest.raises(ValueError, match="consecutive"):
        allocate_study_blocks(
            [invalid],
            student_id=STUDENT,
            plan_id=PLAN,
            capacity=free_capacity,
            evaluated_at=NOW,
        )


@pytest.mark.parametrize("limit", [0, -1, True])
def test_invalid_block_limit_is_rejected(limit) -> None:
    with pytest.raises(ValueError, match="max_block_minutes"):
        schedule(
            [task(1)],
            capacity((9, 12)),
            max_block_minutes=limit,
        )
