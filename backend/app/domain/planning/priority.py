
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID


class PriorityFactor(str, Enum):
    DEADLINE = "deadline"
    WEIGHT = "weight"
    REMAINING_EFFORT = "remaining_effort"
    DIFFICULTY = "difficulty"
    CAPACITY = "capacity"


@dataclass(frozen=True, slots=True)
class PriorityContext:
    """Scheduling context for evaluating an academic task."""

    evaluated_at: datetime
    available_minutes_before_deadline: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.evaluated_at, datetime)
            or self.evaluated_at.tzinfo is None
            or self.evaluated_at.utcoffset() is None
        ):
            raise ValueError(
                "Priority evaluation time must be timezone-aware"
            )

        if (
            type(self.available_minutes_before_deadline) is not int
            or self.available_minutes_before_deadline < 0
        ):
            raise ValueError(
                "Available capacity must be a non-negative integer"
            )


@dataclass(frozen=True, slots=True)
class FactorContribution:
    """One auditable contribution to a priority score."""

    factor: PriorityFactor
    points: Decimal
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.factor, PriorityFactor):
            raise ValueError("Invalid priority factor")

        if (
            not isinstance(self.points, Decimal)
            or not self.points.is_finite()
            or self.points < 0
        ):
            raise ValueError(
                "Factor points must be a finite, non-negative Decimal"
            )

        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("Factor explanation cannot be empty")

        object.__setattr__(self, "reason", self.reason.strip())


@dataclass(frozen=True, slots=True)
class PriorityExplanation:
    """Explainable priority result for one academic task."""

    task_id: UUID
    context: PriorityContext
    contributions: tuple[FactorContribution, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.task_id, UUID):
            raise ValueError("Task ID must be a UUID")

        if not isinstance(self.context, PriorityContext):
            raise ValueError("Priority context is required")

        if (
            not isinstance(self.contributions, tuple)
            or not self.contributions
            or not all(
                isinstance(item, FactorContribution)
                for item in self.contributions
            )
        ):
            raise ValueError("Valid factor contributions are required")

        factors = [item.factor for item in self.contributions]

        if len(factors) != len(set(factors)):
            raise ValueError("Duplicate priority factors are not allowed")

    @property
    def total_score(self) -> Decimal:
        """Return the sum of all recorded factor contributions."""
        return sum(
            (item.points for item in self.contributions),
            Decimal("0"),
        )
