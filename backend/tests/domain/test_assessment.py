from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.domain.academic.assessment import Assessment


def make_assessment(**changes: object) -> Assessment:
    data = {
        "id": UUID("11111111-1111-4111-8111-111111111111"),
        "course_id": UUID("22222222-2222-4222-8222-222222222222"),
        "title": "Midterm Exam",
        "due_at": datetime(2026, 11, 15, 17, tzinfo=timezone.utc),
        "weight_percent": Decimal("25.0"),
        "estimated_effort_minutes": 180,
        "difficulty": 3,
    }

    data.update(changes)
    return Assessment(**data)


def test_new_assessment_is_unconfirmed() -> None:
    assessment = make_assessment()

    assert assessment.confirmed is False
    assert assessment.title == "Midterm Exam"


def test_confirmation_returns_new_immutable_assessment() -> None:
    original = make_assessment()
    confirmed = original.confirm()

    assert original.confirmed is False
    assert confirmed.confirmed is True
    assert confirmed.id == original.id


def test_title_is_trimmed() -> None:
    assessment = make_assessment(title="  Lab Report  ")

    assert assessment.title == "Lab Report"


@pytest.mark.parametrize("title", ["", "   "])
def test_blank_title_is_rejected(title: str) -> None:
    with pytest.raises(ValueError, match="title"):
        make_assessment(title=title)


def test_naive_deadline_is_rejected() -> None:
    with pytest.raises(ValueError, match="timezone"):
        make_assessment(due_at=datetime(2026, 11, 15, 17))


@pytest.mark.parametrize(
    "weight",
    [Decimal("-1"), Decimal("100.01"), Decimal("NaN")],
)
def test_invalid_weight_is_rejected(weight: Decimal) -> None:
    with pytest.raises(ValueError, match="weight"):
        make_assessment(weight_percent=weight)


@pytest.mark.parametrize("minutes", [0, -30, True, 2.5])
def test_invalid_effort_is_rejected(minutes: object) -> None:
    with pytest.raises(ValueError, match="effort"):
        make_assessment(estimated_effort_minutes=minutes)


@pytest.mark.parametrize("difficulty", [0, 6, True, 2.5])
def test_invalid_difficulty_is_rejected(difficulty: object) -> None:
    with pytest.raises(ValueError, match="Difficulty"):
        make_assessment(difficulty=difficulty)