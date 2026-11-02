
"""Framework-independent orchestration of the TimeWise planning engine."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.application.planning.prioritize_tasks import prioritize_tasks
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.capacity import calculate_study_capacity
from app.domain.planning.commitment import Commitment
from app.domain.planning.study_allocator import (
    AllocationResult,
    allocate_study_blocks,
)
from app.domain.planning.task_ranking import RankedTask


@dataclass(frozen=True, slots=True)
class PlanningWorkflowResult:
    """Domain results produced by the planning workflow."""

    ranked_tasks: tuple[RankedTask, ...]
    allocation: AllocationResult


def run_planning_workflow(
    *,
    student_id: UUID,
    plan_id: UUID,
    evaluated_at: datetime,
    tasks: Iterable[AcademicTask],
    availability: Iterable[AvailabilityWindow],
    commitments: Iterable[Commitment],
    max_block_minutes: int = 60,
) -> PlanningWorkflowResult:
    """Calculate capacity, priorities, and a feasible study plan."""

    task_items = tuple(tasks)
    availability_items = tuple(availability)
    commitment_items = tuple(commitments)

    capacity = calculate_study_capacity(
        student_id=student_id,
        availability=availability_items,
        commitments=commitment_items,
    )

    ranked_tasks = prioritize_tasks(
        task_items,
        capacity=capacity,
        evaluated_at=evaluated_at,
    )

    allocation = allocate_study_blocks(
        ranked_tasks,
        student_id=student_id,
        plan_id=plan_id,
        capacity=capacity,
        evaluated_at=evaluated_at,
        max_block_minutes=max_block_minutes,
    )

    return PlanningWorkflowResult(
        ranked_tasks=ranked_tasks,
        allocation=allocation,
    )
