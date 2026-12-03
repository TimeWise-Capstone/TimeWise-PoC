
"""Remove preserved study-block reservations from FA2's available capacity.

The caller supplies only blocks that must remain protected, typically
RecoveryTriage.active_blocks and RecoveryTriage.future_blocks. This module
never modifies a saved plan, a block, or a database record.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import timezone
from uuid import UUID

from app.domain.planning.capacity import StudyCapacity
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.time_interval import TimeInterval


UTC = timezone.utc


def _utc_interval(interval: TimeInterval) -> TimeInterval:
    return TimeInterval(
        interval.start_at.astimezone(UTC),
        interval.end_at.astimezone(UTC),
    )


def subtract_protected_blocks(
    *,
    capacity: StudyCapacity,
    student_id: UUID,
    protected_blocks: Iterable[StudyBlock],
) -> StudyCapacity:
    """Return free windows that exclude existing protected study blocks.

    Capacity must already exclude confirmed commitments. This function
    does not decide which blocks are protected, or whether a previously
    approved block now conflicts with changed commitments/availability.
    """
    if not isinstance(capacity, StudyCapacity):
        raise TypeError("Expected a StudyCapacity")

    if not isinstance(student_id, UUID):
        raise ValueError("Student ID must be a UUID")

    if not all(
        isinstance(window, TimeInterval)
        for window in capacity.free_windows
    ):
        raise TypeError("Capacity must contain TimeInterval windows")

    windows = sorted(
        (_utc_interval(window) for window in capacity.free_windows),
        key=lambda item: item.start_at,
    )

    for previous, current in zip(windows, windows[1:]):
        if previous.overlaps(current):
            raise ValueError("Overlapping free windows are not allowed")

    blocks = tuple(protected_blocks)

    if not all(isinstance(block, StudyBlock) for block in blocks):
        raise TypeError("Expected StudyBlock entries")

    if any(block.student_id != student_id for block in blocks):
        raise ValueError(
            "Protected study block belongs to another student"
        )

    identifiers = [block.id for block in blocks]

    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Duplicate protected study block IDs")

    reservations = sorted(
        (_utc_interval(block.interval) for block in blocks),
        key=lambda item: item.start_at,
    )

    for previous, current in zip(
        reservations, reservations[1:]
    ):
        if previous.overlaps(current):
            raise ValueError("Protected study blocks must not overlap")

    result: list[TimeInterval] = []

    for window in windows:
        cursor = window.start_at

        for reserved in reservations:
            if reserved.end_at <= cursor:
                continue

            if reserved.start_at >= window.end_at:
                break

            if reserved.start_at > cursor:
                result.append(
                    TimeInterval(
                        cursor,
                        min(reserved.start_at, window.end_at),
                    )
                )

            cursor = max(
                cursor,
                min(reserved.end_at, window.end_at),
            )

            if cursor >= window.end_at:
                break

        if cursor < window.end_at:
            result.append(
                TimeInterval(cursor, window.end_at)
            )

    return StudyCapacity(free_windows=tuple(result))
