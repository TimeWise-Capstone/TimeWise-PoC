"""Authenticated FA2 study-plan history discovery endpoints."""

from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_student_id
from app.api.v1.persistent_planning import get_db_session
from app.api.v1.persistent_planning_adapter import (
    study_plan_to_response,
)
from app.api.v1.study_plan_revisions_schemas import (
    HistoricalStudyPlanRevisionResponse,
    StudyPlanRevisionSummaryResponse,
    StudyPlanRevisionsResponse,
)
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionRecord,
)
from app.infrastructure.repositories.study_plan_revision_reader import (
    SqlAlchemyStudyPlanRevisionReader,
)

router = APIRouter(
    prefix="/api/v1/planning",
    tags=["Study Plan History"],
)


def _utc(value: datetime) -> datetime:
    """Normalize historical timestamps consistently with the reader."""

    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


@router.get(
    "/plans/{plan_id}/revisions",
    response_model=StudyPlanRevisionsResponse,
)
def list_study_plan_revisions(
    plan_id: UUID,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> StudyPlanRevisionsResponse:
    """List only revisions belonging to an authenticated student's plan."""

    owned_plan = session.scalar(
        select(StudyPlanRecord.id).where(
            StudyPlanRecord.id == plan_id,
            StudyPlanRecord.student_id == student_id,
        )
    )

    if owned_plan is None:
        raise HTTPException(
            status_code=404,
            detail="Study plan not found.",
        )

    records = tuple(
        session.scalars(
            select(StudyPlanRevisionRecord)
            .where(
                StudyPlanRevisionRecord.plan_id == plan_id,
                StudyPlanRevisionRecord.student_id == student_id,
            )
            .order_by(
                StudyPlanRevisionRecord.revision_number.desc(),
                StudyPlanRevisionRecord.id,
            )
        ).all()
    )

    return StudyPlanRevisionsResponse(
        plan_id=plan_id,
        revisions=tuple(
            StudyPlanRevisionSummaryResponse(
                revision_id=record.id,
                revision_number=record.revision_number,
                generated_at=(
                    None
                    if record.generated_at is None
                    else _utc(record.generated_at)
                ),
                recorded_at=_utc(record.recorded_at),
                is_latest=index == 0,
                snapshot_present=record.result_snapshot is not None,
            )
            for index, record in enumerate(records)
        ),
    )


@router.get(
    "/revisions/{revision_id}",
    response_model=HistoricalStudyPlanRevisionResponse,
)
def get_historical_study_plan_revision(
    revision_id: UUID,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> HistoricalStudyPlanRevisionResponse:
    """Return the archived plan and its original generation evidence."""

    revision = SqlAlchemyStudyPlanRevisionReader(
        session
    ).get_for_student(student_id, revision_id)

    if revision is None:
        raise HTTPException(
            status_code=404,
            detail="Study plan revision not found.",
        )

    # Serialize the selected revision, never the current plan.
    # Only public typed fields are extracted from the stored snapshot.
    try:
        historical = study_plan_to_response(
            revision.plan,
            result_snapshot=revision.result_snapshot,
        )
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=500,
            detail="Historical generation evidence is invalid.",
        ) from None

    return HistoricalStudyPlanRevisionResponse(
        **historical.model_dump(),
        revision_id=revision.revision_id,
        revision_number=revision.revision_number,
        generated_at=revision.generated_at,
        snapshot_present=revision.result_snapshot is not None,
    )
