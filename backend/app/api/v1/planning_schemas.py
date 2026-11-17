
"""API contracts for the TimeWise planning demonstration workflow."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class ApiSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IntervalSchema(ApiSchema):
    start_at: AwareDatetime
    end_at: AwareDatetime

    @model_validator(mode="after")
    def validate_interval(self) -> "IntervalSchema":
        if self.end_at <= self.start_at:
            raise ValueError("Interval end must be after start")
        return self


class PlanningTaskInput(ApiSchema):
    id: UUID
    course_id: UUID
    title: str
    due_at: AwareDatetime
    weight_percent: Decimal = Field(
        ge=0, le=100, allow_inf_nan=False
    )
    estimated_effort_minutes: int = Field(gt=0, strict=True)
    remaining_effort_minutes: int = Field(ge=0, strict=True)
    difficulty: int = Field(ge=1, le=5, strict=True)
    source_assessment_id: UUID | None = None

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Task title must not be blank")
        return value


class AvailabilityInput(ApiSchema):
    id: UUID
    interval: IntervalSchema


class CommitmentInput(ApiSchema):
    id: UUID
    title: str
    interval: IntervalSchema
    confirmed: bool = False

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Commitment title must not be blank")
        return value


class PlanningRequest(ApiSchema):
    student_id: UUID
    plan_id: UUID
    evaluated_at: AwareDatetime
    tasks: tuple[PlanningTaskInput, ...] = ()
    availability: tuple[AvailabilityInput, ...] = ()
    commitments: tuple[CommitmentInput, ...] = ()
    max_block_minutes: int = Field(
        default=60, gt=0, strict=True
    )

    @model_validator(mode="after")
    def validate_unique_ids(self) -> "PlanningRequest":
        for name, items in (
            ("task", self.tasks),
            ("availability", self.availability),
            ("commitment", self.commitments),
        ):
            identifiers = [item.id for item in items]
            if len(identifiers) != len(set(identifiers)):
                raise ValueError(
                    f"Duplicate {name} IDs are not allowed"
                )
        return self


class PriorityContributionResponse(ApiSchema):
    factor: Literal[
        "deadline",
        "weight",
        "remaining_effort",
        "difficulty",
        "capacity",
    ]
    points: Decimal = Field(ge=0, allow_inf_nan=False)
    reason: str = Field(min_length=1)


class RankedTaskResponse(ApiSchema):
    rank: int = Field(ge=1, strict=True)
    task_id: UUID
    total_score: Decimal = Field(
        ge=0, allow_inf_nan=False
    )
    available_minutes_before_deadline: int = Field(
        ge=0, strict=True
    )
    capacity_shortfall_minutes: int = Field(
        ge=0, strict=True
    )
    contributions: tuple[PriorityContributionResponse, ...]


class StudyBlockResponse(ApiSchema):
    id: UUID
    task_id: UUID
    interval: IntervalSchema
    duration_minutes: int = Field(gt=0, strict=True)


class TaskAllocationResponse(ApiSchema):
    task_id: UUID
    allocated_minutes: int = Field(ge=0, strict=True)
    unallocated_minutes: int = Field(ge=0, strict=True)


class PlanningResponse(ApiSchema):
    student_id: UUID
    plan_id: UUID
    evaluated_at: AwareDatetime
    priorities: tuple[RankedTaskResponse, ...]
    blocks: tuple[StudyBlockResponse, ...]
    allocations: tuple[TaskAllocationResponse, ...]
    total_scheduled_minutes: int = Field(
        ge=0, strict=True
    )
