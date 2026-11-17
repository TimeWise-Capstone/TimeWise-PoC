
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from app.domain.academic.assessment import Assessment


class ConfirmedAssessmentReader(Protocol):
    """Read-only contract through which FA2 obtains FA1 data."""

    def confirmed_for_planning(
        self,
        student_id: UUID,
    ) -> Sequence[Assessment]:
        ...


@dataclass(frozen=True, slots=True)
class PlanningAssessment:
    """Immutable academic input exposed to the FA2 scheduler."""

    id: UUID
    course_id: UUID
    title: str
    due_at: datetime
    weight_percent: Decimal
    estimated_effort_minutes: int
    difficulty: int


class PlanningInputService:
    """Creates a planning snapshot from confirmed academic data."""

    def __init__(self, reader: ConfirmedAssessmentReader) -> None:
        self._reader = reader

    def for_student(
        self,
        student_id: UUID,
    ) -> tuple[PlanningAssessment, ...]:
        assessments = self._reader.confirmed_for_planning(student_id)

        return tuple(
            PlanningAssessment(
                id=assessment.id,
                course_id=assessment.course_id,
                title=assessment.title,
                due_at=assessment.due_at,
                weight_percent=assessment.weight_percent,
                estimated_effort_minutes=assessment.estimated_effort_minutes,
                difficulty=assessment.difficulty,
            )
            for assessment in assessments
            if assessment.confirmed
        )
