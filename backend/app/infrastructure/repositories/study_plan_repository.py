
"""SQLAlchemy persistence for student-owned FA2 study plans."""

from uuid import UUID

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.orm import Session

from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.time_interval import TimeInterval
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.assessment import AssessmentRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.study_block import StudyBlockRecord
from app.infrastructure.models.study_plan import StudyPlanRecord


class SqlAlchemyStudyPlanRepository:
    """Store complete plans within a caller-managed transaction."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def _ensure_owned_tasks(
        self,
        student_id: UUID,
        task_ids: set[UUID],
    ) -> None:
        """Reject blocks referencing inaccessible scheduling tasks."""

        if not task_ids:
            return

        statement = (
            select(AcademicTaskRecord.id)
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
                AcademicTaskRecord.id.in_(task_ids),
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
        )

        owned_ids = set(self._session.scalars(statement).all())

        if owned_ids != task_ids:
            raise ValueError(
                "Study plan references an inaccessible academic task."
            )

    def get_for_student(
        self,
        student_id: UUID,
        plan_id: UUID,
    ) -> StudyPlan | None:
        """Reconstruct a student-owned plan and its study blocks."""

        plan_record = self._session.scalar(
            select(StudyPlanRecord).where(
                StudyPlanRecord.id == plan_id,
                StudyPlanRecord.student_id == student_id,
            )
        )

        if plan_record is None:
            return None

        block_records = self._session.scalars(
            select(StudyBlockRecord)
            .where(StudyBlockRecord.plan_id == plan_id)
            .order_by(
                StudyBlockRecord.start_at,
                StudyBlockRecord.id,
            )
        ).all()

        if any(
            block.student_id != student_id
            for block in block_records
        ):
            raise ValueError(
                "Stored study plan contains another student's block."
            )

        self._ensure_owned_tasks(
            student_id,
            {block.task_id for block in block_records},
        )

        blocks = tuple(
            StudyBlock(
                id=record.id,
                student_id=record.student_id,
                task_id=record.task_id,
                interval=TimeInterval(
                    start_at=record.start_at,
                    end_at=record.end_at,
                ),
            )
            for record in block_records
        )

        return StudyPlan(
            id=plan_record.id,
            student_id=plan_record.student_id,
            blocks=blocks,
        )

    def save_for_student(
        self,
        student_id: UUID,
        plan: StudyPlan,
    ) -> None:
        """Create or atomically replace a student's complete plan."""

        if plan.student_id != student_id:
            raise ValueError(
                "Study plan does not belong to the specified student."
            )

        existing = self._session.get(
            StudyPlanRecord,
            plan.id,
        )

        if existing is not None and existing.student_id != student_id:
            raise ValueError(
                "Cannot modify another student's study plan."
            )

        self._ensure_owned_tasks(
            student_id,
            {block.task_id for block in plan.blocks},
        )

        block_ids = {block.id for block in plan.blocks}

        if block_ids:
            conflicting_id = self._session.scalar(
                select(StudyBlockRecord.id).where(
                    StudyBlockRecord.id.in_(block_ids),
                    StudyBlockRecord.plan_id != plan.id,
                )
            )

            if conflicting_id is not None:
                raise ValueError(
                    "Study block ID belongs to another plan."
                )

        if existing is None:
            self._session.add(
                StudyPlanRecord(
                    id=plan.id,
                    student_id=student_id,
                )
            )
            self._session.flush()

        # Replace the complete block collection.
        self._session.execute(
            delete(StudyBlockRecord).where(
                StudyBlockRecord.plan_id == plan.id,
            )
        )

        self._session.add_all(
            StudyBlockRecord(
                id=block.id,
                plan_id=plan.id,
                student_id=student_id,
                task_id=block.task_id,
                start_at=block.interval.start_at,
                end_at=block.interval.end_at,
            )
            for block in plan.blocks
        )

        # The caller, not this repository, commits the transaction.
        self._session.flush()
