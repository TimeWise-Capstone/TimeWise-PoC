"""Authenticated FA2 progress reporting for historical plan revisions."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_student_id
from app.api.v1.persistent_planning import get_db_session
from app.api.v1.session_reporting_schemas import (
    StudySessionReportResponse,
    StudySessionReportsResponse,
    SubmitStudySessionReportRequest,
)
from app.domain.planning.study_session_report import StudySessionReport
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionRecord,
)
from app.infrastructure.repositories.study_session_report_repository import (
    SqlAlchemyStudySessionReportRepository,
)
from app.infrastructure.student_transaction_lock import (
    lock_student_for_update,
)


router = APIRouter(
    prefix="/api/v1/planning/revisions",
    tags=["Session Reporting"],
)


def _to_response(
    revision_id: UUID,
    report: StudySessionReport,
) -> StudySessionReportResponse:
    """Serialize validated domain progress without exposing student ID."""

    return StudySessionReportResponse(
        revision_id=revision_id,
        plan_id=report.plan_id,
        block_id=report.block_id,
        outcome=report.outcome,
        planned_minutes=report.planned_minutes,
        completed_minutes=report.completed_minutes,
        unfinished_minutes=report.unfinished_minutes,
        reported_at=report.reported_at,
    )


@router.put(
    "/{revision_id}/blocks/{block_id}/report",
    response_model=StudySessionReportResponse,
)
def submit_session_report(
    revision_id: UUID,
    block_id: UUID,
    request: SubmitStudySessionReportRequest,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> StudySessionReportResponse:
    """Record progress once, using immutable historical block duration."""

    with session.begin():
        # Acquire the student lock before any narrower historical
        # block lock or report access. This matches plan generation
        # and other scheduling-evidence mutation transactions.
        if not lock_student_for_update(session, student_id):
            raise HTTPException(
                status_code=404,
                detail="Historical study block not found.",
            )

        repository = SqlAlchemyStudySessionReportRepository(session)

        try:
            report = repository.save_for_student(
                student_id,
                revision_id=revision_id,
                block_id=block_id,
                outcome=request.outcome,
                completed_minutes=request.completed_minutes,
                reported_at=request.reported_at,
            )
        except ValueError as exc:
            detail = str(exc)

            if detail == "Historical study block not found for student.":
                raise HTTPException(
                    status_code=404,
                    detail="Historical study block not found.",
                ) from exc

            if detail == "Conflicting study-session report already exists.":
                raise HTTPException(
                    status_code=409,
                    detail="A different report already exists for this block.",
                ) from exc

            # The domain enforces outcome/progress consistency.
            raise HTTPException(
                status_code=422,
                detail=detail,
            ) from exc

    # Commit is complete before the HTTP response is returned.
    return _to_response(revision_id, report)


@router.get(
    "/{revision_id}/blocks/{block_id}/report",
    response_model=StudySessionReportResponse,
)
def get_session_report(
    revision_id: UUID,
    block_id: UUID,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> StudySessionReportResponse:
    """Retrieve only a report belonging to the authenticated student."""

    repository = SqlAlchemyStudySessionReportRepository(session)

    report = repository.get_for_student(
        student_id,
        revision_id=revision_id,
        block_id=block_id,
    )

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Study session report not found.",
        )

    return _to_response(revision_id, report)


@router.get(
    "/{revision_id}/reports",
    response_model=StudySessionReportsResponse,
)
def list_session_reports(
    revision_id: UUID,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> StudySessionReportsResponse:
    """List reports only for a student-owned historical revision.

    An owned revision with no reports returns an empty collection.
    An inaccessible or nonexistent revision returns HTTP 404.
    """

    owned_revision = session.scalar(
        select(StudyPlanRevisionRecord.id)
        .join(
            StudyPlanRecord,
            StudyPlanRevisionRecord.plan_id == StudyPlanRecord.id,
        )
        .where(
            StudyPlanRevisionRecord.id == revision_id,
            StudyPlanRevisionRecord.student_id == student_id,
            StudyPlanRecord.student_id == student_id,
        )
    )

    if owned_revision is None:
        raise HTTPException(
            status_code=404,
            detail="Study plan revision not found.",
        )

    reports = SqlAlchemyStudySessionReportRepository(
        session
    ).list_for_revision(student_id, revision_id)

    return StudySessionReportsResponse(
        revision_id=revision_id,
        reports=tuple(
            _to_response(revision_id, report)
            for report in reports
        ),
    )
