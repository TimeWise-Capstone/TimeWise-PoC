
from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from app.domain.academic.assessment import Assessment


class AssessmentRepository(Protocol):
    """Persistence contract for student-scoped academic assessments."""

    def get_for_student(
        self,
        student_id: UUID,
        assessment_id: UUID,
    ) -> Assessment | None:
        ...

    def save_for_student(
        self,
        student_id: UUID,
        assessment: Assessment,
    ) -> None:
        ...

    def list_for_student(
        self,
        student_id: UUID,
    ) -> Sequence[Assessment]:
        ...

    def list_for_course(
            self,
            student_id: UUID,
            course_id: UUID,
    ) -> Sequence[Assessment]:
        ...

    def add_for_student(
            self,
            student_id: UUID,
            assessment: Assessment,
    ) -> None:
        ...

    def delete_for_student(
        self,
        student_id: UUID,
        assessment_id: UUID,
    ) -> None:
        ...

    