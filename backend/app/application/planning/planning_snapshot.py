"""Create JSON-safe snapshots of FA2 planning decisions."""

from datetime import datetime

from app.application.planning.planning_workflow import (
    PlanningWorkflowResult,
)


def build_planning_snapshot(
    result: PlanningWorkflowResult,
    *,
    evaluated_at: datetime,
) -> dict:
    """Preserve explanations and allocations from one planning run."""

    if not isinstance(result, PlanningWorkflowResult):
        raise TypeError("Expected PlanningWorkflowResult.")

    if evaluated_at.tzinfo is None or evaluated_at.utcoffset() is None:
        raise ValueError("Planning evaluation time must be timezone-aware.")

    priorities = [
        {
            "rank": item.rank,
            "task_id": str(item.task.id),
            "total_score": str(item.explanation.total_score),
            "available_minutes_before_deadline": (
                item.explanation.context.available_minutes_before_deadline
            ),
            "capacity_shortfall_minutes": (
                item.capacity_shortfall_minutes
            ),
            "contributions": [
                {
                    "factor": contribution.factor.value,
                    "points": str(contribution.points),
                    "reason": contribution.reason,
                }
                for contribution in item.explanation.contributions
            ],
        }
        for item in result.ranked_tasks
    ]

    allocations = [
        {
            "task_id": str(item.task_id),
            "allocated_minutes": item.allocated_minutes,
            "unallocated_minutes": item.unallocated_minutes,
        }
        for item in result.allocation.task_allocations
    ]

    return {
        "schema_version": 1,
        "evaluated_at": evaluated_at.isoformat(),
        "priorities": priorities,
        "allocations": allocations,
    }
