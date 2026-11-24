"""Tests for strict reconstruction of FA2 recovery generation evidence."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.application.planning.recovery_evidence import (
    RecoveryEvidenceError,
    parse_recovery_generation_snapshot,
)
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.time_interval import TimeInterval


def example():
    student_id, plan_id, task_id, block_id = (
        uuid4() for _ in range(4)
    )

    begin = datetime(
        2026, 11, 24, 9, tzinfo=timezone.utc
    )

    plan = StudyPlan(
        id=plan_id,
        student_id=student_id,
        blocks=(
            StudyBlock(
                id=block_id,
                student_id=student_id,
                task_id=task_id,
                interval=TimeInterval(
                    begin,
                    begin + timedelta(minutes=60),
                ),
            ),
        ),
    )

    snapshot = {
        "schema_version": 1,
        "evaluated_at": "2026-11-24T08:00:00+00:00",
        "allocations": [
            {
                "task_id": str(task_id),
                "allocated_minutes": 60,
                "unallocated_minutes": 90,
            },
        ],
        "priorities": [],
    }

    return plan, snapshot, task_id


def parse(plan, snapshot):
    return parse_recovery_generation_snapshot(
        plan=plan,
        snapshot=snapshot,
    )


def test_valid_historical_snapshot_reconstructs_allocations():
    plan, snapshot, task_id = example()

    result = parse(plan, snapshot)

    assert result.evaluated_at == datetime(
        2026, 11, 24, 8, tzinfo=timezone.utc
    )

    assert len(result.allocations) == 1
    assert result.allocations[0].task_id == task_id
    assert result.allocations[0].allocated_minutes == 60
    assert result.allocations[0].unallocated_minutes == 90


def test_decoder_does_not_mutate_snapshot():
    plan, snapshot, _ = example()
    before = deepcopy(snapshot)

    result = parse(plan, snapshot)

    assert result.allocations
    assert snapshot == before


def test_timezone_offset_is_normalized_to_utc():
    plan, snapshot, _ = example()

    snapshot["evaluated_at"] = (
        "2026-11-24T03:00:00-05:00"
    )

    result = parse(plan, snapshot)

    assert result.evaluated_at.hour == 8
    assert result.evaluated_at.utcoffset() == timedelta(0)


@pytest.mark.parametrize(
    "invalid_snapshot",
    [
        None,
        {},
        {"schema_version": 2},
        {"schema_version": True},
        {"schema_version": "1"},
        {"schema_version": 1, "evaluated_at": None},
    ],
)
def test_missing_or_unsupported_evidence_requires_review(
    invalid_snapshot,
):
    plan, _, _ = example()

    with pytest.raises(RecoveryEvidenceError):
        parse(plan, invalid_snapshot)


@pytest.mark.parametrize(
    "timestamp",
    [
        None,
        123,
        "not-a-date",
        "2026-11-24T08:00:00",
    ],
)
def test_invalid_historical_evaluation_time_requires_review(timestamp):
    plan, snapshot, _ = example()
    snapshot["evaluated_at"] = timestamp

    with pytest.raises(RecoveryEvidenceError):
        parse(plan, snapshot)


@pytest.mark.parametrize(
    "entries",
    [
        None,
        {},
        "invalid",
        123,
        [None],
        [{"task_id": "not-a-uuid"}],
    ],
)
def test_invalid_allocation_structure_requires_review(entries):
    plan, snapshot, _ = example()
    snapshot["allocations"] = entries

    with pytest.raises(RecoveryEvidenceError):
        parse(plan, snapshot)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("allocated_minutes", -1),
        ("unallocated_minutes", -1),
        ("allocated_minutes", True),
        ("unallocated_minutes", False),
        ("allocated_minutes", "60"),
        ("unallocated_minutes", 2.5),
        ("allocated_minutes", None),
    ],
)
def test_invalid_minutes_require_review(field, value):
    plan, snapshot, _ = example()
    snapshot["allocations"][0][field] = value

    with pytest.raises(RecoveryEvidenceError):
        parse(plan, snapshot)


def test_duplicate_allocation_requires_review():
    plan, snapshot, _ = example()

    snapshot["allocations"].append(
        dict(snapshot["allocations"][0])
    )

    with pytest.raises(
        RecoveryEvidenceError, match="Duplicate"
    ):
        parse(plan, snapshot)


def test_mismatched_allocated_minutes_require_review():
    plan, snapshot, _ = example()
    snapshot["allocations"][0]["allocated_minutes"] = 45

    with pytest.raises(
        RecoveryEvidenceError, match="differ"
    ):
        parse(plan, snapshot)


def test_archived_task_missing_from_snapshot_requires_review():
    plan, snapshot, _ = example()
    snapshot["allocations"] = []

    with pytest.raises(
        RecoveryEvidenceError, match="absent"
    ):
        parse(plan, snapshot)


def test_unexpected_allocation_fields_require_review():
    plan, snapshot, _ = example()
    snapshot["allocations"][0]["estimated_minutes"] = 150

    with pytest.raises(
        RecoveryEvidenceError, match="structure"
    ):
        parse(plan, snapshot)


def test_invalid_task_identifier_requires_review():
    plan, snapshot, _ = example()
    snapshot["allocations"][0]["task_id"] = "not-a-uuid"

    with pytest.raises(
        RecoveryEvidenceError, match="task ID"
    ):
        parse(plan, snapshot)


def test_unallocated_task_may_have_zero_archived_blocks():
    plan, snapshot, _ = example()
    other_task_id = uuid4()

    snapshot["allocations"].append({
        "task_id": str(other_task_id),
        "allocated_minutes": 0,
        "unallocated_minutes": 120,
    })

    result = parse(plan, snapshot)

    assert len(result.allocations) == 2
    assert result.allocations[1].allocated_minutes == 0
    assert result.allocations[1].unallocated_minutes == 120


def test_empty_plan_with_empty_allocations_is_valid():
    plan, snapshot, _ = example()

    empty_plan = StudyPlan(
        id=plan.id,
        student_id=plan.student_id,
        blocks=(),
    )

    snapshot["allocations"] = []

    result = parse(empty_plan, snapshot)

    assert result.allocations == ()


def test_fractional_minute_block_requires_review():
    plan, snapshot, task_id = example()

    begin = datetime(
        2026, 11, 24, 9, tzinfo=timezone.utc
    )

    invalid_block = StudyBlock(
        id=uuid4(),
        student_id=plan.student_id,
        task_id=task_id,
        interval=TimeInterval(
            begin,
            begin + timedelta(seconds=90),
        ),
    )

    altered_plan = StudyPlan(
        id=plan.id,
        student_id=plan.student_id,
        blocks=(invalid_block,),
    )

    with pytest.raises(
        RecoveryEvidenceError, match="whole minutes"
    ):
        parse(altered_plan, snapshot)