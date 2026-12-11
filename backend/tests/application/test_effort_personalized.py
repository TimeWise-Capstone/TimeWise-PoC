import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.application.estimation.personalized import (
    PersonalizedEffortEstimator,
    leave_one_out_errors,
)
from app.domain.estimation.effort import (
    EffortSample,
    EffortTask,
    EstimateSource,
)


NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
COURSE_ID = UUID("22222222-2222-4222-8222-222222222222")


def task(difficulty: int) -> EffortTask:
    return EffortTask(
        task_id=UUID(int=1),
        course_id=COURSE_ID,
        difficulty=difficulty,
        weight_percent=Decimal("20"),
        estimated_effort_minutes=200,
        due_at=NOW + timedelta(days=6),
    )


def past(number: int, difficulty: int, ratio: float) -> EffortSample:
    return EffortSample(
        task_id=UUID(int=100 + number),
        course_id=COURSE_ID,
        difficulty=difficulty,
        weight_percent=Decimal("20"),
        estimated_effort_minutes=200,
        planned_minutes=200,
        completed_minutes=round(200 * ratio),
        lead_days=3.0,
    )


def difficulty_driven(count: int) -> list[EffortSample]:
    """Easy tasks finish early, hard tasks use the full plan."""

    ratios = {1: 0.55, 2: 0.65, 3: 0.75, 4: 0.88, 5: 1.0}

    return [
        past(n, difficulty, ratios[difficulty])
        for n in range(count)
        for difficulty in [n % 5 + 1]
    ]


def flat(count: int) -> list[EffortSample]:
    return [past(n, n % 5 + 1, 0.8) for n in range(count)]


def noisy(count: int) -> list[EffortSample]:
    """Ratios that have nothing to do with the features."""

    rng = random.Random(0)

    return [
        past(n, rng.randint(1, 5), rng.uniform(0.5, 1.0))
        for n in range(count)
    ]


def test_no_history_returns_student_estimate():
    result = PersonalizedEffortEstimator().estimate(task(3), [], NOW)

    assert result.source is EstimateSource.STUDENT_ESTIMATE
    assert result.has_enough_history is False


def test_short_history_uses_the_baseline():
    result = PersonalizedEffortEstimator().estimate(task(3), flat(5), NOW)

    assert result.source is EstimateSource.BASELINE


def test_model_wins_when_history_has_a_pattern():
    history = difficulty_driven(20)
    baseline_error, ridge_error = leave_one_out_errors(history)

    assert ridge_error < baseline_error

    estimator = PersonalizedEffortEstimator()
    easy = estimator.estimate(task(1), history, NOW)
    hard = estimator.estimate(task(5), history, NOW)

    assert easy.source is EstimateSource.PERSONAL_MODEL
    assert easy.suggested_minutes < hard.suggested_minutes
    assert "tasks like this one" in easy.reason


def test_baseline_kept_when_model_does_not_help():
    history = noisy(12)
    baseline_error, ridge_error = leave_one_out_errors(history)

    assert ridge_error > baseline_error

    result = PersonalizedEffortEstimator().estimate(task(5), history, NOW)

    assert result.source is EstimateSource.BASELINE
    assert result.suggested_minutes < 200


def test_model_history_cannot_be_below_baseline_history():
    with pytest.raises(ValueError):
        PersonalizedEffortEstimator(min_history=5, min_model_history=4)
