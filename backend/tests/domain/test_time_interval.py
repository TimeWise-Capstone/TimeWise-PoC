
from datetime import datetime, timedelta, timezone

import pytest

from app.domain.planning.time_interval import TimeInterval


UTC = timezone.utc


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, 4, hour, minute, tzinfo=UTC)


def test_interval_duration() -> None:
    interval = TimeInterval(at(9), at(10, 30))

    assert interval.duration == timedelta(minutes=90)


@pytest.mark.parametrize(
    "start_at,end_at",
    [
        (datetime(2026, 11, 4, 9), at(10)),
        (at(9), datetime(2026, 11, 4, 10)),
    ],
)
def test_naive_times_are_rejected(start_at, end_at) -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        TimeInterval(start_at, end_at)


@pytest.mark.parametrize(
    "end_at",
    [at(9), at(8)],
)
def test_nonpositive_intervals_are_rejected(end_at) -> None:
    with pytest.raises(ValueError, match="after start"):
        TimeInterval(at(9), end_at)


def test_overlapping_intervals() -> None:
    availability = TimeInterval(at(9), at(12))
    commitment = TimeInterval(at(10), at(11))

    assert availability.overlaps(commitment)
    assert commitment.overlaps(availability)


def test_adjacent_intervals_do_not_overlap() -> None:
    first = TimeInterval(at(9), at(10))
    second = TimeInterval(at(10), at(11))

    assert not first.overlaps(second)
    assert not second.overlaps(first)


def test_overlap_across_different_timezones() -> None:
    eastern = timezone(timedelta(hours=-5))

    first = TimeInterval(at(14), at(15))

    second = TimeInterval(
        datetime(2026, 11, 4, 9, 30, tzinfo=eastern),
        datetime(2026, 11, 4, 10, 30, tzinfo=eastern),
    )

    assert first.overlaps(second)
