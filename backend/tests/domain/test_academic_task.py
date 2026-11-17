
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.domain.planning.academic_task import AcademicTask


TASK_ID = UUID("11111111-1111-4111-8111-111111111111")
COURSE_ID = UUID("22222222-2222-4222-8222-222222222222")
ASSESSMENT_ID = UUID("33333333-3333-4333-8333-333333333333")


def make_task(**changes) -> AcademicTask:
    data = {
        "id": TASK_ID,
        "course_id": COURSE_ID,
        "title": "Prepare for Midterm",
        "due_at": datetime(
            2026, 11, 15, 17, tzinfo=timezone.utc
        ),
        "weight_percent": Decimal("25"),
        "estimated_effort_minutes": 180,
        "remaining_effort_minutes": 180,
        "difficulty": 3,
        "source_assessment_id": ASSESSMENT_ID,
    }
    data.update(changes)
    return AcademicTask(**data)


def test_valid_assessment_linked_task() -> None:
    task = make_task()

    assert task.source_assessment_id == ASSESSMENT_ID
    assert task.course_id == COURSE_ID
    assert task.remaining_effort_minutes == 180
    assert task.is_complete is False


def test_unlinked_ungraded_task() -> None:
    task = make_task(
        source_assessment_id=None,
        weight_percent=Decimal("0"),
    )

    assert task.source_assessment_id is None
    assert task.weight_percent == Decimal("0")


def test_title_is_trimmed() -> None:
    task = make_task(title="  Prepare for Midterm  ")

    assert task.title == "Prepare for Midterm"


@pytest.mark.parametrize("title", ["", "   "])
def test_blank_title_is_rejected(title: str) -> None:
    with pytest.raises(ValueError, match="title"):
        make_task(title=title)


def test_naive_deadline_is_rejected() -> None:
    with pytest.raises(ValueError, match="timezone"):
        make_task(due_at=datetime(2026, 11, 15, 17))


@pytest.mark.parametrize(
    "weight",
    [Decimal("-1"), Decimal("100.01"), Decimal("NaN")],
)
def test_invalid_weight_is_rejected(weight: Decimal) -> None:
    with pytest.raises(ValueError, match="weight"):
        make_task(weight_percent=weight)


@pytest.mark.parametrize("effort", [0, -1, True])
def test_invalid_estimate_is_rejected(effort: object) -> None:
    with pytest.raises(ValueError, match="Estimated effort"):
        make_task(estimated_effort_minutes=effort)


@pytest.mark.parametrize("remaining", [-1, True, 1.5])
def test_invalid_remaining_effort_is_rejected(
    remaining: object,
) -> None:
    with pytest.raises(ValueError, match="Remaining effort"):
        make_task(remaining_effort_minutes=remaining)


@pytest.mark.parametrize("difficulty", [0, 6, True])
def test_invalid_difficulty_is_rejected(
    difficulty: object,
) -> None:
    with pytest.raises(ValueError, match="Difficulty"):
        make_task(difficulty=difficulty)


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "invalid"),
        ("course_id", "invalid"),
        ("source_assessment_id", "invalid"),
    ],
)
def test_invalid_identifiers_are_rejected(
    field: str, value: str
) -> None:
    with pytest.raises(ValueError, match="UUID"):
        make_task(**{field: value})


def test_remaining_effort_update_is_immutable() -> None:
    original = make_task()
    updated = original.with_remaining_effort(75)

    assert original.remaining_effort_minutes == 180
    assert updated.remaining_effort_minutes == 75

    assert updated.id == original.id
    assert updated.due_at == original.due_at
    assert updated.weight_percent == original.weight_percent
    assert updated.source_assessment_id == original.source_assessment_id


def test_zero_remaining_effort_marks_completion() -> None:
    completed = make_task().with_remaining_effort(0)

    assert completed.is_complete is True
    assert completed.remaining_effort_minutes == 0


def test_remaining_estimate_can_increase() -> None:
    updated = make_task().with_remaining_effort(240)

    assert updated.remaining_effort_minutes == 240
    assert updated.estimated_effort_minutes == 180
