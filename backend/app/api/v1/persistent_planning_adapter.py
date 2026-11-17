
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
    *,
    result_snapshot: dict | None = None,
) -> PersistedStudyPlanResponse:
    """Recover saved explanations without recalculating historical scores."""

    if not isinstance(plan, StudyPlan):
        raise TypeError("Expected a StudyPlan")

    if result_snapshot is not None:
        if (
            not isinstance(result_snapshot, dict)
            or type(result_snapshot.get("schema_version")) is not int
            or result_snapshot["schema_version"] != 1
        ):
            raise ValueError("Unsupported study-plan snapshot version.")
        if not all(
            key in result_snapshot
            for key in ("evaluated_at", "priorities", "allocations")
        ):
            raise ValueError("Stored study-plan snapshot is incomplete.")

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
        evaluated_at=(
            None if result_snapshot is None
            else result_snapshot["evaluated_at"]
        ),
        priorities=(
            () if result_snapshot is None
            else tuple(result_snapshot["priorities"])
        ),
        allocations=(
            () if result_snapshot is None
            else tuple(result_snapshot["allocations"])
        ),
        explanation_available=result_snapshot is not None,
    )
