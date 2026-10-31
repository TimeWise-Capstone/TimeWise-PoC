from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Assessment:
    """Structured academic assessment with student-confirmation state."""

    id: UUID
    course_id: UUID
    title: str
    due_at: datetime
    weight_percent: Decimal
    estimated_effort_minutes: int
    difficulty: int
    confirmed: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID) or not isinstance(self.course_id, UUID):
            raise ValueError("Assessment and course IDs must be UUIDs")

        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("Assessment title cannot be empty")

        object.__setattr__(self, "title", self.title.strip())

        if (
            not isinstance(self.due_at, datetime)
            or self.due_at.tzinfo is None
            or self.due_at.utcoffset() is None
        ):
            raise ValueError("Assessment deadline must include a timezone")

        if (
            not isinstance(self.weight_percent, Decimal)
            or not self.weight_percent.is_finite()
            or not Decimal("0") <= self.weight_percent <= Decimal("100")
        ):
            raise ValueError(
                "Assessment weight must be a decimal percentage from 0 to 100"
            )

        if (
            type(self.estimated_effort_minutes) is not int
            or self.estimated_effort_minutes <= 0
        ):
            raise ValueError(
                "Estimated effort must be a positive whole number of minutes"
            )

        if type(self.difficulty) is not int or not 1 <= self.difficulty <= 5:
            raise ValueError("Difficulty must be an integer from 1 to 5")

        if type(self.confirmed) is not bool:
            raise ValueError("Confirmed must be a boolean")

    def confirm(self) -> Assessment:
        """Return a confirmed copy after student review."""
        return replace(self, confirmed=True)