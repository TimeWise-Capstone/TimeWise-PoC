"""API contract for FA4 effort estimates (consumed by FA2)."""

from uuid import UUID

from app.api.v1.planning_schemas import ApiSchema
from app.domain.estimation.effort import EstimateSource


class EffortEstimateResponse(ApiSchema):
    task_id: UUID
    student_estimate_minutes: int
    suggested_minutes: int
    has_enough_history: bool
    source: EstimateSource
    history_size: int
    reason: str
