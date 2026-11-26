
"""Authenticated persistent planning endpoints for TimeWise."""

from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_student_id
from app.api.v1.persistent_planning_adapter import (
    study_plan_to_response,
)
from app.api.v1.persistent_planning_schemas import (
    GeneratePersistentPlanRequest,
    PersistedStudyPlanResponse,
)
from app.application.planning.planning_snapshot import build_planning_snapshot
from app.application.planning.persistent_planning import (
    PersistentPlanningService,
)
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.repositories.scheduling_inputs_repository import (
    SqlAlchemySchedulingInputsRepository,
)
from app.infrastructure.repositories.study_plan_repository import (
    RecoveryProgressPending,
    SqlAlchemyStudyPlanRepository,
)
from app.infrastructure.student_transaction_lock import (
    lock_student_for_update,
)


router = APIRouter(
    prefix="/api/v1/planning",
    tags=["Persistent Planning"],
)


def get_db_session(request: Request) -> Iterator[Session]:
    """Provide a request-scoped session from the application's pool."""

    try:
        engine = request.app.state.database_engine_manager.get_engine()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is not configured.",
        ) from exc

    # Session.close() returns its connection to the shared pool; the
    # engine itself is disposed by the FastAPI lifespan on shutdown.
    with Session(engine) as session:
        yield session


@router.put(
    "/plans/{plan_id}",
    response_model=PersistedStudyPlanResponse,
)
def generate_persistent_plan(
    plan_id: UUID,
    request: GeneratePersistentPlanRequest,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> PersistedStudyPlanResponse:
    """Generate or regenerate a plan using saved student data."""

    with session.begin():
        # Lock the student row before reading scheduling inputs or
        # replacing any plan. PostgreSQL serializes concurrent generations
        # for this student across independent FastAPI workers/instances.
        # Locking the student (rather than an existing plan) also protects
        # first-time generation, when the plan row does not yet exist.
        if not lock_student_for_update(session, student_id):
            raise HTTPException(
                status_code=404,
                detail="Student record not found.",
            )

        # Do not allow access to another student's plan ID.
        existing = session.get(StudyPlanRecord, plan_id)

        if existing is not None and existing.student_id != student_id:
            raise HTTPException(
                status_code=404,
                detail="Study plan not found.",
            )

        service = PersistentPlanningService(
            SqlAlchemySchedulingInputsRepository(session),
            SqlAlchemyStudyPlanRepository(session),
        )

        try:
            result = service.generate_for_student(
                student_id=student_id,
                plan_id=plan_id,
                evaluated_at=request.evaluated_at,
                max_block_minutes=request.max_block_minutes,
            )
        except RecoveryProgressPending as exc:
            raise HTTPException(
                status_code=409,
                detail=str(exc),
            ) from exc

        response = study_plan_to_response(
            result.allocation.plan,
            result_snapshot=build_planning_snapshot(
                result,
                evaluated_at=request.evaluated_at,
            ),
        )

    # The transaction has committed before returning.
    return response


@router.get(
    "/plans/latest",
    response_model=PersistedStudyPlanResponse,
)
def get_latest_persistent_plan(
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> PersistedStudyPlanResponse:
    """Recover the student's most recently generated plan."""
    saved = SqlAlchemyStudyPlanRepository(
        session
    ).get_latest_saved_for_student(student_id)

    if saved is None:
        raise HTTPException(
            status_code=404,
            detail="Study plan not found.",
        )

    return study_plan_to_response(
        saved.plan,
        result_snapshot=saved.result_snapshot,
    )


@router.get(
    "/plans/{plan_id}",
    response_model=PersistedStudyPlanResponse,
)
def get_persistent_plan(
    plan_id: UUID,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> PersistedStudyPlanResponse:
    """Retrieve a saved study plan belonging to the student."""

    repository = SqlAlchemyStudyPlanRepository(session)

    saved = repository.get_saved_for_student(
        student_id,
        plan_id,
    )

    if saved is None:
        raise HTTPException(
            status_code=404,
            detail="Study plan not found.",
        )

    return study_plan_to_response(
        saved.plan,
        result_snapshot=saved.result_snapshot,
    )
