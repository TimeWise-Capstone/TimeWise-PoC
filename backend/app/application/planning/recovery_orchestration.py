"""Assemble student-scoped evidence for read-only FA2 recovery proposals."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol
from uuid import UUID

from app.application.planning.recovery_evidence import (
    RecoveryEvidenceError,
    RecoveryGenerationEvidence,
    parse_recovery_generation_snapshot,
)
from app.application.planning.recovery_workflow import (
    RecoveryProposal,
    RecoveryProposalStatus,
    generate_recovery_proposal,
)
from app.application.ports.scheduling_inputs_repository import (
    SchedulingSnapshot,
)
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.study_session_report import StudySessionReport


MINUTE = timedelta(minutes=1)


class HistoricalRevision(Protocol):
    revision_id: UUID
    revision_number: int
    plan: StudyPlan
    result_snapshot: dict | None


class HistoricalRevisionReader(Protocol):
    def get_current_plan_id_for_student(
        self,
        student_id: UUID,
    ) -> UUID | None:
        ...

    def get_for_student(
        self,
        student_id: UUID,
        revision_id: UUID,
    ) -> HistoricalRevision | None:
        ...

    def get_latest_for_plan(
        self,
        student_id: UUID,
        plan_id: UUID,
    ) -> HistoricalRevision | None:
        ...


class SessionReportReader(Protocol):
    def list_for_revision(
        self,
        student_id: UUID,
        revision_id: UUID,
    ) -> tuple[StudySessionReport, ...]:
        ...


class SchedulingInputsReader(Protocol):
    def load_for_student(
        self,
        student_id: UUID,
    ) -> SchedulingSnapshot:
        ...


@dataclass(frozen=True, slots=True)
class CollectedRecoveryEvidence:
    """Validated inputs used for one recovery workflow execution.

    This is an internal, non-persisted evidence projection.
    The caller must collect it within the shared student transaction.
    It is not an acceptance token or a freshness guarantee.
    """

    student_id: UUID
    current_plan_id: UUID
    source_revision_id: UUID
    source_revision_number: int
    source_plan: StudyPlan
    generation: RecoveryGenerationEvidence
    current_inputs: SchedulingSnapshot
    reports: tuple[StudySessionReport, ...]
    evaluated_at: datetime
    max_block_minutes: int
    scheduling_not_before: datetime | None = None


@dataclass(frozen=True, slots=True)
class RecoveryPreview:
    """Result of assembling evidence without persisting a new plan."""

    source_revision_id: UUID
    source_plan_id: UUID
    source_revision_number: int
    status: RecoveryProposalStatus
    proposal: RecoveryProposal | None = None
    review_reasons: tuple[str, ...] = ()
    evidence: CollectedRecoveryEvidence | None = None

    @property
    def can_propose_blocks(self) -> bool:
        return (
            self.proposal is not None
            and self.status in (
                RecoveryProposalStatus.READY,
                RecoveryProposalStatus.PARTIAL,
            )
        )


class ReadOnlyRecoveryOrchestrationService:
    """Use immutable history, persisted reports, and current inputs.

    The injected repositories are read-only collaborators. No plan,
    academic task, session report, or revision is saved by this service.

    The caller controls the database session and consistency boundary.
    Proposal acceptance is a separate operation requiring freshness
    verification before any write.
    """

    def __init__(
        self,
        revision_reader: HistoricalRevisionReader,
        reports_reader: SessionReportReader,
        inputs_reader: SchedulingInputsReader,
    ) -> None:
        self._revisions = revision_reader
        self._reports = reports_reader
        self._inputs = inputs_reader

    @staticmethod
    def _needs_review(
        historical: HistoricalRevision,
        reason: str,
    ) -> RecoveryPreview:
        return RecoveryPreview(
            source_revision_id=historical.revision_id,
            source_plan_id=historical.plan.id,
            source_revision_number=historical.revision_number,
            status=RecoveryProposalStatus.NEEDS_REVIEW,
            review_reasons=(reason,),
        )

    @staticmethod
    def _reports_match_revision(
        *,
        student_id: UUID,
        plan: StudyPlan,
        reports: Iterable[StudySessionReport],
    ) -> bool:
        """Reject records inconsistent with archived block evidence."""

        blocks = {
            block.id: block
            for block in plan.blocks
        }

        seen = set()

        for report in reports:
            if not isinstance(report, StudySessionReport):
                return False

            if (
                report.student_id != student_id
                or report.plan_id != plan.id
                or report.block_id in seen
            ):
                return False

            block = blocks.get(report.block_id)

            if block is None:
                return False

            minutes, remainder = divmod(block.duration, MINUTE)

            if remainder or minutes != report.planned_minutes:
                return False

            seen.add(report.block_id)

        return True

    def preview_for_student(
        self,
        *,
        student_id: UUID,
        revision_id: UUID,
        proposal_id: UUID,
        evaluated_at: datetime,
        max_block_minutes: int = 60,
        scheduling_not_before: datetime | None = None,
    ) -> RecoveryPreview | None:
        """Preview recovery for one authenticated student's plan revision.

        None indicates that the requested historical revision is not
        accessible to that student. Review-required results must not be
        interpreted as approved schedules.
        """

        if not isinstance(student_id, UUID):
            raise ValueError("Student ID must be a UUID.")

        if not isinstance(revision_id, UUID):
            raise ValueError("Revision ID must be a UUID.")

        if not isinstance(proposal_id, UUID):
            raise ValueError("Proposal ID must be a UUID.")

        if (
            not isinstance(evaluated_at, datetime)
            or evaluated_at.tzinfo is None
            or evaluated_at.utcoffset() is None
        ):
            raise ValueError("Recovery evaluation time must be timezone-aware.")

        if type(max_block_minutes) is not int or max_block_minutes <= 0:
            raise ValueError("Maximum block duration must be positive.")

        historical = self._revisions.get_for_student(
            student_id,
            revision_id,
        )

        if historical is None:
            return None

        if proposal_id == historical.plan.id:
            raise ValueError(
                "Recovery proposal ID must differ from source plan ID."
            )

        # Do not generate a recovery schedule from a superseded plan.
        latest = self._revisions.get_latest_for_plan(
            student_id,
            historical.plan.id,
        )

        if latest is None:
            return self._needs_review(
                historical,
                "latest_plan_revision_unavailable",
            )

        if latest.revision_id != historical.revision_id:
            return self._needs_review(
                historical,
                "source_plan_revision_is_outdated",
            )

        # Latest within one plan is not necessarily the student's
        # current applicable plan across all saved plans.
        current_plan_id = self._revisions.get_current_plan_id_for_student(
            student_id,
        )

        if current_plan_id is None:
            return self._needs_review(
                historical,
                "current_saved_plan_unavailable",
            )

        if current_plan_id != historical.plan.id:
            return self._needs_review(
                historical,
                "source_plan_is_not_current",
            )

        # Original allocations must come from THIS revision's snapshot.
        try:
            evidence = parse_recovery_generation_snapshot(
                plan=historical.plan,
                snapshot=historical.result_snapshot,
            )
        except RecoveryEvidenceError:
            return self._needs_review(
                historical,
                "historical_generation_evidence_invalid",
            )

        if (
            evaluated_at.astimezone(timezone.utc)
            < evidence.evaluated_at
        ):
            return self._needs_review(
                historical,
                "recovery_precedes_original_plan_generation",
            )

        # Current task data is separate from historical scheduling data.
        current = self._inputs.load_for_student(student_id)

        task_ids = tuple(task.id for task in current.tasks)
        historical_task_ids = {
            allocation.task_id
            for allocation in evidence.allocations
        }

        # Completed records outside this generation do not
        # represent outstanding scheduling work. Historical tasks
        # remain relevant even if their stored effort is now zero.
        relevant_task_ids = {
            task.id
            for task in current.tasks
            if task.id in historical_task_ids or not task.is_complete
        }

        if (
            len(task_ids) != len(set(task_ids))
            or relevant_task_ids != historical_task_ids
        ):
            return self._needs_review(
                historical,
                "current_tasks_differ_from_historical_generation",
            )

        # Reports are retrieved ONLY for the selected historical revision.
        reports = self._reports.list_for_revision(
            student_id,
            revision_id,
        )

        if not self._reports_match_revision(
            student_id=student_id,
            plan=historical.plan,
            reports=reports,
        ):
            return self._needs_review(
                historical,
                "session_reports_incompatible_with_revision",
            )

        collected = CollectedRecoveryEvidence(
            student_id=student_id,
            current_plan_id=current_plan_id,
            source_revision_id=historical.revision_id,
            source_revision_number=historical.revision_number,
            source_plan=historical.plan,
            generation=evidence,
            current_inputs=SchedulingSnapshot(
                tasks=tuple(current.tasks),
                availability=tuple(current.availability),
                commitments=tuple(current.commitments),
            ),
            reports=tuple(reports),
            evaluated_at=evaluated_at,
            max_block_minutes=max_block_minutes,
            scheduling_not_before=scheduling_not_before,
        )

        # Generate from the exact collected evidence that future
        # freshness verification will fingerprint and reconstruct.
        proposal = generate_recovery_proposal(
            student_id=collected.student_id,
            source_plan=collected.source_plan,
            proposal_id=proposal_id,
            tasks=collected.current_inputs.tasks,
            reports=collected.reports,
            generation_allocations=collected.generation.allocations,
            availability=collected.current_inputs.availability,
            commitments=collected.current_inputs.commitments,
            evaluated_at=collected.evaluated_at,
            max_block_minutes=collected.max_block_minutes,
            scheduling_not_before=collected.scheduling_not_before,
        )

        return RecoveryPreview(
            source_revision_id=historical.revision_id,
            source_plan_id=historical.plan.id,
            source_revision_number=historical.revision_number,
            status=proposal.status,
            proposal=proposal,
            review_reasons=proposal.review_reasons,
            evidence=collected,
        )
