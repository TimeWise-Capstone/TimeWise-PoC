
from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta, timezone

from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.capacity import StudyCapacity
from app.domain.planning.priority import PriorityContext
from app.domain.planning.task_ranking import RankedTask, rank_tasks
from app.domain.planning.time_interval import TimeInterval


def _available_minutes(
    *,
    evaluated_at: datetime,
    due_at: datetime,
    windows: tuple[TimeInterval, ...],
) -> int:
    """Count usable whole minutes between evaluation and deadline."""

    start = evaluated_at.astimezone(timezone.utc)
    deadline = due_at.astimezone(timezone.utc)

    if deadline <= start:
        return 0

    duration = timedelta()

    for window in windows:
        window_start = window.start_at.astimezone(timezone.utc)
        window_end = window.end_at.astimezone(timezone.utc)

        overlap_start = max(start, window_start)
        overlap_end = min(deadline, window_end)

        if overlap_end > overlap_start:
            duration += overlap_end - overlap_start

    return duration // timedelta(minutes=1)


def prioritize_tasks(
    tasks: Iterable[AcademicTask],
    *,
    capacity: StudyCapacity,
    evaluated_at: datetime,
) -> tuple[RankedTask, ...]:
    """Rank tasks using actual free windows before each deadline."""

    if not isinstance(capacity, StudyCapacity):
        raise TypeError("Expected a StudyCapacity")

    if (
        not isinstance(evaluated_at, datetime)
        or evaluated_at.tzinfo is None
        or evaluated_at.utcoffset() is None
    ):
        raise ValueError("Evaluation time must be timezone-aware")

    task_list = tuple(tasks)

    if not all(isinstance(task, AcademicTask) for task in task_list):
        raise TypeError("All tasks must be AcademicTask instances")

    windows = tuple(
        sorted(
            capacity.free_windows,
            key=lambda window: window.start_at.astimezone(
                timezone.utc
            ),
        )
    )

    # Avoid inflating capacity if an improperly constructed
    # StudyCapacity contains overlapping free windows.
    for previous, current in zip(windows, windows[1:]):
        if previous.overlaps(current):
            raise ValueError(
                "Study capacity contains overlapping free windows"
            )

    contexts = {
        task.id: PriorityContext(
            evaluated_at=evaluated_at,
            available_minutes_before_deadline=_available_minutes(
                evaluated_at=evaluated_at,
                due_at=task.due_at,
                windows=windows,
            ),
        )
        for task in task_list
        if not task.is_complete
    }

    return rank_tasks(task_list, contexts)
