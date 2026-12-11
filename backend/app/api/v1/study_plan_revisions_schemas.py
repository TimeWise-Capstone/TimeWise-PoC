"""Read-only HTTP contracts for FA2 historical study-plan revisions."""

from uuid import UUID

from pydantic import AwareDatetime, Field

from app.api.v1.persistent_planning_schemas import (
    PersistedStudyPlanResponse,
)
from app.api.v1.planning_schemas import (
    ApiSchema,
    StudyBlockResponse,
)


class StudyPlanRevisionSummaryResponse(ApiSchema):
    """One immutable historical plan revision."""

    revision_id: UUID
    revision_number: int = Field(gt=0, strict=True)

    generated_at: AwareDatetime | None = None
    recorded_at: AwareDatetime

    is_latest: bool
    snapshot_present: bool


class StudyPlanRevisionsResponse(ApiSchema):
    """Student-owned revision history for one saved plan."""

    plan_id: UUID
    revisions: tuple[StudyPlanRevisionSummaryResponse, ...] = ()


class HistoricalStudyPlanRevisionResponse(PersistedStudyPlanResponse):
    """Original archived plan and immutable generation explanations."""
    revision_id: UUID
    revision_number: int = Field(gt=0, strict=True)

    generated_at: AwareDatetime | None = None
    snapshot_present: bool

    blocks: tuple[StudyBlockResponse, ...] = ()
