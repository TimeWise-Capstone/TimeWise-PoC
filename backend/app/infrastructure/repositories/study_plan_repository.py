
"""SQLAlchemy persistence for student-owned FA2 study plans."""

import json
from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from app.application.ports.study_plan_repository import SavedStudyPlan
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.time_interval import TimeInterval
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.assessment import AssessmentRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.study_block import StudyBlockRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionBlockRecord,
    StudyPlanRevisionRecord,
)

from app.infrastructure.repositories.study_plan_revision_reader import (
    SqlAlchemyStudyPlanRevisionReader,
)
from app.infrastructure.repositories.study_session_report_repository import (
    SqlAlchemyStudySessionReportRepository,
)


class RecoveryProgressPending(ValueError):
    """Current recovered sessions have progress requiring reconciliation."""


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

    def get_saved_for_student(
        self,
        student_id: UUID,
        plan_id: UUID,
    ) -> SavedStudyPlan | None:
        """Reconstruct a student's saved plan and generation snapshot."""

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

        return SavedStudyPlan(
            plan=StudyPlan(
                id=plan_record.id,
                student_id=plan_record.student_id,
                blocks=blocks,
            ),
            result_snapshot=plan_record.result_snapshot,
            last_generated_at=plan_record.last_generated_at,
        )

    def get_for_student(
        self,
        student_id: UUID,
        plan_id: UUID,
    ) -> StudyPlan | None:
        """Preserve the M7 block-only retrieval contract."""
        saved = self.get_saved_for_student(student_id, plan_id)
        return None if saved is None else saved.plan

    def get_latest_saved_for_student(
        self,
        student_id: UUID,
    ) -> SavedStudyPlan | None:
        """Find the student's most recently generated M8.3 plan.

        Legacy plans without generation timestamps are not considered
        because their chronological order cannot be established.
        """
        latest_id = self._session.scalar(
            select(StudyPlanRecord.id)
            .where(
                StudyPlanRecord.student_id == student_id,
                StudyPlanRecord.last_generated_at.is_not(None),
            )
            .order_by(
                StudyPlanRecord.last_generated_at.desc(),
                StudyPlanRecord.id.asc(),
            )
            .limit(1)
        )
        if latest_id is None:
            return None
        return self.get_saved_for_student(student_id, latest_id)


    def _guard_recovery_progress(self, student_id: UUID) -> None:
        """Do not supersede a recovered plan with pending confirmed progress.

        Existing ordinary generation behavior is unchanged for plans
        that have never been recovered. Accepted progress is already
        reflected in persisted task effort.

        Historical revisions and acceptance receipts remain immutable.
        """

        current = self._session.scalar(
            select(StudyPlanRecord)
            .where(
                StudyPlanRecord.student_id == student_id,
                StudyPlanRecord.last_generated_at.is_not(None),
            )
            .order_by(
                StudyPlanRecord.last_generated_at.desc(),
                StudyPlanRecord.id.asc(),
            )
            .limit(1)
        )

        if current is None:
            return

        snapshot = current.result_snapshot

        if (
            not isinstance(snapshot, dict)
            or "recovery_acceptance" not in snapshot
        ):
            return

        latest = SqlAlchemyStudyPlanRevisionReader(
            self._session
        ).get_latest_for_plan(
            student_id, current.id
        )

        if (
            latest is None
            or latest.result_snapshot != snapshot
        ):
            raise RuntimeError(
                "Current recovery revision is inconsistent."
            )

        reports = SqlAlchemyStudySessionReportRepository(
            self._session
        ).list_for_revision(
            student_id, latest.revision_id
        )

        if any(report.completed_minutes > 0 for report in reports):
            raise RecoveryProgressPending(
                "Reconcile reported recovery progress before regenerating."
            )

    def save_for_student(
        self,
        student_id: UUID,
        plan: StudyPlan,
        *,
        result_snapshot: dict | None = None,
    ) -> None:
        """Create or atomically replace a student's complete plan."""

        if result_snapshot is not None:
            if not isinstance(result_snapshot, dict):
                raise TypeError("Result snapshot must be a dictionary.")

            try:
                json.dumps(result_snapshot, allow_nan=False)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    "Result snapshot must contain valid JSON data."
                ) from exc

        generated_at = (
            datetime.now(timezone.utc)
            if result_snapshot is not None
            else None
        )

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

        # Recovery acceptance has already reconciled its progress
        # inside the same student transaction. Ordinary generation
        # must not discard confirmed progress on the current recovery.
        if (
            result_snapshot is None
            or "recovery_acceptance" not in result_snapshot
        ):
            self._guard_recovery_progress(student_id)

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


        # M9: Determine the next historical revision before modifying
        # the current plan. Existing plans must have been backfilled.
        previous_number = self._session.scalar(
            select(
                func.max(StudyPlanRevisionRecord.revision_number)
            ).where(
                StudyPlanRevisionRecord.plan_id == plan.id,
                StudyPlanRevisionRecord.student_id == student_id,
            )
        )

        if existing is not None and previous_number is None:
            raise RuntimeError(
                "Existing study plan has no historical revision; "
                "verify the M9 database migration and backfill."
            )


        if existing is None:
            self._session.add(
                StudyPlanRecord(
                    id=plan.id,
                    student_id=student_id,
                    result_snapshot=result_snapshot,
                    last_generated_at=generated_at,
                )
            )
            self._session.flush()
        else:
            existing.result_snapshot = result_snapshot
            existing.last_generated_at = generated_at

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


        # M9: Append the newly saved plan to immutable history.
        # The caller's transaction covers both current and historical
        # records. The planning API holds a student-level row lock.
        revision_id = uuid4()

        self._session.add(
            StudyPlanRevisionRecord(
                id=revision_id,
                plan_id=plan.id,
                student_id=student_id,
                revision_number=(previous_number or 0) + 1,
                result_snapshot=result_snapshot,
                generated_at=generated_at,
                recorded_at=datetime.now(timezone.utc),
            )
        )

        # Ensure the revision exists before adding its child blocks.
        self._session.flush()

        self._session.add_all(
            StudyPlanRevisionBlockRecord(
                revision_id=revision_id,
                block_id=block.id,
                student_id=student_id,
                task_id=block.task_id,
                start_at=block.interval.start_at,
                end_at=block.interval.end_at,
            )
            for block in plan.blocks
        )


        # The caller, not this repository, commits the transaction.
        self._session.flush()
