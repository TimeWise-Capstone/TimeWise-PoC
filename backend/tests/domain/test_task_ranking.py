
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.priority import PriorityContext
from app.domain.planning.task_ranking import rank_tasks


NOW = datetime(2026, 11, 4, 9, tzinfo=timezone.utc)
COURSE_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")


def make_task(
    identifier: int,
    **changes,
) -> AcademicTask:
    data = {
        "id": UUID(int=identifier),
        "course_id": COURSE_ID,
        "title": f"Academic Task {identifier}",
        "due_at": NOW + timedelta(days=2),
        "weight_percent": Decimal("25"),
        "estimated_effort_minutes": 180,
        "remaining_effort_minutes": 180,
        "difficulty": 3,
    }
    data.update(changes)
    return AcademicTask(**data)


def context(
    available: int = 360,
    evaluated_at: datetime = NOW,
) -> PriorityContext:
    return PriorityContext(
        evaluated_at=evaluated_at,
        available_minutes_before_deadline=available,
    )


def contexts_for(*tasks, available=360):
    return {
        task.id: context(available)
        for task in tasks
    }


def test_higher_priority_score_ranks_first() -> None:
    low = make_task(1, weight_percent=Decimal("5"))
    high = make_task(2, weight_percent=Decimal("90"))

    result = rank_tasks(
        [low, high],
        contexts_for(low, high),
    )

    assert [item.task.id for item in result] == [
        high.id, low.id
    ]
    assert [item.rank for item in result] == [1, 2]
    assert (
        result[0].explanation.total_score
        > result[1].explanation.total_score
    )


def test_earlier_deadline_breaks_equal_score() -> None:
    earlier = make_task(
        2, due_at=NOW + timedelta(days=2)
    )
    later = make_task(
        1, due_at=NOW + timedelta(days=3)
    )

    result = rank_tasks(
        [later, earlier],
        contexts_for(later, earlier),
    )

    assert result[0].task.id == earlier.id


def test_uuid_breaks_equal_score_and_deadline() -> None:
    first = make_task(1)
    second = make_task(2)

    result = rank_tasks(
        [second, first],
        contexts_for(first, second),
    )

    assert [item.task.id for item in result] == [
        first.id, second.id
    ]


def test_completed_tasks_are_excluded() -> None:
    completed = make_task(
        1, remaining_effort_minutes=0
    )
    active = make_task(2)

    result = rank_tasks(
        [completed, active],
        contexts_for(active),
    )

    assert len(result) == 1
    assert result[0].task.id == active.id


def test_all_completed_tasks_return_empty_ranking() -> None:
    completed = make_task(
        1, remaining_effort_minutes=0
    )

    assert rank_tasks([completed], {}) == ()


def test_empty_task_list_returns_empty_ranking() -> None:
    assert rank_tasks([], {}) == ()


def test_capacity_shortfall_is_reported() -> None:
    task = make_task(1)

    result = rank_tasks(
        [task],
        {task.id: context(100)},
    )

    assert result[0].capacity_shortfall_minutes == 80
    assert result[0].capacity_sufficient is False


def test_sufficient_individual_capacity() -> None:
    task = make_task(1)

    result = rank_tasks(
        [task],
        {task.id: context(180)},
    )

    assert result[0].capacity_shortfall_minutes == 0
    assert result[0].capacity_sufficient is True


def test_missing_context_is_rejected() -> None:
    task = make_task(1)

    with pytest.raises(ValueError, match="Missing priority context"):
        rank_tasks([task], {})


def test_duplicate_task_ids_are_rejected() -> None:
    first = make_task(1)
    duplicate = make_task(1)

    with pytest.raises(ValueError, match="Duplicate"):
        rank_tasks(
            [first, duplicate],
            contexts_for(first),
        )


def test_different_evaluation_times_are_rejected() -> None:
    first = make_task(1)
    second = make_task(2)

    with pytest.raises(ValueError, match="evaluation instant"):
        rank_tasks(
            [first, second],
            {
                first.id: context(evaluated_at=NOW),
                second.id: context(
                    evaluated_at=NOW + timedelta(minutes=1)
                ),
            },
        )


def test_equivalent_timezone_instants_are_accepted() -> None:
    first = make_task(1)
    second = make_task(2)

    eastern = timezone(timedelta(hours=-5))

    result = rank_tasks(
        [first, second],
        {
            first.id: context(evaluated_at=NOW),
            second.id: context(
                evaluated_at=NOW.astimezone(eastern)
            ),
        },
    )

    assert len(result) == 2


def test_ranking_is_independent_of_input_order() -> None:
    tasks = [
        make_task(3, weight_percent=Decimal("10")),
        make_task(1, weight_percent=Decimal("50")),
        make_task(2, weight_percent=Decimal("25")),
    ]

    contexts = contexts_for(*tasks)

    forward = rank_tasks(tasks, contexts)
    reversed_order = rank_tasks(
        list(reversed(tasks)),
        contexts,
    )

    assert forward == reversed_order


def test_invalid_task_is_rejected() -> None:
    with pytest.raises(TypeError, match="AcademicTask"):
        rank_tasks(["invalid"], {})


def test_invalid_context_is_rejected() -> None:
    task = make_task(1)

    with pytest.raises(TypeError, match="PriorityContext"):
        rank_tasks(
            [task],
            {task.id: "invalid"},
        )
