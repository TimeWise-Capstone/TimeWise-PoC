"""Read-only course/task context for FA4, scoped to one student."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.course import CourseRecord


class SqlAlchemyStudyContextReader:
    """Reads FA1/FA2 records without changing them."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def course_context(self, student_id: UUID, course_id: UUID) -> str | None:
        record = self._session.scalar(
            select(CourseRecord).where(
                CourseRecord.id == course_id,
                CourseRecord.student_id == student_id,
            )
        )

        return None if record is None else f"{record.code} {record.name}"

    def task_context(self, student_id: UUID, task_id: UUID) -> str | None:
        record = self._session.scalar(
            select(AcademicTaskRecord).where(
                AcademicTaskRecord.id == task_id,
                AcademicTaskRecord.student_id == student_id,
            )
        )

        return None if record is None else record.title
