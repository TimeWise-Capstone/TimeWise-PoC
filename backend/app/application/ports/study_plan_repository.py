
"""Application contract for persistent FA2 study plans."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.domain.planning.study_plan import StudyPlan


@dataclass(frozen=True, slots=True)
class SavedStudyPlan:
    """A student-owned plan with its original generation metadata."""

    plan: StudyPlan
    result_snapshot: dict | None
    last_generated_at: datetime | None


class StudyPlanRepository(Protocol):
    """Access student-owned study plans without exposing SQLAlchemy."""

    def get_for_student(
        self,
        student_id: UUID,
        plan_id: UUID,
    ) -> StudyPlan | None:
        """Return the student's plan, or None if inaccessible."""
        ...

    def get_saved_for_student(
        self,
        student_id: UUID,
        plan_id: UUID,
    ) -> SavedStudyPlan | None:
        """Return the saved plan and explanations for this student."""
        ...

    def get_latest_saved_for_student(
        self,
        student_id: UUID,
    ) -> SavedStudyPlan | None:
        """Return the latest timestamped generation for this student."""
        ...

    def save_for_student(
        self,
        student_id: UUID,
        plan: StudyPlan,
        *,
        result_snapshot: dict | None = None,
    ) -> None:
        """Create or replace a student's complete study plan."""
        ...
