
"""SQLAlchemy reader for student-owned FA2 scheduling inputs."""

from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.application.ports.scheduling_inputs_repository import (
    SchedulingSnapshot,
)
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.commitment import Commitment
from app.domain.planning.time_interval import TimeInterval
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.assessment import AssessmentRecord
from app.infrastructure.models.availability import AvailabilityWindowRecord
from app.infrastructure.models.commitment import CommitmentRecord
from app.infrastructure.models.course import CourseRecord


class SqlAlchemySchedulingInputsRepository:
    """Read scheduling inputs without controlling the transaction."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def load_for_student(
        self,
        student_id: UUID,
    ) -> SchedulingSnapshot:
        """Load valid, student-scoped scheduling records."""

        task_statement = (
            select(AcademicTaskRecord)
            .join(
                CourseRecord,
                AcademicTaskRecord.course_id == CourseRecord.id,
            )
            .outerjoin(
                AssessmentRecord,
                AcademicTaskRecord.source_assessment_id
                == AssessmentRecord.id,
            )
            .where(
                AcademicTaskRecord.student_id == student_id,
                CourseRecord.student_id == student_id,
                or_(
                    AcademicTaskRecord.source_assessment_id.is_(None),
                    and_(
                        AssessmentRecord.course_id
                        == AcademicTaskRecord.course_id,
                        AssessmentRecord.confirmed.is_(True),
                    ),
                ),
            )
            .order_by(
                AcademicTaskRecord.due_at,
                AcademicTaskRecord.id,
            )
        )

        availability_statement = (
            select(AvailabilityWindowRecord)
            .where(AvailabilityWindowRecord.student_id == student_id)
            .order_by(
                AvailabilityWindowRecord.start_at,
                AvailabilityWindowRecord.id,
            )
        )

        commitment_statement = (
            select(CommitmentRecord)
            .where(CommitmentRecord.student_id == student_id)
            .order_by(
                CommitmentRecord.start_at,
                CommitmentRecord.id,
            )
        )

        task_records = self._session.scalars(
            task_statement
        ).all()

        availability_records = self._session.scalars(
            availability_statement
        ).all()

        commitment_records = self._session.scalars(
            commitment_statement
        ).all()

        tasks = tuple(
            AcademicTask(
                id=record.id,
                course_id=record.course_id,
                title=record.title,
                due_at=record.due_at,
                weight_percent=record.weight_percent,
                estimated_effort_minutes=record.estimated_effort_minutes,
                remaining_effort_minutes=record.remaining_effort_minutes,
                difficulty=record.difficulty,
                source_assessment_id=record.source_assessment_id,
            )
            for record in task_records
        )

        availability = tuple(
            AvailabilityWindow(
                id=record.id,
                student_id=record.student_id,
                interval=TimeInterval(
                    start_at=record.start_at,
                    end_at=record.end_at,
                ),
            )
            for record in availability_records
        )

        commitments = tuple(
            Commitment(
                id=record.id,
                student_id=record.student_id,
                title=record.title,
                interval=TimeInterval(
                    start_at=record.start_at,
                    end_at=record.end_at,
                ),
                confirmed=record.confirmed,
            )
            for record in commitment_records
        )

        return SchedulingSnapshot(
            tasks=tasks,
            availability=availability,
            commitments=commitments,
        )
