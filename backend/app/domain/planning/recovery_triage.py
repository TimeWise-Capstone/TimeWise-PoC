
"""Pure FA2 classification of scheduled blocks and student-reported outcomes.

This module does not change task effort or generate replacement study blocks.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.study_session_report import (
    StudySessionOutcome,
    StudySessionReport,
)

MINUTE = timedelta(minutes=1)


@dataclass(frozen=True, slots=True)
class RecoveryTriage:
    """Read-only classification of one saved plan."""

    completed_reports: tuple[StudySessionReport, ...]
    partial_reports: tuple[StudySessionReport, ...]
    missed_reports: tuple[StudySessionReport, ...]
    unreported_past_blocks: tuple[StudyBlock, ...]
    active_blocks: tuple[StudyBlock, ...]
    future_blocks: tuple[StudyBlock, ...]

    @property
    def reported_completed_minutes(self) -> int:
        return sum(
            item.completed_minutes
            for item in (
                *self.completed_reports,
                *self.partial_reports,
            )
        )

    @property
    def reported_unfinished_minutes(self) -> int:
        """Unfinished reported minutes, not additional task effort."""
        return sum(
            item.unfinished_minutes
            for item in (
                *self.missed_reports,
                *self.partial_reports,
            )
        )

    @property
    def requires_student_confirmation(self) -> bool:
        return bool(self.unreported_past_blocks)


def triage_study_plan(
    *,
    plan: StudyPlan,
    reports: Iterable[StudySessionReport],
    evaluated_at: datetime,
) -> RecoveryTriage:
    """Classify reported outcomes and untouched current/future blocks.

    The caller must retrieve student-owned plan and report records.
    Never infer a missed session from an unreported past block.
    """

    if not isinstance(plan, StudyPlan):
        raise TypeError("Expected a StudyPlan")

    if (
        not isinstance(evaluated_at, datetime)
        or evaluated_at.tzinfo is None
        or evaluated_at.utcoffset() is None
    ):
        raise ValueError("Evaluation time must be timezone-aware")

    now = evaluated_at.astimezone(timezone.utc)
    blocks_by_id = {block.id: block for block in plan.blocks}

    reports_by_block: dict[UUID, StudySessionReport] = {}

    for report in reports:
        if not isinstance(report, StudySessionReport):
            raise TypeError("Expected StudySessionReport entries")

        if (
            report.student_id != plan.student_id
            or report.plan_id != plan.id
        ):
            raise ValueError(
                "Session report does not belong to this student and plan"
            )

        block = blocks_by_id.get(report.block_id)

        if block is None:
            raise ValueError(
                "Session report references an unknown block"
            )

        if report.block_id in reports_by_block:
            raise ValueError("Duplicate report for study block")

        whole_minutes, remainder = divmod(block.duration, MINUTE)

        if remainder:
            raise ValueError(
                "Study block duration must use whole minutes"
            )

        if report.planned_minutes != whole_minutes:
            raise ValueError(
                "Reported planned minutes differ from saved study block"
            )

        reported_at = report.reported_at.astimezone(timezone.utc)

        if reported_at < block.interval.end_at.astimezone(timezone.utc):
            raise ValueError(
                "Session cannot be reported before its scheduled end"
            )

        if reported_at > now:
            raise ValueError(
                "Report timestamp cannot exceed evaluation time"
            )

        reports_by_block[report.block_id] = report

    completed = []
    partial = []
    missed = []
    unreported_past = []
    active = []
    future = []

    for block in plan.blocks:
        report = reports_by_block.get(block.id)

        if report is not None:
            if report.outcome is StudySessionOutcome.COMPLETED:
                completed.append(report)
            elif report.outcome is StudySessionOutcome.PARTIALLY_COMPLETED:
                partial.append(report)
            else:
                missed.append(report)

        elif block.interval.end_at.astimezone(timezone.utc) <= now:
            unreported_past.append(block)

        elif block.interval.start_at.astimezone(timezone.utc) <= now:
            active.append(block)

        else:
            future.append(block)

    return RecoveryTriage(
        completed_reports=tuple(completed),
        partial_reports=tuple(partial),
        missed_reports=tuple(missed),
        unreported_past_blocks=tuple(unreported_past),
        active_blocks=tuple(active),
        future_blocks=tuple(future),
    )
