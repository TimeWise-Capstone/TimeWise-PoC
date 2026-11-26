
"""Immutable FA2 report of what happened during a scheduled study block."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID


class StudySessionOutcome(str, Enum):
    COMPLETED = "completed"
    PARTIALLY_COMPLETED = "partially_completed"
    MISSED = "missed"


@dataclass(frozen=True, slots=True)
class StudySessionReport:
    """Student-reported progress against a specific scheduled block.

    No report means the block remains unreported, not missed.
    The application layer must verify block ownership and derive
    planned_minutes from the original saved block.
    """

    student_id: UUID
    plan_id: UUID
    block_id: UUID
    outcome: StudySessionOutcome
    planned_minutes: int
    completed_minutes: int
    reported_at: datetime

    def __post_init__(self) -> None:
        for label, value in (
            ("Student ID", self.student_id),
            ("Plan ID", self.plan_id),
            ("Block ID", self.block_id),
        ):
            if not isinstance(value, UUID):
                raise ValueError(f"{label} must be a UUID")

        if not isinstance(self.outcome, StudySessionOutcome):
            raise ValueError("Outcome must be a StudySessionOutcome")

        if type(self.planned_minutes) is not int or self.planned_minutes <= 0:
            raise ValueError("Planned minutes must be a positive integer")

        if (
            type(self.completed_minutes) is not int
            or not 0 <= self.completed_minutes <= self.planned_minutes
        ):
            raise ValueError("Completed minutes must be within planned minutes")

        if (
            not isinstance(self.reported_at, datetime)
            or self.reported_at.tzinfo is None
            or self.reported_at.utcoffset() is None
        ):
            raise ValueError("Report time must be timezone-aware")

        if (
            self.outcome is StudySessionOutcome.COMPLETED
            and self.completed_minutes != self.planned_minutes
        ):
            raise ValueError("Completed sessions require all planned minutes")

        if (
            self.outcome is StudySessionOutcome.MISSED
            and self.completed_minutes != 0
        ):
            raise ValueError("Missed sessions must have zero completed minutes")

        if (
            self.outcome is StudySessionOutcome.PARTIALLY_COMPLETED
            and not 0 < self.completed_minutes < self.planned_minutes
        ):
            raise ValueError("Partial sessions require some unfinished minutes")

    @property
    def unfinished_minutes(self) -> int:
        """Minutes not completed during this block (not an extra task)."""
        return self.planned_minutes - self.completed_minutes
