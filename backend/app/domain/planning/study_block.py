
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from app.domain.planning.time_interval import TimeInterval


@dataclass(frozen=True, slots=True)
class StudyBlock:
    """A scheduled period dedicated to one academic task."""

    id: UUID
    student_id: UUID
    task_id: UUID
    interval: TimeInterval

    def __post_init__(self) -> None:
        for name, value in (
            ("Block ID", self.id),
            ("Student ID", self.student_id),
            ("Task ID", self.task_id),
        ):
            if not isinstance(value, UUID):
                raise ValueError(f"{name} must be a UUID")

        if not isinstance(self.interval, TimeInterval):
            raise ValueError("Study block requires a valid TimeInterval")

    @property
    def duration(self) -> timedelta:
        """Elapsed time reserved for this academic task."""
        return self.interval.duration
