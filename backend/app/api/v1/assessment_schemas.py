"""Request/response schemas for FA1 assessments."""

from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints

from app.api.v1.planning_schemas import ApiSchema


AssessmentTitle = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
]


class SaveAssessmentRequest(ApiSchema):
    # no confirmed field on purpose, only the confirm endpoint can set it
    title: AssessmentTitle
    due_at: AwareDatetime
    weight_percent: Decimal = Field(ge=0, le=100, allow_inf_nan=False)
    estimated_effort_minutes: int = Field(gt=0, strict=True)
    difficulty: int = Field(ge=1, le=5, strict=True)


class AssessmentResponse(SaveAssessmentRequest):
    id: UUID
    course_id: UUID
    confirmed: bool


class ConfirmAssessmentResponse(AssessmentResponse):
    planning_task_id: UUID