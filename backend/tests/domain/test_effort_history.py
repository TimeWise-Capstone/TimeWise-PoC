from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.domain.estimation.history import SessionHistoryRow, build_samples
from app.domain.planning.study_session_report import StudySessionOutcome


COURSE_ID = UUID("22222222-2222-4222-8222-222222222222")
DUE = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
COMPLETED = StudySessionOutcome.COMPLETED
PARTIAL = StudySessionOutcome.PARTIALLY_COMPLETED
MISSED = StudySessionOutcome.MISSED


def row(
    task: int,
    outcome: StudySessionOutcome,
    planned: int,
    completed: int,
    days_before_due: float,
) -> SessionHistoryRow:
    return SessionHistoryRow(
        task_id=UUID(int=task),
        course_id=COURSE_ID,
        difficulty=3,
        weight_percent=Decimal("20"),
        estimated_effort_minutes=180,
        due_at=DUE,
        outcome=outcome,
        planned_minutes=planned,
        completed_minutes=completed,
        start_at=DUE - timedelta(days=days_before_due),
    )


def test_groups_sessions_into_one_sample_per_task():
    samples = build_samples([
        row(2, COMPLETED, 60, 60, 4),
        row(1, PARTIAL, 60, 30, 2),
        row(2, PARTIAL, 60, 45, 2),
    ])

    assert [s.task_id for s in samples] == [UUID(int=1), UUID(int=2)]
    assert samples[1].planned_minutes == 120
    assert samples[1].completed_minutes == 105
    assert samples[1].ratio == pytest.approx(0.875)


def test_skips_missed_sessions():
    samples = build_samples([
        row(1, COMPLETED, 60, 60, 3),
        row(1, MISSED, 60, 0, 1),
    ])

    assert samples[0].planned_minutes == 60
    assert samples[0].ratio == pytest.approx(1.0)


def test_task_with_only_missed_sessions_gives_no_sample():
    assert build_samples([row(1, MISSED, 60, 0, 1)]) == ()


def test_lead_days_are_weighted_by_planned_minutes():
    samples = build_samples([
        row(1, COMPLETED, 30, 30, 4),
        row(1, COMPLETED, 90, 90, 0),
    ])

    assert samples[0].lead_days == pytest.approx(1.0)


def test_sessions_after_the_deadline_count_as_zero_lead():
    samples = build_samples([row(1, COMPLETED, 60, 60, -2)])

    assert samples[0].lead_days == 0.0
