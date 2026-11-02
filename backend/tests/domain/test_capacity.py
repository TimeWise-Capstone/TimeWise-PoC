
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest

from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.capacity import calculate_study_capacity
from app.domain.planning.commitment import Commitment
from app.domain.planning.time_interval import TimeInterval


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
OTHER = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")


def interval(start: int, end: int) -> TimeInterval:
    return TimeInterval(
        datetime(2026, 11, 4, start, tzinfo=timezone.utc),
        datetime(2026, 11, 4, end, tzinfo=timezone.utc),
    )


def windows(pairs, student_id=STUDENT):
    return [
        AvailabilityWindow(uuid4(), student_id, interval(a, b))
        for a, b in pairs
    ]


def commitments(blocks, student_id=STUDENT):
    return [
        Commitment(
            uuid4(), student_id, "Class",
            interval(a, b), confirmed
        )
        for a, b, confirmed in blocks
    ]


@pytest.mark.parametrize(
    "available, blocked, expected",
    [
        ([(9, 15)], [(11, 13, True)], [(9, 11), (13, 15)]),
        (
            [(9, 15)],
            [(10, 12, True), (11, 13, True)],
            [(9, 10), (13, 15)],
        ),
        ([(9, 12), (11, 15)], [], [(9, 15)]),
        ([(9, 12), (12, 15)], [], [(9, 15)]),
        ([(9, 15)], [(11, 13, False)], [(9, 15)]),
        ([(9, 12)], [(12, 15, True)], [(9, 12)]),
        ([(9, 12)], [(7, 14, True)], []),
        (
            [(9, 10), (12, 15)],
            [(9, 13, True)],
            [(13, 15)],
        ),
        ([], [], []),
        (
            [(9, 15)],
            [(9, 11, True), (11, 15, True)],
            [],
        ),
        (
            [(9, 12), (9, 12)],
            [(10, 11, True), (10, 11, True)],
            [(9, 10), (11, 12)],
        ),
    ],
)
def test_capacity_handles_intervals(
    available, blocked, expected
) -> None:
    result = calculate_study_capacity(
        student_id=STUDENT,
        availability=windows(available),
        commitments=commitments(blocked),
    )

    assert result.free_windows == tuple(
        interval(a, b) for a, b in expected
    )

    assert result.total_duration == sum(
        (interval(a, b).duration for a, b in expected),
        timedelta(),
    )


def test_rejects_other_students_availability() -> None:
    with pytest.raises(ValueError, match="another student"):
        calculate_study_capacity(
            student_id=STUDENT,
            availability=windows([(9, 12)], OTHER),
            commitments=[],
        )


def test_rejects_other_students_commitment() -> None:
    with pytest.raises(ValueError, match="another student"):
        calculate_study_capacity(
            student_id=STUDENT,
            availability=windows([(9, 12)]),
            commitments=commitments([(10, 11, True)], OTHER),
        )


def test_intervals_with_different_offsets_use_same_instant() -> None:
    eastern = timezone(timedelta(hours=-5))

    available = AvailabilityWindow(
        uuid4(),
        STUDENT,
        TimeInterval(
            datetime(2026, 11, 4, 9, tzinfo=eastern),
            datetime(2026, 11, 4, 12, tzinfo=eastern),
        ),
    )

    blocked = Commitment(
        uuid4(), STUDENT, "Class", interval(15, 16), True
    )

    result = calculate_study_capacity(
        student_id=STUDENT,
        availability=[available],
        commitments=[blocked],
    )

    assert result.free_windows == (
        interval(14, 15),
        interval(16, 17),
    )
    assert result.total_duration == timedelta(hours=2)
