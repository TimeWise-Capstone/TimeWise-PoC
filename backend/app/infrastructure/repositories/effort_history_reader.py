"""Read-only effort history for FA4, scoped to one student."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.estimation.effort import EffortTask
from app.domain.estimation.history import SessionHistoryRow
from app.domain.planning.study_session_report import StudySessionOutcome
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionBlockRecord,
)
from app.infrastructure.models.study_session_report import (
    StudySessionReportRecord,
)


def _utc(value: datetime) -> datetime:
    # SQLite returns timestamps without tzinfo; PostgreSQL keeps it.
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)

    return value


class SqlAlchemyEffortHistoryReader:
    """Reads FA2 reports, revision blocks and tasks without changing them."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_task(
        self,
        student_id: UUID,
        task_id: UUID,
    ) -> EffortTask | None:
        record = self._session.scalar(
            select(AcademicTaskRecord).where(
                AcademicTaskRecord.id == task_id,
                AcademicTaskRecord.student_id == student_id,
            )
        )

        if record is None:
            return None

        return EffortTask(
            task_id=record.id,
            course_id=record.course_id,
            difficulty=record.difficulty,
            weight_percent=record.weight_percent,
            estimated_effort_minutes=record.estimated_effort_minutes,
            due_at=_utc(record.due_at),
        )

    def list_session_rows(
        self,
        student_id: UUID,
        exclude_task_id: UUID | None = None,
    ) -> tuple[SessionHistoryRow, ...]:
        report = StudySessionReportRecord
        block = StudyPlanRevisionBlockRecord
        task = AcademicTaskRecord

        # Both the block and the task must belong to the student.
        query = (
            select(
                task.id,
                task.course_id,
                task.difficulty,
                task.weight_percent,
                task.estimated_effort_minutes,
                task.due_at,
                report.outcome,
                report.planned_minutes,
                report.completed_minutes,
                block.start_at,
            )
            .join(
                block,
                (block.revision_id == report.revision_id)
                & (block.block_id == report.block_id),
            )
            .join(task, task.id == block.task_id)
            .where(
                block.student_id == student_id,
                task.student_id == student_id,
            )
            .order_by(task.id, block.start_at)
        )

        if exclude_task_id is not None:
            query = query.where(task.id != exclude_task_id)

        return tuple(
            SessionHistoryRow(
                task_id=row.id,
                course_id=row.course_id,
                difficulty=row.difficulty,
                weight_percent=row.weight_percent,
                estimated_effort_minutes=row.estimated_effort_minutes,
                due_at=_utc(row.due_at),
                outcome=StudySessionOutcome(row.outcome),
                planned_minutes=row.planned_minutes,
                completed_minutes=row.completed_minutes,
                start_at=_utc(row.start_at),
            )
            for row in self._session.execute(query)
        )
