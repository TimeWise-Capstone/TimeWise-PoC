from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from app.application.estimation.pass_through import (
    PassThroughEffortEstimator,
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
    estimated_effort_minutes=150,
    due_at=datetime(2026, 12, 10, 23, 59, tzinfo=timezone.utc),
)


def past(number: int) -> EffortSample:
    return EffortSample(
        task_id=UUID(int=100 + number),
        course_id=COURSE_ID,
        difficulty=3,
        weight_percent=Decimal("10"),
        estimated_effort_minutes=60,
        planned_minutes=60,
        completed_minutes=30,
        lead_days=1.0,
    )


def test_returns_student_estimate_with_no_history():
    result = PassThroughEffortEstimator().estimate(TASK, [], NOW)

    assert result.suggested_minutes == 150
    assert result.student_estimate_minutes == 150
    assert result.has_enough_history is False
    assert result.source is EstimateSource.STUDENT_ESTIMATE
    assert result.history_size == 0
    assert result.reason


def test_ignores_history_but_reports_its_size():
    history = [past(n) for n in range(10)]

    result = PassThroughEffortEstimator().estimate(TASK, history, NOW)

    assert result.suggested_minutes == 150
    assert result.history_size == 10
