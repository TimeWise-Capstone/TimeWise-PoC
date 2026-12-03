from dataclasses import replace
from uuid import NAMESPACE_URL, UUID, uuid5

from app.application.ports.assessment_repository import (
    AssessmentRepository,
)
from app.domain.academic.assessment import Assessment


class AssessmentNotFound(LookupError):
    """Assessment does not exist or is inaccessible to the student."""

class CourseNotFound(LookupError):
    """Course does not exist or is not owned by the student"""

class AssessmentAlreadyConfirmed(ValueError):
    """A confirmed assessment can no longer be edited through intake"""

_PLANNING_TASK_NAMESPACE = uuid5(
    NAMESPACE_URL,
    "https://timewise.local/fa1/assessment-planning-task",

)

def planning_task_id_for(assessment_id: UUID) -> UUID:
    """Return the FA2 task id for a confirmed assessment."""

    return uuid5(_PLANNING_TASK_NAMESPACE, str(assessment_id))

class AssessmentService:
    """Coordinates FA1 assessment confirmation and planning access."""

    def __init__(self, repository: AssessmentRepository) -> None:
        self._repository = repository

    def list_for_course(
        self,
        student_id: UUID,
        course_id: UUID,
    ) -> tuple[Assessment, ...]:
        return tuple(self._repository.list_for_course(student_id, course_id))

    def create_assessment(
        self,
        student_id: UUID,
        assessment: Assessment,
    ) -> Assessment:
        draft = replace(assessment, confirmed=False)

        try:
            self._repository.add_for_student(student_id, draft)
        except LookupError as exc:
            raise CourseNotFound("Course not found") from exc

        return draft

    def update_assessment(
        self,
        student_id: UUID,
        assessment: Assessment,
    ) -> Assessment:
        existing = self._repository.get_for_student(student_id, assessment.id)

        if existing is None or existing.course_id != assessment.course_id:
            raise AssessmentNotFound("Assessment not found")

        if existing.confirmed:
            raise AssessmentAlreadyConfirmed("Confirmed assessments cannot be edited")

        updated = replace(assessment, course_id=existing.course_id, confirmed=False)
        self._repository.save_for_student(student_id, updated)

        return updated

    def delete_assessment(
        self,
        student_id: UUID,
        assessment_id: UUID,
    ) -> None:
        existing = self._repository.get_for_student(student_id, assessment_id)

        if existing is None:
            raise AssessmentNotFound("Assessment not found")

        # confirmed ones already have a planning task linked to them
        if existing.confirmed:
            raise AssessmentAlreadyConfirmed("Confirmed assessments cannot be deleted")

        self._repository.delete_for_student(student_id, assessment_id)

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
