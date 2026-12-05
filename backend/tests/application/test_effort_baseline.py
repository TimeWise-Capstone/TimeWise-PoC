from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.application.estimation.baseline import (
    MAX_RATIO,
    MIN_RATIO,
    RatioBaselineEstimator,
    shrunk_ratio,
    to_minutes,
)
from app.domain.estimation.effort import (
    EffortSample,
    EffortTask,
    EstimateSource,
)


NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
COURSE_ID = UUID("22222222-2222-4222-8222-222222222222")

TASK = EffortTask(
    task_id=UUID(int=1),
    course_id=COURSE_ID,
    difficulty=3,
    weight_percent=Decimal("20"),
    estimated_effort_minutes=200,
    due_at=datetime(2026, 12, 10, 23, 59, tzinfo=timezone.utc),
)


def past(number: int, planned: int, completed: int) -> EffortSample:
    return EffortSample(
        task_id=UUID(int=100 + number),
        course_id=COURSE_ID,
        difficulty=3,
        weight_percent=Decimal("10"),
        estimated_effort_minutes=planned,
        planned_minutes=planned,
        completed_minutes=completed,
        lead_days=1.0,
    )


def history(ratios: list[float]) -> list[EffortSample]:
    return [
        past(n, 100, round(100 * ratio))
        for n, ratio in enumerate(ratios)
    ]


def test_too_little_history_returns_student_estimate():
    result = RatioBaselineEstimator().estimate(TASK, history([0.5, 0.5]), NOW)

    assert result.source is EstimateSource.STUDENT_ESTIMATE
    assert result.suggested_minutes == 200
    assert result.history_size == 2


def test_ratio_is_pulled_toward_the_students_estimate():
    # Three tasks at 0.5 plus three imaginary tasks at 1.0.
    assert shrunk_ratio(history([0.5, 0.5, 0.5])) == pytest.approx(0.75)


def test_more_history_trusts_the_student_pattern_more():
    few = shrunk_ratio(history([0.6] * 3))
    many = shrunk_ratio(history([0.6] * 30))

    assert few > many > 0.6


def test_suggestion_scales_the_student_estimate():
    result = RatioBaselineEstimator().estimate(
        TASK,
        history([0.5, 0.5, 0.5]),
        NOW,
    )

    assert result.source is EstimateSource.BASELINE
    assert result.has_enough_history is True
    assert result.suggested_minutes == 150
    assert result.history_size == 3
    assert "75%" in result.reason


def test_ratio_is_clamped():
    assert shrunk_ratio(history([0.0] * 50)) == MIN_RATIO
    assert shrunk_ratio(history([5.0] * 50)) == MAX_RATIO


def test_overtime_history_suggests_more_time():
    # Possible once TIM-314 lets reports go over the planned block.
    result = RatioBaselineEstimator().estimate(
        TASK,
        history([1.5] * 6),
        NOW,
    )

    assert result.suggested_minutes > TASK.estimated_effort_minutes


@pytest.mark.parametrize(
    "estimate,ratio,expected",
    [(200, 0.75, 150), (61, 1.0, 60), (10, 0.1, 5), (93, 1.0, 95)],
)
def test_minutes_round_to_five(estimate, ratio, expected):
    assert to_minutes(estimate, ratio) == expected


def test_minimum_history_must_be_positive():
    with pytest.raises(ValueError):
        RatioBaselineEstimator(min_history=0)
