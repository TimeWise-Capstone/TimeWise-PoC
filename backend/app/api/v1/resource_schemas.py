"""API contracts for FA4 learning-resource recommendations."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import Field, StringConstraints

from app.api.v1.planning_schemas import ApiSchema
from app.domain.resources.learning_resource import ResourceFormat


Topic = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=2, max_length=200),
]

OptionalText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=500),
]


class RecommendationRequestBody(ApiSchema):
    topic: Topic
    course_id: UUID | None = None
    task_id: UUID | None = None
    difficulty: int | None = Field(default=None, ge=1, le=5)
    preferred_format: ResourceFormat | None = None
    notes: OptionalText | None = None


class ResourceResponse(ApiSchema):
    id: UUID
    title: str
    url: str
    provider: str
    format: ResourceFormat
    topics: list[str]
    description: str
    difficulty: int


class RecommendationResponse(ApiSchema):
    resource: ResourceResponse
    score: float
    reasons: list[str]
    is_fallback: bool


class RecommendationResultResponse(ApiSchema):
    topic: str
    fallback_used: bool
    recommendations: list[RecommendationResponse]


class FeedbackRequestBody(ApiSchema):
    resource_id: UUID
    helpful: bool
    topic: Topic
    comment: OptionalText | None = None


class FeedbackResponse(ApiSchema):
    id: UUID
    resource_id: UUID
    helpful: bool
    topic: str
    comment: str | None
    recorded_at: datetime
