
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid5

from app.domain.planning.capacity import StudyCapacity
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.task_ranking import RankedTask
from app.domain.planning.time_interval import TimeInterval


UTC = timezone.utc
MINUTE = timedelta(minutes=1)


@dataclass(frozen=True, slots=True)
class TaskAllocation:
    task_id: UUID
    allocated_minutes: int
    unallocated_minutes: int

    @property
    def fully_allocated(self) -> bool:
        return self.unallocated_minutes == 0


@dataclass(frozen=True, slots=True)
class AllocationResult:
    plan: StudyPlan
    task_allocations: tuple[TaskAllocation, ...]


def allocate_study_blocks(
    ranked_tasks: Iterable[RankedTask],
    *,
    student_id: UUID,
    plan_id: UUID,
    capacity: StudyCapacity,
    evaluated_at: datetime,
    max_block_minutes: int = 60,
) -> AllocationResult:
    """Allocate shared free time to tasks in priority order."""

    if not isinstance(student_id, UUID):
        raise ValueError("Student ID must be a UUID")

    if not isinstance(plan_id, UUID):
        raise ValueError("Plan ID must be a UUID")

    if not isinstance(capacity, StudyCapacity):
        raise TypeError("Expected a StudyCapacity")

    if (
        not isinstance(evaluated_at, datetime)
        or evaluated_at.tzinfo is None
        or evaluated_at.utcoffset() is None
    ):
        raise ValueError("Evaluation time must be timezone-aware")

    if type(max_block_minutes) is not int or max_block_minutes <= 0:
        raise ValueError("max_block_minutes must be positive")

    now = evaluated_at.astimezone(UTC)
    ranked = tuple(ranked_tasks)

    if not all(isinstance(item, RankedTask) for item in ranked):
        raise TypeError("Expected RankedTask entries")

    task_ids = [item.task.id for item in ranked]

    if len(task_ids) != len(set(task_ids)):
        raise ValueError("Duplicate academic task IDs")

    for position, item in enumerate(ranked, start=1):
        if item.rank != position:
            raise ValueError("Ranked tasks must have consecutive ranks")

        if item.task.is_complete:
            raise ValueError("Completed tasks cannot be allocated")

        if item.explanation.task_id != item.task.id:
            raise ValueError("Priority explanation task ID mismatch")

        scored_at = item.explanation.context.evaluated_at.astimezone(UTC)

        if scored_at != now:
            raise ValueError("Priority evaluation instant mismatch")

    windows = sorted(
        (
            [
                max(window.start_at.astimezone(UTC), now),
                window.end_at.astimezone(UTC),
            ]
            for window in capacity.free_windows
            if window.end_at.astimezone(UTC) > now
        ),
        key=lambda window: window[0],
    )

    for previous, current in zip(windows, windows[1:]):
        if previous[1] > current[0]:
            raise ValueError("Overlapping free windows are not allowed")

    blocks: list[StudyBlock] = []
    allocations: list[TaskAllocation] = []

    for ranked_task in ranked:
        task = ranked_task.task
        remaining = task.remaining_effort_minutes
        deadline = task.due_at.astimezone(UTC)

        for window in windows:
            if remaining == 0:
                break

            cursor, window_end = window
            usable_end = min(window_end, deadline)

            while remaining > 0 and cursor < usable_end:
                whole_minutes = (usable_end - cursor) // MINUTE

                minutes = min(
                    remaining,
                    max_block_minutes,
                    whole_minutes,
                )

                if minutes == 0:
                    break

                block_end = cursor + timedelta(minutes=minutes)

                block_id = uuid5(
                    plan_id,
                    f"{task.id}:{cursor.isoformat()}:{block_end.isoformat()}",
                )

                blocks.append(
                    StudyBlock(
                        id=block_id,
                        student_id=student_id,
                        task_id=task.id,
                        interval=TimeInterval(cursor, block_end),
                    )
                )

                cursor = block_end
                remaining -= minutes

            # Reserve this time so later tasks cannot reuse it.
            window[0] = cursor

        allocations.append(
            TaskAllocation(
                task_id=task.id,
                allocated_minutes=task.remaining_effort_minutes - remaining,
                unallocated_minutes=remaining,
            )
        )

    return AllocationResult(
        plan=StudyPlan(
            id=plan_id,
            student_id=student_id,
            blocks=tuple(blocks),
        ),
        task_allocations=tuple(allocations),
    )
