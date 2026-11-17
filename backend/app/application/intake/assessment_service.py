
from uuid import UUID

from app.application.ports.assessment_repository import (
    AssessmentRepository,
)
from app.domain.academic.assessment import Assessment


class AssessmentNotFound(LookupError):
    """Assessment does not exist or is inaccessible to the student."""


class AssessmentService:
    """Coordinates FA1 assessment confirmation and planning access."""

    def __init__(self, repository: AssessmentRepository) -> None:
        self._repository = repository

    def confirm_assessment(
        self,
        student_id: UUID,
        assessment_id: UUID,
    ) -> Assessment:
        assessment = self._repository.get_for_student(
            student_id,
            assessment_id,
        )

        if assessment is None:
            raise AssessmentNotFound(
                "Assessment not found"
            )

        if assessment.confirmed:
            return assessment

        confirmed = assessment.confirm()

        self._repository.save_for_student(
            student_id,
            confirmed,
        )

        return confirmed

    def confirmed_for_planning(
        self,
        student_id: UUID,
    ) -> tuple[Assessment, ...]:
        assessments = self._repository.list_for_student(
            student_id
        )

        return tuple(
            assessment
            for assessment in assessments
            if assessment.confirmed
        )
