"""FA1 course removal rules."""

from uuid import UUID

from app.application.intake.assessment_service import CourseNotFound
from app.application.ports.assessment_repository import AssessmentRepository
from app.application.ports.course_repository import CourseRepository


class CourseHasPlanningData(ValueError):
    """The course is already part of the study plan and cannot be removed."""


class CourseService:
    """Coordinates FA1 course removal."""

    def __init__(
        self,
        courses: CourseRepository,
        assessments: AssessmentRepository,
    ) -> None:
        self._courses = courses
        self._assessments = assessments

    def remove_course(
        self,
        student_id: UUID,
        course_id: UUID,
    ) -> int:
        """Remove a course and its draft assessments.

        Returns how many draft assessments were removed.
        """
        if self._courses.get_for_student(student_id, course_id) is None:
            raise CourseNotFound("Course not found")

        assessments = tuple(
            self._assessments.list_for_course(student_id, course_id)
        )

        # confirmed assessments were already handed to FA2 as tasks
        if any(a.confirmed for a in assessments) or self._courses.has_planning_tasks(
            student_id, course_id
        ):
            raise CourseHasPlanningData("Course is used by the study plan")

        for assessment in assessments:
            self._assessments.delete_for_student(student_id, assessment.id)

        self._courses.delete_for_student(student_id, course_id)

        return len(assessments)