
"""Application contract for persistent FA2 study plans."""

from typing import Protocol
from uuid import UUID

from app.domain.planning.study_plan import StudyPlan


class StudyPlanRepository(Protocol):
    """Access student-owned study plans without exposing SQLAlchemy."""

    def get_for_student(
        self,
        student_id: UUID,
        plan_id: UUID,
    ) -> StudyPlan | None:
        """Return the student's plan, or None if inaccessible."""
        ...

    def save_for_student(
        self,
        student_id: UUID,
        plan: StudyPlan,
    ) -> None:
        """Create or replace a student's complete study plan."""
        ...
