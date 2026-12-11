
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest

from app.domain.planning.capacity import StudyCapacity
from app.domain.planning.recovery_capacity import (
    subtract_protected_blocks,
)
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.time_interval import TimeInterval


STUDENT = UUID(int=1)
OTHER = UUID(int=2)
TASK = UUID(int=3)


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(
        2026, 11, 24, hour, minute, tzinfo=timezone.utc
    )


def interval(start: int, end: int) -> TimeInterval:
    return TimeInterval(at(start), at(end))


def capacity(*windows: tuple[int, int]) -> StudyCapacity:
    return StudyCapacity(
        tuple(interval(*pair) for pair in windows)
    )


def block(
    identifier: int,
    start: int,
    end: int,
    *,
    student_id: UUID = STUDENT,
) -> StudyBlock:
    return StudyBlock(
        UUID(int=identifier),
        student_id,
        TASK,
        interval(start, end),
    )


def free_after(
    base: StudyCapacity,
    *protected: StudyBlock,
) -> StudyCapacity:
    return subtract_protected_blocks(
        capacity=base,
        student_id=STUDENT,
        protected_blocks=protected,
    )


@pytest.mark.parametrize(
    "windows, protected, expected",
    [
        ([(9, 13)], [(1, 10, 11)], [(9, 10), (11, 13)]),
        (
            [(9, 13)],
            [(1, 10, 11), (2, 11, 12)],
            [(9, 10), (12, 13)],
        ),
        ([(9, 13)], [(1, 8, 10)], [(10, 13)]),
        ([(9, 13)], [(1, 12, 14)], [(9, 12)]),
        ([(9, 13)], [(1, 8, 14)], []),
        (
            [(9, 10), (12, 14)],
            [(1, 9, 13)],
            [(13, 14)],
        ),
        ([(9, 12)], [(1, 12, 13)], [(9, 12)]),
        ([(9, 12)], [(1, 7, 8)], [(9, 12)]),
        ([(9, 12)], [], [(9, 12)]),
        ([], [(1, 9, 10)], []),
    ],
)
def test_reservations_subtracted(
    windows, protected, expected
) -> None:
    result = free_after(
        capacity(*windows),
        *(block(*items) for items in protected),
    )

    assert result.free_windows == tuple(
        interval(*pair) for pair in expected
    )

    assert result.total_duration == sum(
        (interval(*pair).duration for pair in expected),
        timedelta(),
    )


def test_protected_block_order_does_not_change_result() -> None:
    original = capacity((9, 15))
    first = block(1, 10, 11)
    second = block(2, 13, 14)

    assert free_after(
        original, second, first
    ) == free_after(original, first, second)


def test_does_not_mutate_source_capacity_or_blocks() -> None:
    original = capacity((9, 13))
    preserved = block(1, 10, 11)

    result = free_after(original, preserved)

    assert original.free_windows == (interval(9, 13),)
    assert preserved.interval == interval(10, 11)
    assert result != original


def test_rejects_foreign_student_block() -> None:
    with pytest.raises(ValueError, match="another student"):
        free_after(
            capacity((9, 12)),
            block(1, 10, 11, student_id=OTHER),
        )


def test_rejects_duplicate_block_ids() -> None:
    with pytest.raises(ValueError, match="Duplicate"):
        free_after(
            capacity((9, 12)),
            block(1, 10, 11),
            block(1, 11, 12),
        )


def test_rejects_overlapping_protected_blocks() -> None:
    with pytest.raises(ValueError, match="must not overlap"):
        free_after(
            capacity((9, 15)),
            block(1, 10, 12),
            block(2, 11, 13),
        )


def test_rejects_overlapping_source_capacity() -> None:
    with pytest.raises(
        ValueError,
        match="Overlapping free windows",
    ):
        free_after(capacity((9, 12), (11, 13)))


def test_rejects_invalid_capacity() -> None:
    with pytest.raises(TypeError, match="StudyCapacity"):
        subtract_protected_blocks(
            capacity="invalid",
            student_id=STUDENT,
            protected_blocks=(),
        )


def test_rejects_invalid_student_id() -> None:
    with pytest.raises(ValueError, match="UUID"):
        subtract_protected_blocks(
            capacity=capacity((9, 12)),
            student_id="invalid",
            protected_blocks=(),
        )


def test_rejects_invalid_block_entry() -> None:
    with pytest.raises(TypeError, match="StudyBlock"):
        subtract_protected_blocks(
            capacity=capacity((9, 12)),
            student_id=STUDENT,
            protected_blocks=("invalid",),
        )


def test_mixed_timezone_offsets_are_normalized() -> None:
    eastern = timezone(timedelta(hours=-5))

    reserved = StudyBlock(
        id=UUID(int=4),
        student_id=STUDENT,
        task_id=TASK,
        interval=TimeInterval(
            at(14).astimezone(eastern),
            at(15).astimezone(eastern),
        ),
    )

    result = free_after(
        capacity((13, 16)),
        reserved,
    )

    assert result.free_windows == (
        interval(13, 14),
        interval(15, 16),
    )


def test_adjacent_capacity_windows_remain_valid() -> None:
    result = free_after(
        capacity((9, 11), (11, 13)),
        block(1, 10, 12),
    )

    assert result.free_windows == (
        interval(9, 10),
        interval(12, 13),
    )


def test_generator_blocks_consumed_once() -> None:
    original = capacity((9, 13))

    blocks = (
        block(i, s, e)
        for i, s, e in [
            (1, 10, 11),
            (2, 12, 13),
        ]
    )

    result = subtract_protected_blocks(
        capacity=original,
        student_id=STUDENT,
        protected_blocks=blocks,
    )

    assert result.free_windows == (
        interval(9, 10),
        interval(11, 12),
    )
