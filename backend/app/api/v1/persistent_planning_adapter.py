
"""Convert persistent FA2 study plans into API responses."""

from datetime import timedelta

from app.api.v1.persistent_planning_schemas import (
    PersistedStudyPlanResponse,
)
from app.api.v1.planning_schemas import (
    IntervalSchema,
    StudyBlockResponse,
)
from app.domain.planning.study_plan import StudyPlan


MINUTE = timedelta(minutes=1)


def study_plan_to_response(
    plan: StudyPlan,
) -> PersistedStudyPlanResponse:
    """Serialize a student-owned study plan for the API."""

    if not isinstance(plan, StudyPlan):
        raise TypeError("Expected a StudyPlan")

    blocks = tuple(
        StudyBlockResponse(
            id=block.id,
            task_id=block.task_id,
            interval=IntervalSchema(
                start_at=block.interval.start_at,
                end_at=block.interval.end_at,
            ),
            duration_minutes=block.duration // MINUTE,
        )
        for block in plan.blocks
    )

    return PersistedStudyPlanResponse(
        plan_id=plan.id,
        blocks=blocks,
        total_scheduled_minutes=sum(
            block.duration_minutes for block in blocks
        ),
    )
