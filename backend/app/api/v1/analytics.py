"""FA3 analytics endpoints: adherence, streaks, actual vs planned.

All figures are derived from already-persisted FA2 data (academic
tasks and generated study plans). No new write path is introduced.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_student_id
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.study_block import StudyBlockRecord
from app.infrastructure.models.study_plan import StudyPlanRecord


router = APIRouter(
    prefix="/api/v1/analytics",
    tags=["FA3 Analytics"],
)


def get_db_session(request: Request) -> Iterator[Session]:
    try:
        engine = request.app.state.database_engine_manager.get_engine()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is not configured.",
        ) from exc
    with Session(engine) as session:
        yield session


@dataclass(frozen=True)
class StudyTaskSnapshot:
    task_id: UUID
    estimated_effort_minutes: int
    remaining_effort_minutes: int
    due_at: datetime


def load_task_snapshots(
    session: Session, student_id: UUID
) -> list[StudyTaskSnapshot]:
    """Read the student's current FA2 task effort state."""
    rows = session.scalars(
        select(AcademicTaskRecord).where(
            AcademicTaskRecord.student_id == student_id
        )
    ).all()
    return [
        StudyTaskSnapshot(
            task_id=row.id,
            estimated_effort_minutes=int(row.estimated_effort_minutes),
            remaining_effort_minutes=int(row.remaining_effort_minutes),
            due_at=row.due_at,
        )
        for row in rows
    ]


def consumed_minutes(snapshot: StudyTaskSnapshot) -> int:
    """Effort already reconciled by FA2 (estimated minus remaining)."""
    diff = snapshot.estimated_effort_minutes - snapshot.remaining_effort_minutes
    return diff if diff > 0 else 0


class AnalyticsAvailabilityResponse(BaseModel):
    has_persistent_tasks: bool
    has_latest_plan: bool


@router.get("/availability", response_model=AnalyticsAvailabilityResponse)
def get_analytics_availability(
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> AnalyticsAvailabilityResponse:
    """Advertise which analytics views can be filled in for this student."""
    has_tasks = session.scalar(
        select(AcademicTaskRecord.id)
        .where(AcademicTaskRecord.student_id == student_id)
        .limit(1)
    ) is not None
    has_plan = session.scalar(
        select(StudyPlanRecord.id)
        .where(StudyPlanRecord.student_id == student_id)
        .limit(1)
    ) is not None
    return AnalyticsAvailabilityResponse(
        has_persistent_tasks=has_tasks,
        has_latest_plan=has_plan,
    )
