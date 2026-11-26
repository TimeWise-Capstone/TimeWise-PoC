"""Student-scoped reading of immutable FA2 plan revisions."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.time_interval import TimeInterval
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionBlockRecord,
    StudyPlanRevisionRecord,
)


@dataclass(frozen=True, slots=True)
class HistoricalStudyPlanRevision:
    """An archived plan and its original generation evidence."""

    revision_id: UUID
    revision_number: int
    plan: StudyPlan
    result_snapshot: dict | None
    generated_at: datetime | None


class SqlAlchemyStudyPlanRevisionReader:
    """Reconstruct original revisions without modifying persisted plans."""

    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _utc(value: datetime) -> datetime:
        """Restore UTC for SQLite timestamps without timezone metadata."""
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def get_for_student(
        self,
        student_id: UUID,
        revision_id: UUID,
    ) -> HistoricalStudyPlanRevision | None:
        """Read one revision owned by the authenticated student."""

        revision = self._session.scalar(
            select(StudyPlanRevisionRecord)
            .join(
                StudyPlanRecord,
                StudyPlanRevisionRecord.plan_id == StudyPlanRecord.id,
            )
            .where(
                StudyPlanRevisionRecord.id == revision_id,
                StudyPlanRevisionRecord.student_id == student_id,
                StudyPlanRecord.student_id == student_id,
            )
        )

        if revision is None:
            return None

        archived_blocks = tuple(
            self._session.scalars(
                select(StudyPlanRevisionBlockRecord)
                .where(
                    StudyPlanRevisionBlockRecord.revision_id
                    == revision_id
                )
                .order_by(
                    StudyPlanRevisionBlockRecord.start_at,
                    StudyPlanRevisionBlockRecord.block_id,
                )
            ).all()
        )

        if any(
            block.student_id != student_id
            for block in archived_blocks
        ):
            raise RuntimeError(
                "Historical revision contains an incorrectly owned block."
            )

        task_ids = {block.task_id for block in archived_blocks}

        if task_ids:
            owned_tasks = set(
                self._session.scalars(
                    select(AcademicTaskRecord.id)
                    .join(
                        CourseRecord,
                        AcademicTaskRecord.course_id
                        == CourseRecord.id,
                    )
                    .where(
                        AcademicTaskRecord.id.in_(task_ids),
                        AcademicTaskRecord.student_id == student_id,
                        CourseRecord.student_id == student_id,
                    )
                ).all()
            )

            if owned_tasks != task_ids:
                raise RuntimeError(
                    "Historical revision references an inaccessible task."
                )

        snapshot = revision.result_snapshot

        if snapshot is not None and not isinstance(snapshot, dict):
            raise RuntimeError(
                "Historical generation snapshot is not a JSON object."
            )

        blocks = tuple(
            StudyBlock(
                id=record.block_id,
                student_id=record.student_id,
                task_id=record.task_id,
                interval=TimeInterval(
                    self._utc(record.start_at),
                    self._utc(record.end_at),
                ),
            )
            for record in archived_blocks
        )

        return HistoricalStudyPlanRevision(
            revision_id=revision.id,
            revision_number=revision.revision_number,
            plan=StudyPlan(
                id=revision.plan_id,
                student_id=student_id,
                blocks=blocks,
            ),
            result_snapshot=deepcopy(snapshot),
            generated_at=(
                None
                if revision.generated_at is None
                else self._utc(revision.generated_at)
            ),
        )

    def get_latest_for_plan(
        self,
        student_id: UUID,
        plan_id: UUID,
    ) -> HistoricalStudyPlanRevision | None:
        """Resolve the highest revision number for a student-owned plan."""

        revision_id = self._session.scalar(
            select(StudyPlanRevisionRecord.id)
            .join(
                StudyPlanRecord,
                StudyPlanRevisionRecord.plan_id == StudyPlanRecord.id,
            )
            .where(
                StudyPlanRevisionRecord.plan_id == plan_id,
                StudyPlanRevisionRecord.student_id == student_id,
                StudyPlanRecord.student_id == student_id,
            )
            .order_by(
                StudyPlanRevisionRecord.revision_number.desc()
            )
            .limit(1)
        )

        if revision_id is None:
            return None

        return self.get_for_student(student_id, revision_id)

    def get_current_plan_id_for_student(
        self,
        student_id: UUID,
    ) -> UUID | None:
        """Resolve the same current plan as saved-plan retrieval.

        Use the caller's consistency boundary. Legacy plans without
        generation timestamps are not eligible for current selection.
        """

        return self._session.scalar(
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
