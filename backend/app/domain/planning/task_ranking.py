
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import timezone
from uuid import UUID

from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.priority import (
    PriorityContext,
    PriorityExplanation,
)
from app.domain.planning.priority_engine import score_task


@dataclass(frozen=True, slots=True)
class RankedTask:
    """An academic task with its ranking and priority explanation."""

    rank: int
    task: AcademicTask
    explanation: PriorityExplanation
    capacity_shortfall_minutes: int

    @property
    def capacity_sufficient(self) -> bool:
        """Whether capacity is sufficient for this task individually."""
        return self.capacity_shortfall_minutes == 0


def rank_tasks(
    tasks: Iterable[AcademicTask],
    contexts: Mapping[UUID, PriorityContext],
) -> tuple[RankedTask, ...]:
    """Rank incomplete tasks using the deterministic priority policy.

    Tie-breaking:
      1. Higher priority score first.
      2. Earlier deadline first.
      3. Smaller UUID first.

    All active tasks must use the same evaluation instant.
    """

    task_list = tuple(tasks)

    if not all(isinstance(task, AcademicTask) for task in task_list):
        raise TypeError("All tasks must be AcademicTask instances")

    identifiers = [task.id for task in task_list]

    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Duplicate academic task IDs are not allowed")

    active_tasks = [
        task for task in task_list if not task.is_complete
    ]

    if not active_tasks:
        return ()

    scored = []
    common_evaluation_time = None

    for task in active_tasks:
        context = contexts.get(task.id)

        if context is None:
            raise ValueError(
                f"Missing priority context for task {task.id}"
            )

        if not isinstance(context, PriorityContext):
            raise TypeError("Invalid PriorityContext")

        evaluation_time = context.evaluated_at.astimezone(timezone.utc)

        if common_evaluation_time is None:
            common_evaluation_time = evaluation_time
        elif evaluation_time != common_evaluation_time:
            raise ValueError(
                "All tasks must share the same evaluation instant"
            )

        explanation = score_task(task, context)

        shortfall = max(
            0,
            task.remaining_effort_minutes
            - context.available_minutes_before_deadline,
        )

        scored.append((task, explanation, shortfall))

    scored.sort(
        key=lambda entry: (
            -entry[1].total_score,
            entry[0].due_at.astimezone(timezone.utc),
            entry[0].id.int,
        )
    )

    return tuple(
        RankedTask(
            rank=index,
            task=task,
            explanation=explanation,
            capacity_shortfall_minutes=shortfall,
        )
        for index, (task, explanation, shortfall)
        in enumerate(scored, start=1)
    )
