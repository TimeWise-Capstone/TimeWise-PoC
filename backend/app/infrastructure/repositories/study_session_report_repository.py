"""Student-scoped persistence for reports against historical FA2 blocks."""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.domain.planning.study_session_report import (
    StudySessionOutcome,
    StudySessionReport,
)
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionBlockRecord,
    StudyPlanRevisionRecord,
)
from app.infrastructure.models.study_session_report import (
    StudySessionReportRecord,
)


class SqlAlchemyStudySessionReportRepository:
    """Persist session reports within a caller-managed transaction.

    Reports reference immutable historical blocks, not mutable current
    plan blocks. This repository does not commit or regenerate plans.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _planned_minutes(
        block: StudyPlanRevisionBlockRecord,
    ) -> int:
        """Derive the exact duration from the archived block interval."""
        seconds = (block.end_at - block.start_at).total_seconds()

        if seconds <= 0 or seconds % 60 != 0:
            raise ValueError(
                "Historical block must have a positive whole-minute duration."
            )

        return int(seconds // 60)

    @staticmethod
    def _stored_utc(value: datetime) -> datetime:
        """SQLite may return naive timestamps stored as UTC."""
        if value.tzinfo is None or value.utcoffset() is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def _owned_block(
        self,
        student_id: UUID,
        revision_id: UUID,
        block_id: UUID,
        *,
        lock: bool = False,
    ):
        statement = (
            select(
                StudyPlanRevisionBlockRecord,
                StudyPlanRevisionRecord.plan_id,
            )
            .join(
                StudyPlanRevisionRecord,
                StudyPlanRevisionBlockRecord.revision_id
                == StudyPlanRevisionRecord.id,
            )
            .join(
                StudyPlanRecord,
                StudyPlanRevisionRecord.plan_id == StudyPlanRecord.id,
            )
            .join(
                AcademicTaskRecord,
                StudyPlanRevisionBlockRecord.task_id
                == AcademicTaskRecord.id,
            )
            .join(
                CourseRecord,
                AcademicTaskRecord.course_id == CourseRecord.id,
            )
            .where(
                StudyPlanRevisionBlockRecord.revision_id == revision_id,
                StudyPlanRevisionBlockRecord.block_id == block_id,
                StudyPlanRevisionBlockRecord.student_id == student_id,
                StudyPlanRevisionRecord.student_id == student_id,
                StudyPlanRecord.student_id == student_id,
                AcademicTaskRecord.student_id == student_id,
                CourseRecord.student_id == student_id,
            )
        )

        if lock:
            # PostgreSQL serializes competing reports for this exact
            # historical block. SQLite ignores FOR UPDATE in unit tests.
            statement = statement.with_for_update(
                of=StudyPlanRevisionBlockRecord
            )

        return self._session.execute(statement).one_or_none()


    def _retained_lineage(self, revision):
        """Read explicit recovery lineage; ordinary revisions are independent."""
        snapshot = revision.result_snapshot

        if not isinstance(snapshot, dict):
            return None

        if "recovery_acceptance" not in snapshot:
            return None

        lineage = snapshot["recovery_acceptance"]

        if not isinstance(lineage, dict):
            raise RuntimeError("Invalid recovery lineage.")

        retained = lineage.get("retained_block_ids")
        parent = lineage.get("source_revision_id")

        try:
            if not isinstance(retained, list):
                raise ValueError()

            if any(type(value) is not str for value in retained):
                raise ValueError()

            identifiers = tuple(UUID(value) for value in retained)
            parent_id = UUID(parent)

            if len(identifiers) != len(set(identifiers)):
                raise ValueError()

        except (ValueError, TypeError, AttributeError):
            raise RuntimeError("Invalid recovery lineage.") from None

        return parent_id, identifiers

    def _canonical_block(
        self,
        student_id: UUID,
        revision_id: UUID,
        block_id: UUID,
        *,
        lock: bool = False,
    ):
        """Follow retained-session links to their original archived block.

        Only explicit recovery links establish shared identity.
        Equal UUIDs in independent ordinary generations do not.
        """

        owned = self._owned_block(
            student_id, revision_id, block_id, lock=lock
        )

        if owned is None:
            return None

        block, plan_id = owned

        while True:
            revision = self._session.get(
                StudyPlanRevisionRecord,
                block.revision_id,
            )

            if (
                revision is None
                or revision.student_id != student_id
                or revision.plan_id != plan_id
            ):
                raise RuntimeError("Invalid recovery revision ownership.")

            lineage = self._retained_lineage(revision)

            if lineage is None:
                break

            parent_id, retained = lineage

            if block_id not in retained:
                break

            parent = self._session.get(
                StudyPlanRevisionRecord,
                parent_id,
            )

            if (
                parent is None
                or parent.student_id != student_id
                or parent.plan_id != plan_id
                or parent.revision_number
                    != revision.revision_number - 1
            ):
                raise RuntimeError("Invalid recovery lineage parent.")

            previous = self._owned_block(
                student_id, parent_id, block_id
            )

            if previous is None:
                raise RuntimeError("Retained historical block missing.")

            previous_block, previous_plan_id = previous

            if (
                previous_plan_id != plan_id
                or previous_block.task_id != block.task_id
                or previous_block.student_id != block.student_id
                or self._stored_utc(previous_block.start_at)
                    != self._stored_utc(block.start_at)
                or self._stored_utc(previous_block.end_at)
                    != self._stored_utc(block.end_at)
            ):
                raise RuntimeError("Retained historical block changed.")

            # A retained alias must not have an independent report.
            # Existing ambiguous data must fail closed.
            if self._session.get(
                StudySessionReportRecord,
                (block.revision_id, block_id),
            ) is not None:
                raise RuntimeError("Duplicate retained-session report.")

            block = previous_block

        if lock and block.revision_id != revision_id:
            return self._owned_block(
                student_id,
                block.revision_id,
                block_id,
                lock=True,
            )

        return block, plan_id

    def _as_domain(
        self,
        record: StudySessionReportRecord,
        student_id: UUID,
        plan_id: UUID,
        block: StudyPlanRevisionBlockRecord,
    ) -> StudySessionReport:
        planned_minutes = self._planned_minutes(block)

        if record.planned_minutes != planned_minutes:
            raise RuntimeError(
                "Stored report duration differs from the historical block."
            )

        return StudySessionReport(
            student_id=student_id,
            plan_id=plan_id,
            block_id=record.block_id,
            outcome=StudySessionOutcome(record.outcome),
            planned_minutes=planned_minutes,
            completed_minutes=record.completed_minutes,
            reported_at=self._stored_utc(record.reported_at),
        )

    def save_for_student(
        self,
        student_id: UUID,
        *,
        revision_id: UUID,
        block_id: UUID,
        outcome: StudySessionOutcome,
        completed_minutes: int,
        reported_at: datetime,
    ) -> StudySessionReport:
        """Insert once, allow exact retries, reject conflicting reports.

        The caller owns transaction commit/rollback. Planned minutes
        come only from the original historical block.
        """

        owned = self._canonical_block(
            student_id,
            revision_id,
            block_id,
            lock=True,
        )

        if owned is None:
            raise ValueError(
                "Historical study block not found for student."
            )

        block, plan_id = owned
        revision_id = block.revision_id
        planned_minutes = self._planned_minutes(block)

        # Validate outcome, minutes, IDs and timezone using the
        # existing immutable FA2 domain model.
        candidate = StudySessionReport(
            student_id=student_id,
            plan_id=plan_id,
            block_id=block_id,
            outcome=outcome,
            planned_minutes=planned_minutes,
            completed_minutes=completed_minutes,
            reported_at=reported_at,
        )

        normalized_time = candidate.reported_at.astimezone(
            timezone.utc
        )

        existing = self._session.get(
            StudySessionReportRecord,
            (revision_id, block_id),
        )

        if existing is not None:
            previous = self._as_domain(
                existing,
                student_id,
                plan_id,
                block,
            )

            if (
                previous.outcome == candidate.outcome
                and previous.completed_minutes
                    == candidate.completed_minutes
                and previous.reported_at == normalized_time
            ):
                # No insert, update or duplicated completed effort.
                return previous

            raise ValueError(
                "Conflicting study-session report already exists."
            )

        # Validate temporal eligibility only for new reports.
        # Existing exact retries retain their original semantics.
        now = datetime.now(timezone.utc)
        block_end = self._stored_utc(block.end_at)

        if now < block_end:
            raise ValueError("Study session has not ended.")

        if normalized_time < block_end:
            raise ValueError(
                "Report timestamp must not precede the study session end."
            )

        if normalized_time > now:
            raise ValueError(
                "Report timestamp must not be in the future."
            )

        record = StudySessionReportRecord(
            revision_id=revision_id,
            block_id=block_id,
            outcome=candidate.outcome.value,
            planned_minutes=planned_minutes,
            completed_minutes=candidate.completed_minutes,
            reported_at=normalized_time,
            recorded_at=now,
        )

        self._session.add(record)
        self._session.flush()

        return self._as_domain(
            record,
            student_id,
            plan_id,
            block,
        )

    def get_for_student(
        self,
        student_id: UUID,
        *,
        revision_id: UUID,
        block_id: UUID,
    ) -> StudySessionReport | None:
        """Return a report only if its historical block is accessible."""

        owned = self._canonical_block(
            student_id,
            revision_id,
            block_id,
        )

        if owned is None:
            return None

        block, plan_id = owned
        revision_id = block.revision_id

        record = self._session.get(
            StudySessionReportRecord,
            (revision_id, block_id),
        )

        if record is None:
            return None

        return self._as_domain(
            record,
            student_id,
            plan_id,
            block,
        )

    def list_for_revision(
        self,
        student_id: UUID,
        revision_id: UUID,
    ) -> tuple[StudySessionReport, ...]:
        """Read reported progress for one student-owned plan revision."""

        statement = (
            select(
                StudySessionReportRecord,
                StudyPlanRevisionBlockRecord,
                StudyPlanRevisionRecord.plan_id,
            )
            .join(
                StudyPlanRevisionBlockRecord,
                and_(
                    StudySessionReportRecord.revision_id
                    == StudyPlanRevisionBlockRecord.revision_id,
                    StudySessionReportRecord.block_id
                    == StudyPlanRevisionBlockRecord.block_id,
                ),
            )
            .join(
                StudyPlanRevisionRecord,
                StudyPlanRevisionBlockRecord.revision_id
                == StudyPlanRevisionRecord.id,
            )
            .join(
                StudyPlanRecord,
                StudyPlanRevisionRecord.plan_id == StudyPlanRecord.id,
            )
            .join(
                AcademicTaskRecord,
                StudyPlanRevisionBlockRecord.task_id
                == AcademicTaskRecord.id,
            )
            .join(
                CourseRecord,
                AcademicTaskRecord.course_id == CourseRecord.id,
            )
            .where(
                StudySessionReportRecord.revision_id == revision_id,
                StudyPlanRevisionBlockRecord.student_id == student_id,
                StudyPlanRevisionRecord.student_id == student_id,
                StudyPlanRecord.student_id == student_id,
                AcademicTaskRecord.student_id == student_id,
                CourseRecord.student_id == student_id,
            )
            .order_by(
                StudySessionReportRecord.reported_at,
                StudySessionReportRecord.block_id,
            )
        )

        rows = self._session.execute(statement).all()

        reports = [
            self._as_domain(
                record,
                student_id,
                plan_id,
                block,
            )
            for record, block, plan_id in rows
        ]

        revision = self._session.get(
            StudyPlanRevisionRecord, revision_id
        )

        if revision is None or revision.student_id != student_id:
            return ()

        lineage = self._retained_lineage(revision)

        if lineage is not None:
            _, retained = lineage

            for block_id in retained:
                owned = self._owned_block(
                    student_id, revision_id, block_id
                )

                if owned is None:
                    raise RuntimeError(
                        "Retained historical block missing."
                    )

                report = self.get_for_student(
                    student_id,
                    revision_id=revision_id,
                    block_id=block_id,
                )

                if report is not None:
                    reports.append(report)

        if len({r.block_id for r in reports}) != len(reports):
            raise RuntimeError("Duplicate session report.")

        return tuple(sorted(
            reports,
            key=lambda r: (r.reported_at, r.block_id.int),
        ))
