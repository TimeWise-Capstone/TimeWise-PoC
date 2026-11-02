
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class AcademicTask:
    """Schedulable academic work owned by the FA2 domain."""

    id: UUID
    course_id: UUID
    title: str
    due_at: datetime
    weight_percent: Decimal
    estimated_effort_minutes: int
    remaining_effort_minutes: int
    difficulty: int
    source_assessment_id: UUID | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("Task ID must be a UUID")

        if not isinstance(self.course_id, UUID):
            raise ValueError("Course ID must be a UUID")

        if (
            self.source_assessment_id is not None
            and not isinstance(self.source_assessment_id, UUID)
        ):
            raise ValueError("Source assessment ID must be a UUID")

        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("Task title cannot be empty")

        object.__setattr__(self, "title", self.title.strip())

        if (
            not isinstance(self.due_at, datetime)
            or self.due_at.tzinfo is None
            or self.due_at.utcoffset() is None
        ):
            raise ValueError("Task deadline must include a timezone")

        if (
            not isinstance(self.weight_percent, Decimal)
            or not self.weight_percent.is_finite()
            or not Decimal("0") <= self.weight_percent <= Decimal("100")
        ):
            raise ValueError("Task weight must be between 0 and 100")

        if (
            type(self.estimated_effort_minutes) is not int
            or self.estimated_effort_minutes <= 0
        ):
            raise ValueError(
                "Estimated effort must be a positive integer"
            )

        if (
            type(self.remaining_effort_minutes) is not int
            or self.remaining_effort_minutes < 0
        ):
            raise ValueError(
                "Remaining effort must be a non-negative integer"
            )

        if type(self.difficulty) is not int or not 1 <= self.difficulty <= 5:
            raise ValueError("Difficulty must be an integer from 1 to 5")

    @property
    def is_complete(self) -> bool:
        """True when no estimated work remains."""
        return self.remaining_effort_minutes == 0

    def with_remaining_effort(self, minutes: int) -> AcademicTask:
        """Return a new task with an updated remaining-effort estimate."""
        return replace(self, remaining_effort_minutes=minutes)
