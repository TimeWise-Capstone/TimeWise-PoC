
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
from app.domain.planning.time_interval import TimeInterval


NOW = datetime(2026, 11, 4, 9, tzinfo=timezone.utc)
STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
COURSE = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")


def at(hour: int) -> datetime:
    return datetime(2026, 11, 4, hour, tzinfo=timezone.utc)


def make_task(
    identifier: int,
    *,
    due_at: datetime | None = None,
    remaining: int = 180,
) -> AcademicTask:
    return AcademicTask(
        id=UUID(int=identifier),
        course_id=COURSE,
        title=f"Task {identifier}",
        due_at=due_at or at(15),
        weight_percent=Decimal("25"),
        estimated_effort_minutes=180,
        remaining_effort_minutes=remaining,
        difficulty=3,
    )


def make_capacity(
    available: list[tuple[int, int]],
    blocked: list[tuple[int, int]] | None = None,
) -> StudyCapacity:
    windows = [
        AvailabilityWindow(
            id=uuid4(),
            student_id=STUDENT,
            interval=TimeInterval(at(start), at(end)),
        )
        for start, end in available
    ]

    commitments = [
        Commitment(
            id=uuid4(),
            student_id=STUDENT,
            title="Class",
            interval=TimeInterval(at(start), at(end)),
            confirmed=True,
        )
        for start, end in (blocked or [])
    ]

    return calculate_study_capacity(
        student_id=STUDENT,
        availability=windows,
        commitments=commitments,
    )


def test_capacity_is_clipped_to_each_task_deadline() -> None:
    capacity = make_capacity(
        [(9, 15)],
        blocked=[(11, 13)],
    )

    early = make_task(1, due_at=at(12))
    late = make_task(2, due_at=at(15))

    results = prioritize_tasks(
        [early, late],
        capacity=capacity,
        evaluated_at=NOW,
    )

    by_id = {item.task.id: item for item in results}

    assert (
        by_id[early.id]
        .explanation.context.available_minutes_before_deadline
        == 120
    )
    assert (
        by_id[late.id]
        .explanation.context.available_minutes_before_deadline
        == 240
    )

    assert by_id[early.id].capacity_shortfall_minutes == 60
    assert by_id[late.id].capacity_sufficient is True


def test_past_availability_is_not_counted() -> None:
    task = make_task(1)
    capacity = make_capacity([(9, 15)])

    results = prioritize_tasks(
        [task],
        capacity=capacity,
        evaluated_at=at(10),
    )

    assert (
        results[0]
        .explanation.context.available_minutes_before_deadline
        == 300
    )


def test_overdue_task_has_zero_future_capacity() -> None:
    task = make_task(
        1, due_at=NOW - timedelta(days=1)
    )

    results = prioritize_tasks(
        [task],
        capacity=make_capacity([(9, 15)]),
        evaluated_at=NOW,
    )

    assert (
        results[0]
        .explanation.context.available_minutes_before_deadline
        == 0
    )
    assert results[0].capacity_shortfall_minutes == 180


def test_no_availability_reports_shortfall() -> None:
    task = make_task(1)

    results = prioritize_tasks(
        [task],
        capacity=make_capacity([]),
        evaluated_at=NOW,
    )

    assert results[0].capacity_shortfall_minutes == 180
    assert results[0].capacity_sufficient is False


def test_overlapping_availability_is_not_double_counted() -> None:
    capacity = make_capacity(
        [(9, 12), (11, 15)],
        blocked=[(10, 13)],
    )

    results = prioritize_tasks(
        [make_task(1)],
        capacity=capacity,
        evaluated_at=NOW,
    )

    assert (
        results[0]
        .explanation.context.available_minutes_before_deadline
        == 180
    )


def test_equivalent_timezones_give_same_capacity() -> None:
    eastern = timezone(timedelta(hours=-5))
    task = make_task(1)

    capacity = make_capacity([(9, 15)])

    utc_results = prioritize_tasks(
        [task],
        capacity=capacity,
        evaluated_at=NOW,
    )

    eastern_results = prioritize_tasks(
        [task],
        capacity=capacity,
        evaluated_at=NOW.astimezone(eastern),
    )

    assert (
        utc_results[0]
        .explanation.context.available_minutes_before_deadline
        ==
        eastern_results[0]
        .explanation.context.available_minutes_before_deadline
    )


def test_completed_tasks_are_excluded() -> None:
    completed = make_task(1, remaining=0)

    assert prioritize_tasks(
        [completed],
        capacity=make_capacity([]),
        evaluated_at=NOW,
    ) == ()


def test_naive_evaluation_time_is_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        prioritize_tasks(
            [make_task(1)],
            capacity=make_capacity([(9, 15)]),
            evaluated_at=datetime(2026, 11, 4, 9),
        )


def test_invalid_capacity_is_rejected() -> None:
    with pytest.raises(TypeError, match="StudyCapacity"):
        prioritize_tasks(
            [make_task(1)],
            capacity=None,
            evaluated_at=NOW,
        )


def test_overlapping_free_windows_are_rejected() -> None:
    invalid_capacity = StudyCapacity(
        free_windows=(
            TimeInterval(at(9), at(12)),
            TimeInterval(at(11), at(15)),
        )
    )

    with pytest.raises(ValueError, match="overlapping"):
        prioritize_tasks(
            [make_task(1)],
            capacity=invalid_capacity,
            evaluated_at=NOW,
        )
