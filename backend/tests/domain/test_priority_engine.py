
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.priority import PriorityContext, PriorityFactor
from app.domain.planning.priority_engine import score_task


NOW = datetime(2026, 11, 4, 9, tzinfo=timezone.utc)


def make_task(**changes) -> AcademicTask:
    data = {
        "id": uuid4(),
        "course_id": uuid4(),
        "title": "Midterm",
        "due_at": NOW + timedelta(days=2),
        "weight_percent": Decimal("25"),
        "estimated_effort_minutes": 180,
        "remaining_effort_minutes": 180,
        "difficulty": 3,
    }
    data.update(changes)
    return AcademicTask(**data)


def make_context(available=360, evaluated_at=NOW):
    return PriorityContext(
        evaluated_at=evaluated_at,
        available_minutes_before_deadline=available,
    )


def points(result, factor):
    return next(
        item.points
        for item in result.contributions
        if item.factor == factor
    )


def test_score_is_sum_of_five_explained_factors() -> None:
    result = score_task(make_task(), make_context())

    assert len(result.contributions) == 5
    assert result.total_score == Decimal("43.50")
    assert points(result, PriorityFactor.DEADLINE) == 28
    assert points(result, PriorityFactor.WEIGHT) == 5
    assert points(result, PriorityFactor.REMAINING_EFFORT) == Decimal("4.50")
    assert points(result, PriorityFactor.DIFFICULTY) == 6
    assert points(result, PriorityFactor.CAPACITY) == 0
    assert all(item.reason for item in result.contributions)


@pytest.mark.parametrize(
    "offset,expected",
    [
        (timedelta(minutes=-1), 40),
        (timedelta(0), 40),
        (timedelta(days=1), 35),
        (timedelta(days=3), 28),
        (timedelta(days=7), 18),
        (timedelta(days=8), 6),
    ],
)
def test_deadline_urgency(offset, expected) -> None:
    task = make_task(due_at=NOW + offset)
    result = score_task(task, make_context())

    assert points(result, PriorityFactor.DEADLINE) == expected


@pytest.mark.parametrize(
    "available,expected",
    [
        (0, 15),
        (179, 15),
        (180, 10),
        (300, 5),
        (360, 0),
    ],
)
def test_capacity_pressure(available, expected) -> None:
    result = score_task(make_task(), make_context(available))

    assert points(result, PriorityFactor.CAPACITY) == expected


def test_completed_task_receives_zero_priority() -> None:
    task = make_task(remaining_effort_minutes=0)
    result = score_task(task, make_context(available=0))

    assert result.total_score == 0
    assert "complete" in result.contributions[0].reason


def test_effort_points_are_capped() -> None:
    task = make_task(remaining_effort_minutes=2000)
    result = score_task(task, make_context())

    assert points(result, PriorityFactor.REMAINING_EFFORT) == 15


def test_weight_and_difficulty_affect_score() -> None:
    low = make_task(weight_percent=Decimal("0"), difficulty=1)
    high = make_task(weight_percent=Decimal("100"), difficulty=5)

    low_score = score_task(low, make_context())
    high_score = score_task(high, make_context())

    assert high_score.total_score > low_score.total_score


def test_equivalent_timezones_produce_same_score() -> None:
    task = make_task()
    eastern = timezone(timedelta(hours=-5))

    utc_result = score_task(task, make_context())
    local_result = score_task(
        task,
        make_context(evaluated_at=NOW.astimezone(eastern)),
    )

    assert utc_result.total_score == local_result.total_score


@pytest.mark.parametrize("invalid", [None, "invalid"])
def test_invalid_task_is_rejected(invalid) -> None:
    with pytest.raises(TypeError, match="AcademicTask"):
        score_task(invalid, make_context())


def test_scoring_is_deterministic_and_does_not_mutate_task() -> None:
    task = make_task()
    context = make_context()

    first = score_task(task, context)
    second = score_task(task, context)

    assert first == second
    assert task.remaining_effort_minutes == 180
    assert task.due_at == NOW + timedelta(days=2)
