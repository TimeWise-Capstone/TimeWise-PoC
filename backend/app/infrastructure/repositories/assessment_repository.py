
"""SQLAlchemy implementation of the FA1 AssessmentRepository port."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.academic.assessment import Assessment
from app.infrastructure.models.assessment import AssessmentRecord
from app.infrastructure.models.course import CourseRecord


class SqlAlchemyAssessmentRepository:
    """Access assessments through their student-owned courses."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _owned_record(
        self,
        student_id: UUID,
        assessment_id: UUID,
    ) -> AssessmentRecord | None:
        statement = (
            select(AssessmentRecord)
            .join(
                CourseRecord,
                AssessmentRecord.course_id == CourseRecord.id,
            )
            .where(
                CourseRecord.student_id == student_id,
                AssessmentRecord.id == assessment_id,
            )
        )
        return self._session.scalar(statement)

    @staticmethod
    def _to_domain(record: AssessmentRecord) -> Assessment:
        return Assessment(
            id=record.id,
            course_id=record.course_id,
            title=record.title,
            due_at=record.due_at,
            weight_percent=record.weight_percent,
            estimated_effort_minutes=record.estimated_effort_minutes,
            difficulty=record.difficulty,
            confirmed=record.confirmed,
        )

    def get_for_student(
        self,
        student_id: UUID,
        assessment_id: UUID,
    ) -> Assessment | None:
        record = self._owned_record(student_id, assessment_id)

        if record is None:
            return None

        return self._to_domain(record)

    def list_for_student(
        self,
        student_id: UUID,
    ) -> tuple[Assessment, ...]:
        statement = (
            select(AssessmentRecord)
            .join(
                CourseRecord,
                AssessmentRecord.course_id == CourseRecord.id,
            )
            .where(CourseRecord.student_id == student_id)
            .order_by(AssessmentRecord.id)
        )

        records = self._session.scalars(statement).all()

        return tuple(self._to_domain(record) for record in records)

    def list_for_course(
        self,
        student_id: UUID,
        course_id: UUID,
    ) -> tuple[Assessment, ...]:
        statement=(
            select(AssessmentRecord)
            .join(
                CourseRecord,
                AssessmentRecord.course_id == CourseRecord.id,
            )
            .where(
                CourseRecord.student_id == student_id,
                AssessmentRecord.course_id == course_id,
            )
            .order_by(AssessmentRecord.due_at,AssessmentRecord.id)
        )

        records = self._session.scalars(statement).all()

        return tuple(self._to_domain(record) for record in records)

    def add_for_student(
        self,
        student_id: UUID,
        assessment: Assessment,
    ) -> None:
        owned_course = self._session.scalar(
            select(CourseRecord.id).where(
                CourseRecord.id == assessment.course_id,
                CourseRecord.student_id == student_id,
            )
        )

        if owned_course is None:
            raise LookupError("Course does not exist or is not owned by the student.")

        if self._session.get(AssessmentRecord, assessment.id) is not None:
            raise ValueError("Assessment ID already exists.")

        self._session.add(
            AssessmentRecord(
                id=assessment.id,
                course_id=assessment.course_id,
                title=assessment.title,
                due_at=assessment.due_at,
                weight_percent=assessment.weight_percent,
                estimated_effort_minutes=assessment.estimated_effort_minutes,
                difficulty=assessment.difficulty,
                confirmed=assessment.confirmed,

            )
        )

        self._session.flush()

    def save_for_student(
        self,
        student_id: UUID,
        assessment: Assessment,
    ) -> None:
        record = self._owned_record(student_id, assessment.id)

        if record is None:
            raise LookupError(
                "Assessment does not exist or is not owned by the student."
            )

        if record.course_id != assessment.course_id:
            raise ValueError(
                "Cannot change an assessment's owning course."
            )

        record.title = assessment.title
        record.due_at = assessment.due_at
        record.weight_percent = assessment.weight_percent
        record.estimated_effort_minutes = (
            assessment.estimated_effort_minutes
        )
        record.difficulty = assessment.difficulty
        record.confirmed = assessment.confirmed

        self._session.flush()

    def delete_for_student(
        self,
        student_id: UUID,
        assessment_id: UUID,
    ) -> None:
        record = self._owned_record(student_id, assessment_id)

        if record is None:
            raise LookupError("Assessment does not exist or is not owned by the student.")

        self._session.delete(record)
        self._session.flush()

    