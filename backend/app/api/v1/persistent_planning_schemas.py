
"""API contracts for persistent FA2 study plans."""

from uuid import UUID

from pydantic import AwareDatetime, Field

from app.api.v1.planning_schemas import (
    ApiSchema,
    RankedTaskResponse,
    StudyBlockResponse,
    TaskAllocationResponse,
)


class GeneratePersistentPlanRequest(ApiSchema):
    """Generate or regenerate a plan for the authenticated student."""

    evaluated_at: AwareDatetime
    max_block_minutes: int = Field(
        default=60,
        gt=0,
        strict=True,
    )


class PersistedStudyPlanResponse(ApiSchema):
    """A saved study plan retrieved from PostgreSQL."""

    plan_id: UUID
    blocks: tuple[StudyBlockResponse, ...]
    total_scheduled_minutes: int = Field(
        ge=0,
        strict=True,
    )
    evaluated_at: AwareDatetime | None = None
    priorities: tuple[RankedTaskResponse, ...] = ()
    allocations: tuple[TaskAllocationResponse, ...] = ()
    explanation_available: bool = False
