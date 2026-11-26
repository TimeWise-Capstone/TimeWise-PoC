
from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timezone
from uuid import UUID

import pytest

from app.domain.planning.study_session_report import (
    StudySessionOutcome,
    StudySessionReport,
)


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
PLAN = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
BLOCK = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
REPORTED_AT = datetime(2026, 11, 23, 13, tzinfo=timezone.utc)


def report(**changes: object) -> StudySessionReport:
    values = dict(
        student_id=STUDENT,
        plan_id=PLAN,
        block_id=BLOCK,
        outcome=StudySessionOutcome.COMPLETED,
        planned_minutes=60,
        completed_minutes=60,
        reported_at=REPORTED_AT,
    )
    values.update(changes)
    return StudySessionReport(**values)


def test_completed_session_has_no_unfinished_minutes() -> None:
    item = report()

    assert item.outcome is StudySessionOutcome.COMPLETED
    assert item.unfinished_minutes == 0
    assert item.block_id == BLOCK


def test_missed_session_retains_all_unfinished_minutes() -> None:
    item = report(
        outcome=StudySessionOutcome.MISSED,
        completed_minutes=0,
    )

    assert item.unfinished_minutes == 60


def test_partial_session_retains_only_unfinished_minutes() -> None:
    item = report(
        outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
        completed_minutes=25,
    )

    assert item.unfinished_minutes == 35


@pytest.mark.parametrize(
    "field",
    ["student_id", "plan_id", "block_id"],
)
def test_rejects_invalid_ids(field: str) -> None:
    with pytest.raises(ValueError, match="UUID"):
        report(**{field: "not-a-uuid"})


@pytest.mark.parametrize("invalid", ["completed", None, 123])
def test_rejects_invalid_outcome_types(invalid: object) -> None:
    with pytest.raises(ValueError, match="Outcome"):
        report(outcome=invalid)


@pytest.mark.parametrize("invalid", [0, -1, True, 30.5])
def test_rejects_invalid_planned_minutes(invalid: object) -> None:
    with pytest.raises(ValueError, match="Planned minutes"):
        report(planned_minutes=invalid)


@pytest.mark.parametrize("invalid", [-1, 61, True, 1.5])
def test_rejects_invalid_completed_minutes(invalid: object) -> None:
    with pytest.raises(ValueError, match="Completed minutes"):
        report(completed_minutes=invalid)


def test_completed_outcome_requires_full_completion() -> None:
    with pytest.raises(ValueError, match="Completed sessions"):
        report(completed_minutes=59)


def test_missed_outcome_requires_zero_completion() -> None:
    with pytest.raises(ValueError, match="Missed sessions"):
        report(
            outcome=StudySessionOutcome.MISSED,
            completed_minutes=1,
        )


@pytest.mark.parametrize("minutes", [0, 60])
def test_partial_outcome_requires_strict_partial_progress(
    minutes: int,
) -> None:
    with pytest.raises(ValueError, match="Partial sessions"):
        report(
            outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
            completed_minutes=minutes,
        )


@pytest.mark.parametrize(
    "invalid",
    [None, datetime(2026, 11, 23, 13)],
)
def test_report_time_requires_timezone(invalid: object) -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        report(reported_at=invalid)


def test_report_is_immutable() -> None:
    item = report()

    with pytest.raises(FrozenInstanceError):
        item.completed_minutes = 30

    changed = replace(
        item,
        outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
        completed_minutes=30,
    )

    assert item.completed_minutes == 60
    assert changed.unfinished_minutes == 30
