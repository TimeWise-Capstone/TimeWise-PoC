
from __future__ import annotations

from dataclasses import dataclass, replace
from uuid import UUID

from app.domain.planning.time_interval import TimeInterval


@dataclass(frozen=True, slots=True)
class Commitment:
    """A student obligation that may restrict study capacity."""

    id: UUID
    student_id: UUID
    title: str
    interval: TimeInterval
    confirmed: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("Commitment ID must be a UUID")

        if not isinstance(self.student_id, UUID):
            raise ValueError("Student ID must be a UUID")

        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("Commitment title cannot be empty")

        object.__setattr__(self, "title", self.title.strip())

        if not isinstance(self.interval, TimeInterval):
            raise ValueError("Commitment requires a valid TimeInterval")

        if type(self.confirmed) is not bool:
            raise ValueError("Confirmed must be a boolean")

    def confirm(self) -> Commitment:
        """Return a confirmed copy of this commitment."""
        return replace(self, confirmed=True)
