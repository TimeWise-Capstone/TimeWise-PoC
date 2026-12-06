"""Authenticated FA4 endpoint: Suggest Effort Estimate (F-09)."""

from datetime import datetime, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_student_id
from app.api.v1.effort_estimate_schemas import EffortEstimateResponse
from app.api.v1.persistent_planning import get_db_session
from app.application.estimation.errors import EffortTaskNotFoundError
from app.application.estimation.estimate_effort import EstimateEffort
from app.application.estimation.personalized import (
    PersonalizedEffortEstimator,
)
from app.application.ports.effort_estimator import EffortEstimator
from app.infrastructure.repositories.effort_history_reader import (
    SqlAlchemyEffortHistoryReader,
)


router = APIRouter(
    prefix="/api/v1/effort-estimates",
    tags=["Effort Estimates"],
)


def get_effort_estimator() -> EffortEstimator:
    return PersonalizedEffortEstimator()


def get_now() -> datetime:
    return datetime.now(timezone.utc)


@router.get(
    "/tasks/{task_id}",
    response_model=EffortEstimateResponse,
)
def get_effort_estimate(
    task_id: UUID,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
    estimator: Annotated[EffortEstimator, Depends(get_effort_estimator)],
    now: Annotated[datetime, Depends(get_now)],
) -> EffortEstimateResponse:
    """Suggest effort for one of the student's tasks from their own
    history. Read-only: nothing is saved and the task is not changed."""

    use_case = EstimateEffort(
        reader=SqlAlchemyEffortHistoryReader(session),
        estimator=estimator,
    )

    try:
        result = use_case.estimate(student_id, task_id, now)
    except EffortTaskNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return EffortEstimateResponse(
        task_id=result.task_id,
        student_estimate_minutes=result.student_estimate_minutes,
        suggested_minutes=result.suggested_minutes,
        has_enough_history=result.has_enough_history,
        source=result.source,
        history_size=result.history_size,
        reason=result.reason,
    )
