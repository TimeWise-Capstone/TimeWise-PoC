
from dataclasses import dataclass
from uuid import UUID

from app.domain.planning.time_interval import TimeInterval


@dataclass(frozen=True, slots=True)
class AvailabilityWindow:
    """A student-defined period potentially available for studying."""

    id: UUID
    student_id: UUID
    interval: TimeInterval

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("Availability ID must be a UUID")

        if not isinstance(self.student_id, UUID):
            raise ValueError("Student ID must be a UUID")

        if not isinstance(self.interval, TimeInterval):
            raise ValueError("Availability requires a valid TimeInterval")
