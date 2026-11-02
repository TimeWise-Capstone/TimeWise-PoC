
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.commitment import Commitment
from app.domain.planning.time_interval import TimeInterval


@dataclass(frozen=True, slots=True)
class StudyCapacity:
    """Nonoverlapping, UTC-normalized windows available for study."""

    free_windows: tuple[TimeInterval, ...]

    @property
    def total_duration(self) -> timedelta:
        return sum(
            (window.duration for window in self.free_windows),
            timedelta(),
        )


def _merge(intervals: Iterable[TimeInterval]) -> list[TimeInterval]:
    """Union overlapping or adjacent intervals without double-counting."""

    ordered = sorted(
        (
            TimeInterval(
                interval.start_at.astimezone(timezone.utc),
                interval.end_at.astimezone(timezone.utc),
            )
            for interval in intervals
        ),
        key=lambda interval: interval.start_at,
    )

    merged: list[TimeInterval] = []

    for interval in ordered:
        if merged and interval.start_at <= merged[-1].end_at:
            prior = merged[-1]
            merged[-1] = TimeInterval(
                prior.start_at,
                max(prior.end_at, interval.end_at),
            )
        else:
            merged.append(interval)

    return merged


def calculate_study_capacity(
    *,
    student_id: UUID,
    availability: Iterable[AvailabilityWindow],
    commitments: Iterable[Commitment],
) -> StudyCapacity:
    """Subtract confirmed commitments from student availability.

    Inputs must be retrieved for the authenticated student.
    Ownership checks provide defense in depth, not authentication.
    """

    if not isinstance(student_id, UUID):
        raise ValueError("Student ID must be a UUID")

    windows = tuple(availability)
    obligations = tuple(commitments)

    if any(window.student_id != student_id for window in windows):
        raise ValueError("Availability belongs to another student")

    if any(item.student_id != student_id for item in obligations):
        raise ValueError("Commitment belongs to another student")

    available = _merge(window.interval for window in windows)
    blocked = _merge(
        item.interval for item in obligations if item.confirmed
    )

    free: list[TimeInterval] = []

    for window in available:
        cursor = window.start_at

        for obstacle in blocked:
            if obstacle.end_at <= cursor:
                continue

            if obstacle.start_at >= window.end_at:
                break

            if obstacle.start_at > cursor:
                free.append(
                    TimeInterval(
                        cursor,
                        min(obstacle.start_at, window.end_at),
                    )
                )

            cursor = max(
                cursor,
                min(obstacle.end_at, window.end_at),
            )

            if cursor >= window.end_at:
                break

        if cursor < window.end_at:
            free.append(TimeInterval(cursor, window.end_at))

    return StudyCapacity(free_windows=tuple(free))
