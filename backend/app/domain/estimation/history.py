"""Turn one student's reported study sessions into per-task samples."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from app.domain.estimation.effort import EffortSample
from app.domain.planning.study_session_report import StudySessionOutcome


DAY = timedelta(days=1)


@dataclass(frozen=True, slots=True)
class SessionHistoryRow:
    """One reported session joined to its block and task."""

    task_id: UUID
    course_id: UUID
    difficulty: int
    weight_percent: Decimal
    estimated_effort_minutes: int
    due_at: datetime
    outcome: StudySessionOutcome
    planned_minutes: int
    completed_minutes: int
    start_at: datetime


def build_samples(rows: Iterable[SessionHistoryRow]) -> tuple[EffortSample, ...]:
    """One sample per task, ordered by task ID.

    Missed sessions are skipped: a skipped block says the student didn't
    study, not how long the task takes. A task with only missed sessions
    gives no sample.
    """

    by_task: dict[UUID, list[SessionHistoryRow]] = defaultdict(list)

    for row in rows:
        if row.outcome is not StudySessionOutcome.MISSED:
            by_task[row.task_id].append(row)

    samples = []

    for task_id in sorted(by_task, key=lambda item: item.int):
        task_rows = by_task[task_id]
        first = task_rows[0]
        planned = sum(row.planned_minutes for row in task_rows)
        completed = sum(row.completed_minutes for row in task_rows)

        # Planned-minute weighted, so a long session counts for more.
        lead_days = sum(
            max(0.0, (row.due_at - row.start_at) / DAY) * row.planned_minutes
            for row in task_rows
        ) / planned

        samples.append(
            EffortSample(
                task_id=task_id,
                course_id=first.course_id,
                difficulty=first.difficulty,
                weight_percent=first.weight_percent,
                estimated_effort_minutes=first.estimated_effort_minutes,
                planned_minutes=planned,
                completed_minutes=completed,
                lead_days=lead_days,
            )
        )

    return tuple(samples)
