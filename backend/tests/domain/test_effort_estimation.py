from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.domain.estimation.effort import (
    EffortEstimate,
    EffortSample,
    EffortTask,
    EstimateSource,
)


TASK_ID = UUID("44444444-4444-4444-8444-444444444444")
COURSE_ID = UUID("22222222-2222-4222-8222-222222222222")
DUE = datetime(2026, 12, 10, 23, 59, tzinfo=timezone.utc)


def sample(**overrides) -> EffortSample:
    values = dict(
        task_id=TASK_ID,
        course_id=COURSE_ID,
        difficulty=3,
        weight_percent=Decimal("20"),
        estimated_effort_minutes=120,
        planned_minutes=120,
        completed_minutes=90,
        lead_days=2.5,
    )
    values.update(overrides)
    return EffortSample(**values)


def estimate(**overrides) -> EffortEstimate:
    values = dict(
        task_id=TASK_ID,
        student_estimate_minutes=120,
        suggested_minutes=120,
        has_enough_history=False,
        source=EstimateSource.STUDENT_ESTIMATE,
        history_size=0,
        reason="Not enough history yet.",
    )
    values.update(overrides)
    return EffortEstimate(**values)


def test_task_accepts_valid_fields():
    task = EffortTask(
        task_id=TASK_ID,
        course_id=COURSE_ID,
        difficulty=4,
        weight_percent=Decimal("15.5"),
        estimated_effort_minutes=90,
        due_at=DUE,
    )

    assert task.estimated_effort_minutes == 90


@pytest.mark.parametrize(
    "field,value",
    [
        ("difficulty", 0),
        ("difficulty", 6),
        ("weight_percent", Decimal("101")),
        ("estimated_effort_minutes", 0),
        ("due_at", datetime(2026, 12, 10)),
    ],
)
def test_task_rejects_invalid_fields(field, value):
    values = dict(
        task_id=TASK_ID,
        course_id=COURSE_ID,
        difficulty=3,
        weight_percent=Decimal("20"),
        estimated_effort_minutes=60,
        due_at=DUE,
    )
    values[field] = value

    with pytest.raises(ValueError):
        EffortTask(**values)


def test_sample_ratio_is_completed_over_planned():
    assert sample().ratio == pytest.approx(0.75)


def test_sample_allows_completed_over_planned():
    # Ready for TIM-314, when reports can record overtime.
    assert sample(completed_minutes=180).ratio == pytest.approx(1.5)


@pytest.mark.parametrize(
    "field,value",
    [
        ("planned_minutes", 0),
        ("completed_minutes", -1),
        ("lead_days", "soon"),
    ],
)
def test_sample_rejects_invalid_fields(field, value):
    with pytest.raises(ValueError):
        sample(**{field: value})


def test_estimate_without_history_must_use_student_estimate():
    with pytest.raises(ValueError):
        estimate(source=EstimateSource.BASELINE)


def test_estimate_with_history_can_use_baseline():
    result = estimate(
        has_enough_history=True,
        source=EstimateSource.BASELINE,
        suggested_minutes=95,
        history_size=6,
    )

    assert result.suggested_minutes == 95


@pytest.mark.parametrize(
    "field,value",
    [
        ("suggested_minutes", 0),
        ("student_estimate_minutes", -5),
        ("history_size", -1),
        ("reason", "  "),
    ],
)
def test_estimate_rejects_invalid_fields(field, value):
    with pytest.raises(ValueError):
        estimate(**{field: value})
