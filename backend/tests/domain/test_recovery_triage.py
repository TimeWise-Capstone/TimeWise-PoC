
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest

from app.domain.planning.recovery_triage import triage_study_plan
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.study_session_report import (
    StudySessionOutcome,
    StudySessionReport,
)
from app.domain.planning.time_interval import TimeInterval


STUDENT = UUID(int=1)
PLAN = UUID(int=2)
NOW = datetime(2026, 11, 24, 12, tzinfo=timezone.utc)


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(
        2026, 11, 24, hour, minute, tzinfo=timezone.utc
    )


def block(identifier: int, start: int, end: int) -> StudyBlock:
    return StudyBlock(
        id=UUID(int=identifier),
        student_id=STUDENT,
        task_id=UUID(int=100),
        interval=TimeInterval(at(start), at(end)),
    )


def plan(*blocks: StudyBlock) -> StudyPlan:
    return StudyPlan(
        id=PLAN,
        student_id=STUDENT,
        blocks=tuple(blocks),
    )


def report(
    item: StudyBlock,
    outcome: StudySessionOutcome = StudySessionOutcome.COMPLETED,
    completed_minutes: int = 60,
    **changes: object,
) -> StudySessionReport:
    values = dict(
        student_id=STUDENT,
        plan_id=PLAN,
        block_id=item.id,
        outcome=outcome,
        planned_minutes=int(
            item.duration / timedelta(minutes=1)
        ),
        completed_minutes=completed_minutes,
        reported_at=at(11, 30),
    )
    values.update(changes)
    return StudySessionReport(**values)


def test_unreported_past_requires_confirmation() -> None:
    old = block(1, 9, 10)
    future = block(2, 13, 14)

    result = triage_study_plan(
        plan=plan(future, old),
        reports=(),
        evaluated_at=NOW,
    )

    assert result.unreported_past_blocks == (old,)
    assert result.future_blocks == (future,)
    assert result.requires_student_confirmation
    assert result.reported_unfinished_minutes == 0


def test_completed_partial_and_missed_outcomes() -> None:
    first = block(1, 8, 9)
    second = block(2, 9, 10)
    third = block(3, 10, 11)

    done = report(first, reported_at=at(9))
    partial = report(
        second,
        StudySessionOutcome.PARTIALLY_COMPLETED,
        25,
    )
    missed = report(
        third,
        StudySessionOutcome.MISSED,
        0,
    )

    result = triage_study_plan(
        plan=plan(third, second, first),
        reports=(missed, done, partial),
        evaluated_at=NOW,
    )

    assert result.completed_reports == (done,)
    assert result.partial_reports == (partial,)
    assert result.missed_reports == (missed,)
    assert result.reported_completed_minutes == 85
    assert result.reported_unfinished_minutes == 95
    assert not result.requires_student_confirmation


def test_active_and_future_blocks_are_untouched() -> None:
    active = block(1, 11, 13)
    future = block(2, 13, 14)

    result = triage_study_plan(
        plan=plan(active, future),
        reports=(),
        evaluated_at=NOW,
    )

    assert result.active_blocks == (active,)
    assert result.future_blocks == (future,)
    assert not result.requires_student_confirmation


def test_exact_end_boundary_becomes_past() -> None:
    old = block(1, 11, 12)

    result = triage_study_plan(
        plan=plan(old),
        reports=(),
        evaluated_at=NOW,
    )

    assert result.unreported_past_blocks == (old,)
    assert result.active_blocks == ()


def test_triage_is_deterministic_and_does_not_mutate_inputs() -> None:
    old = block(1, 9, 10)
    saved = plan(old)
    source_reports = [report(old)]

    first = triage_study_plan(
        plan=saved,
        reports=source_reports,
        evaluated_at=NOW,
    )
    second = triage_study_plan(
        plan=saved,
        reports=source_reports,
        evaluated_at=NOW,
    )

    assert first == second
    assert saved.blocks == (old,)
    assert source_reports == [report(old)]


def test_empty_plan_is_valid() -> None:
    result = triage_study_plan(
        plan=plan(),
        reports=(),
        evaluated_at=NOW,
    )

    assert result.reported_completed_minutes == 0
    assert result.reported_unfinished_minutes == 0


@pytest.mark.parametrize(
    "invalid",
    [None, "2026-11-24", datetime(2026, 11, 24, 12)],
)
def test_invalid_evaluation_time_is_rejected(invalid) -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        triage_study_plan(
            plan=plan(),
            reports=(),
            evaluated_at=invalid,
        )


def test_invalid_plan_is_rejected() -> None:
    with pytest.raises(TypeError, match="StudyPlan"):
        triage_study_plan(
            plan="invalid",
            reports=(),
            evaluated_at=NOW,
        )


def test_invalid_report_entry_is_rejected() -> None:
    with pytest.raises(TypeError, match="StudySessionReport"):
        triage_study_plan(
            plan=plan(),
            reports=("invalid",),
            evaluated_at=NOW,
        )


@pytest.mark.parametrize(
    "field",
    ["student_id", "plan_id"],
)
def test_report_identity_mismatch_is_rejected(field) -> None:
    item = block(1, 9, 10)

    with pytest.raises(ValueError, match="student and plan"):
        triage_study_plan(
            plan=plan(item),
            reports=(
                report(item, **{field: UUID(int=55)}),
            ),
            evaluated_at=NOW,
        )


def test_unknown_block_is_rejected() -> None:
    saved = block(1, 9, 10)
    unknown = block(2, 10, 11)

    with pytest.raises(ValueError, match="unknown block"):
        triage_study_plan(
            plan=plan(saved),
            reports=(report(unknown),),
            evaluated_at=NOW,
        )


def test_duplicate_reports_are_rejected() -> None:
    item = block(1, 9, 10)

    with pytest.raises(ValueError, match="Duplicate"):
        triage_study_plan(
            plan=plan(item),
            reports=(report(item), report(item)),
            evaluated_at=NOW,
        )


def test_planned_duration_mismatch_is_rejected() -> None:
    item = block(1, 9, 10)

    with pytest.raises(ValueError, match="planned minutes"):
        triage_study_plan(
            plan=plan(item),
            reports=(report(item, planned_minutes=80),),
            evaluated_at=NOW,
        )


def test_report_before_block_end_is_rejected() -> None:
    item = block(1, 10, 11)

    with pytest.raises(ValueError, match="before its scheduled end"):
        triage_study_plan(
            plan=plan(item),
            reports=(report(item, reported_at=at(10, 30)),),
            evaluated_at=NOW,
        )


def test_future_report_timestamp_is_rejected() -> None:
    item = block(1, 9, 10)

    with pytest.raises(ValueError, match="exceed evaluation"):
        triage_study_plan(
            plan=plan(item),
            reports=(report(item, reported_at=at(13)),),
            evaluated_at=NOW,
        )


def test_equivalent_timezone_offsets_are_accepted() -> None:
    item = block(1, 9, 10)
    eastern = timezone(timedelta(hours=-5))

    result = triage_study_plan(
        plan=plan(item),
        reports=(
            report(
                item,
                reported_at=at(10).astimezone(eastern),
            ),
        ),
        evaluated_at=NOW.astimezone(eastern),
    )

    assert result.reported_completed_minutes == 60


def test_fractional_block_duration_is_rejected() -> None:
    item = StudyBlock(
        id=UUID(int=1),
        student_id=STUDENT,
        task_id=UUID(int=100),
        interval=TimeInterval(
            at(9),
            at(10) + timedelta(seconds=30),
        ),
    )

    with pytest.raises(ValueError, match="whole minutes"):
        triage_study_plan(
            plan=plan(item),
            reports=(report(item),),
            evaluated_at=NOW,
        )
