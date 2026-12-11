"""Strict HTTP request/response contracts for FA2 session reporting."""

from uuid import UUID

from pydantic import AwareDatetime, Field

from app.api.v1.planning_schemas import ApiSchema
from app.domain.planning.study_session_report import StudySessionOutcome


class SubmitStudySessionReportRequest(ApiSchema):
    """Progress submitted for a historical block.

    Revision and block identities come from URL path parameters.
    Student identity comes from authentication.
    Planned duration comes from the archived database block.
    """

    outcome: StudySessionOutcome
    completed_minutes: int = Field(ge=0, strict=True)
    reported_at: AwareDatetime


class StudySessionReportResponse(ApiSchema):
    """A report already validated against its historical block."""

    revision_id: UUID
    plan_id: UUID
    block_id: UUID
    outcome: StudySessionOutcome

    planned_minutes: int = Field(gt=0, strict=True)
    completed_minutes: int = Field(ge=0, strict=True)
    unfinished_minutes: int = Field(ge=0, strict=True)

    reported_at: AwareDatetime


class StudySessionReportsResponse(ApiSchema):
    """Reports recorded against one historical plan revision.

    Unreported blocks are excluded; they are never treated as missed.
    """

    revision_id: UUID
    reports: tuple[StudySessionReportResponse, ...] = ()