
"""SQLAlchemy persistence for student-owned academic courses."""

from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.domain.academic.course import Course
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.course import CourseRecord


class SqlAlchemyCourseRepository:
    """Manage courses within a caller-managed database transaction."""

    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(record: CourseRecord) -> Course:
        """Convert a database record into a domain course."""
        return Course(
            id=record.id,
            code=record.code,
            name=record.name,
            term=record.term,
        )

    def get_for_student(
        self,
        student_id: UUID,
        course_id: UUID,
    ) -> Course | None:
        """Retrieve only a course owned by the student."""

        statement = select(CourseRecord).where(
            CourseRecord.id == course_id,
            CourseRecord.student_id == student_id,
        )

        record = self._session.scalar(statement)

        if record is None:
            return None

        return self._to_domain(record)

    def list_for_student(
        self,
        student_id: UUID,
    ) -> tuple[Course, ...]:
        """List only the student's courses."""

        statement = (
            select(CourseRecord)
            .where(CourseRecord.student_id == student_id)
            .order_by(CourseRecord.code, CourseRecord.id)
        )

        records = self._session.scalars(statement).all()

        return tuple(
            self._to_domain(record)
            for record in records
        )

    def save_for_student(
        self,
        student_id: UUID,
        course: Course,
    ) -> None:
        """Create or update a student-owned course."""

        record = self._session.get(
            CourseRecord,
            course.id,
        )

        if record is None:
            record = CourseRecord(
                id=course.id,
                student_id=student_id,
                code=course.code,
                name=course.name,
                term=course.term,
            )

            self._session.add(record)

        else:
            if record.student_id != student_id:
                raise ValueError(
                    "Course cannot be saved for this student."
                )

            record.code = course.code
            record.name = course.name
            record.term = course.term

        # Persist changes within the caller's transaction.
        # The repository must not commit independently.
        self._session.flush()
            
    def delete_for_student(
        self,
        student_id: UUID,
        course_id: UUID,
) -> None:
        """Delete only a course owned by the student."""

        record = self._session.scalar(
            select(CourseRecord).where(
                CourseRecord.id == course_id,
                CourseRecord.student_id == student_id,
            )
        )

        if record is None:
            raise LookupError(
                "Course does not exist or is not owned by the student."
            )

        self._session.delete(record)

        # Caller owns the transaction; never commit here.
        self._session.flush()

    def has_planning_tasks(
        self,
        student_id: UUID,
        course_id: UUID,
    ) -> bool:
        """Check whether FA2 already schedules work for this course."""

        statement = select(
            exists().where(
                AcademicTaskRecord.course_id == course_id,
                AcademicTaskRecord.student_id == student_id,
            )
        )

        return bool(self._session.scalar(statement))
