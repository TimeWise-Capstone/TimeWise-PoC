
"""API contracts for persistent student scheduling inputs."""

from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints

from app.api.v1.planning_schemas import (
    ApiSchema,
    IntervalSchema,
)


NonBlankText = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
    ),
]


class SaveAcademicTaskRequest(ApiSchema):
    """Create or update a student's schedulable academic task."""

    course_id: UUID
    title: NonBlankText
    due_at: AwareDatetime
    weight_percent: Decimal = Field(
        ge=0,
        le=100,
        allow_inf_nan=False,
    )
    estimated_effort_minutes: int = Field(
        gt=0,
        strict=True,
    )
    remaining_effort_minutes: int = Field(
        ge=0,
        strict=True,
    )
    difficulty: int = Field(
        ge=1,
        le=5,
        strict=True,
    )
    source_assessment_id: UUID | None = None


class AcademicTaskResponse(SaveAcademicTaskRequest):
    """Persisted academic task returned to React."""

    id: UUID


class SaveAvailabilityRequest(ApiSchema):
    """A period the student can potentially study."""

    interval: IntervalSchema


class AvailabilityResponse(SaveAvailabilityRequest):
    """Persisted study availability window."""

    id: UUID


class SaveCommitmentRequest(ApiSchema):
    """An existing obligation that may restrict study time."""

    title: NonBlankText
    interval: IntervalSchema
    confirmed: bool = False


class CommitmentResponse(SaveCommitmentRequest):
    """Persisted student commitment."""

    id: UUID
