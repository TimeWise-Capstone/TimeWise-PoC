import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.application.estimation.features import (
    FEATURE_NAMES,
    MAX_LEAD_DAYS,
    sample_features,
    task_features,
)
from app.domain.estimation.effort import EffortTask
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


def test_sample_features_match_feature_names():
    sample = build_samples([row(1, COMPLETED, 60, 60, 2)])[0]
    features = sample_features(sample)

    assert len(features) == len(FEATURE_NAMES)
    assert features == pytest.approx((3.0, 20.0, math.log(180), 2.0))


def test_task_features_use_half_the_days_left():
    task = EffortTask(
        task_id=UUID(int=9),
        course_id=COURSE_ID,
        difficulty=5,
        weight_percent=Decimal("40"),
        estimated_effort_minutes=300,
        due_at=DUE,
    )

    features = task_features(task, DUE - timedelta(days=6))

    assert features == pytest.approx((5.0, 40.0, math.log(300), 3.0))


def test_lead_days_are_capped():
    task = EffortTask(
        task_id=UUID(int=9),
        course_id=COURSE_ID,
        difficulty=1,
        weight_percent=Decimal("5"),
        estimated_effort_minutes=60,
        due_at=DUE,
    )

    assert task_features(task, DUE - timedelta(days=200))[3] == MAX_LEAD_DAYS
    assert task_features(task, DUE + timedelta(days=1))[3] == 0.0
