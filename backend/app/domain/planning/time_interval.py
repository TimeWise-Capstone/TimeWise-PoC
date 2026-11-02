
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass(frozen=True, slots=True)
class TimeInterval:
    """A timezone-aware, half-open interval [start_at, end_at)."""

    start_at: datetime
    end_at: datetime

    def __post_init__(self) -> None:
        for name, value in (
            ("start_at", self.start_at),
            ("end_at", self.end_at),
        ):
            if (
                not isinstance(value, datetime)
                or value.tzinfo is None
                or value.utcoffset() is None
            ):
                raise ValueError(f"{name} must be timezone-aware")

        if self._utc(self.end_at) <= self._utc(self.start_at):
            raise ValueError("Interval end must be after start")

    @staticmethod
    def _utc(value: datetime) -> datetime:
        return value.astimezone(timezone.utc)

    @property
    def duration(self) -> timedelta:
        """Return elapsed time, including across timezone changes."""
        return self._utc(self.end_at) - self._utc(self.start_at)

    def overlaps(self, other: TimeInterval) -> bool:
        """True only when intervals share positive elapsed time."""
        return (
            self._utc(self.start_at) < self._utc(other.end_at)
            and self._utc(other.start_at) < self._utc(self.end_at)
        )
