"""FA4 domain models for personalized effort estimation (F-09).

An estimate only ever uses one student's own history. Student A's
study time says nothing about student B's, so nothing here mixes
students.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID


class EstimateSource(str, Enum):
    """Where the suggested minutes came from."""

    STUDENT_ESTIMATE = "student_estimate"
    BASELINE = "baseline"
    PERSONAL_MODEL = "personal_model"


def _check_task_fields(
    difficulty: int,
    weight_percent: Decimal,
    estimated_effort_minutes: int,
) -> None:
    if type(difficulty) is not int or not 1 <= difficulty <= 5:
        raise ValueError("Difficulty must be an integer from 1 to 5")

    if (
        not isinstance(weight_percent, Decimal)
        or not weight_percent.is_finite()
        or not Decimal("0") <= weight_percent <= Decimal("100")
    ):
        raise ValueError("Task weight must be between 0 and 100")

    if (
        type(estimated_effort_minutes) is not int
        or estimated_effort_minutes <= 0
    ):
        raise ValueError("Estimated effort must be a positive integer")


@dataclass(frozen=True, slots=True)
class EffortTask:
    """The task a student wants an effort suggestion for."""

    task_id: UUID
    course_id: UUID
    difficulty: int
    weight_percent: Decimal
    estimated_effort_minutes: int
    due_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.task_id, UUID):
            raise ValueError("Task ID must be a UUID")

        if not isinstance(self.course_id, UUID):
            raise ValueError("Course ID must be a UUID")

        _check_task_fields(
            self.difficulty,
            self.weight_percent,
            self.estimated_effort_minutes,
        )

        if (
            not isinstance(self.due_at, datetime)
            or self.due_at.tzinfo is None
            or self.due_at.utcoffset() is None
        ):
            raise ValueError("Task deadline must include a timezone")


@dataclass(frozen=True, slots=True)
class EffortSample:
    """One past task from the student's own reported study sessions.

    planned_minutes and completed_minutes are totals over the task's
    reported sessions. lead_days is how many days before the deadline
    the student studied, on average.
    """

    task_id: UUID
    course_id: UUID
    difficulty: int
    weight_percent: Decimal
    estimated_effort_minutes: int
    planned_minutes: int
    completed_minutes: int
    lead_days: float

    def __post_init__(self) -> None:
        if not isinstance(self.task_id, UUID):
            raise ValueError("Task ID must be a UUID")

        if not isinstance(self.course_id, UUID):
            raise ValueError("Course ID must be a UUID")

        _check_task_fields(
            self.difficulty,
            self.weight_percent,
            self.estimated_effort_minutes,
        )

        if type(self.planned_minutes) is not int or self.planned_minutes <= 0:
            raise ValueError("Planned minutes must be a positive integer")

        # No upper limit: once FA2 reports can record time over the
        # planned block (TIM-314), ratios above 1 flow straight through.
        if (
            type(self.completed_minutes) is not int
            or self.completed_minutes < 0
        ):
            raise ValueError(
                "Completed minutes must be a non-negative integer"
            )

        if not isinstance(self.lead_days, (int, float)):
            raise ValueError("Lead days must be a number")

    @property
    def ratio(self) -> float:
        """Actual over planned minutes for this task."""

        return self.completed_minutes / self.planned_minutes


@dataclass(frozen=True, slots=True)
class EffortEstimate:
    """A suggestion shown beside the student's estimate, never a silent
    replacement for it."""

    task_id: UUID
    student_estimate_minutes: int
    suggested_minutes: int
    has_enough_history: bool
    source: EstimateSource
    history_size: int
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.task_id, UUID):
            raise ValueError("Task ID must be a UUID")

        for label, value in (
            ("Student estimate", self.student_estimate_minutes),
            ("Suggested minutes", self.suggested_minutes),
        ):
            if type(value) is not int or value <= 0:
                raise ValueError(f"{label} must be a positive integer")

        if not isinstance(self.source, EstimateSource):
            raise ValueError("Source must be an EstimateSource")

        if type(self.history_size) is not int or self.history_size < 0:
            raise ValueError("History size must be a non-negative integer")

        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("Reason cannot be empty")

        if (
            not self.has_enough_history
            and self.source is not EstimateSource.STUDENT_ESTIMATE
        ):
            raise ValueError(
                "Only the student's own estimate is allowed without history"
            )
