from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.application.estimation.errors import EffortTaskNotFoundError
from app.application.estimation.estimate_effort import EstimateEffort
from app.application.estimation.pass_through import (
    PassThroughEffortEstimator,
)
from app.application.estimation.personalized import (
    PersonalizedEffortEstimator,
)
from app.domain.estimation.effort import EffortTask, EstimateSource
from app.domain.estimation.history import SessionHistoryRow
from app.domain.planning.study_session_report import StudySessionOutcome


NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
STUDENT_ID = UUID("11111111-1111-4111-8111-111111111111")
OTHER_STUDENT_ID = UUID("99999999-9999-4999-8999-999999999999")
COURSE_ID = UUID("22222222-2222-4222-8222-222222222222")
TASK_ID = UUID("44444444-4444-4444-8444-444444444444")

TASK = EffortTask(
    task_id=TASK_ID,
    course_id=COURSE_ID,
    difficulty=3,
    weight_percent=Decimal("20"),
    estimated_effort_minutes=120,
    due_at=NOW + timedelta(days=4),
)


def row(task: int, completed: int) -> SessionHistoryRow:
    return SessionHistoryRow(
        task_id=UUID(int=task),
        course_id=COURSE_ID,
        difficulty=3,
        weight_percent=Decimal("20"),
        estimated_effort_minutes=60,
        due_at=NOW - timedelta(days=task),
        outcome=(
            StudySessionOutcome.COMPLETED
            if completed == 60
            else StudySessionOutcome.PARTIALLY_COMPLETED
        ),
        planned_minutes=60,
        completed_minutes=completed,
        start_at=NOW - timedelta(days=task + 2),
    )


class FakeReader:
    def __init__(self, rows: list[SessionHistoryRow]) -> None:
        self.rows = rows
        self.calls: list[tuple[UUID, UUID | None]] = []

    def get_task(self, student_id, task_id):
        if student_id == STUDENT_ID and task_id == TASK_ID:
            return TASK

        return None

    def list_session_rows(self, student_id, exclude_task_id=None):
        self.calls.append((student_id, exclude_task_id))

        return tuple(
            item for item in self.rows
            if item.task_id != exclude_task_id
        )


def test_uses_the_students_history_without_the_task_itself():
    reader = FakeReader([row(1, 30), row(2, 30), row(3, 30)])

    result = EstimateEffort(reader, PersonalizedEffortEstimator()).estimate(
        STUDENT_ID,
        TASK_ID,
        NOW,
    )

    assert reader.calls == [(STUDENT_ID, TASK_ID)]
    assert result.source is EstimateSource.BASELINE
    assert result.history_size == 3
    assert result.suggested_minutes == 90


def test_new_student_gets_their_own_estimate():
    result = EstimateEffort(FakeReader([]), PersonalizedEffortEstimator()).estimate(
        STUDENT_ID,
        TASK_ID,
        NOW,
    )

    assert result.source is EstimateSource.STUDENT_ESTIMATE
    assert result.suggested_minutes == 120


def test_another_students_task_is_not_found():
    use_case = EstimateEffort(FakeReader([]), PassThroughEffortEstimator())

    with pytest.raises(EffortTaskNotFoundError):
        use_case.estimate(OTHER_STUDENT_ID, TASK_ID, NOW)


def test_requires_timezone_aware_now():
    use_case = EstimateEffort(FakeReader([]), PassThroughEffortEstimator())

    with pytest.raises(ValueError):
        use_case.estimate(STUDENT_ID, TASK_ID, datetime(2026, 12, 5))
