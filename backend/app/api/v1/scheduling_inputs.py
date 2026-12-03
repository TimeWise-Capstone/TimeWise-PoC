
"""Authenticated persistent scheduling inputs for TimeWise."""

from dataclasses import asdict
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_student_id
from app.api.v1.persistent_planning import get_db_session
from app.api.v1.planning_schemas import IntervalSchema
from app.api.v1.scheduling_input_schemas import (
    AcademicTaskResponse,
    AvailabilityResponse,
    CommitmentResponse,
    SaveAcademicTaskRequest,
    SaveAvailabilityRequest,
    SaveCommitmentRequest,
)
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.commitment import Commitment
from app.domain.planning.time_interval import TimeInterval
from app.infrastructure.repositories.scheduling_inputs_repository import (
    SqlAlchemySchedulingInputsRepository,
)
from app.infrastructure.repositories.scheduling_inputs_writer import (
    SqlAlchemySchedulingInputsWriter,
)
from app.infrastructure.student_transaction_lock import (
    lock_student_for_update,
)


router = APIRouter(
    prefix="/api/v1/scheduling-inputs",
    tags=["Scheduling Inputs"],
)


def _ensure_student(session: Session, student_id: UUID) -> None:
    """Lock the authenticated student before an input mutation."""
    if not lock_student_for_update(session, student_id):
        raise HTTPException(
            status_code=404,
            detail="Student record not found.",
        )


@router.put(
    "/tasks/{task_id}",
    response_model=AcademicTaskResponse,
)
def save_task(
    task_id: UUID,
    request: SaveAcademicTaskRequest,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> AcademicTaskResponse:
    """Create or update an authenticated student's academic task."""

    task = AcademicTask(
        id=task_id,
        **request.model_dump(),
    )

    with session.begin():
        _ensure_student(session, student_id)

        try:
            SqlAlchemySchedulingInputsWriter(
                session
            ).save_task_for_student(student_id, task)
        except ValueError as exc:
            raise HTTPException(
                status_code=404,
                detail="Task, course, or assessment not found.",
            ) from exc

    return AcademicTaskResponse(
        id=task_id,
        **request.model_dump(),
    )


@router.get(
    "/tasks",
    response_model=list[AcademicTaskResponse],
)
def list_tasks(
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> list[AcademicTaskResponse]:
    """Load the authenticated student's schedulable tasks."""

    snapshot = SqlAlchemySchedulingInputsRepository(
        session
    ).load_for_student(student_id)

    return [
        AcademicTaskResponse(**asdict(task))
        for task in snapshot.tasks
    ]


@router.put(
    "/availability/{window_id}",
    response_model=AvailabilityResponse,
)
def save_availability(
    window_id: UUID,
    request: SaveAvailabilityRequest,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> AvailabilityResponse:
    """Create or update a student-owned study availability window."""

    window = AvailabilityWindow(
        id=window_id,
        student_id=student_id,
        interval=TimeInterval(
            start_at=request.interval.start_at,
            end_at=request.interval.end_at,
        ),
    )

    with session.begin():
        _ensure_student(session, student_id)

        try:
            SqlAlchemySchedulingInputsWriter(
                session
            ).save_availability_for_student(student_id, window)
        except ValueError as exc:
            raise HTTPException(
                status_code=404,
                detail="Availability window not found.",
            ) from exc

    return AvailabilityResponse(
        id=window_id,
        interval=request.interval,
    )


@router.get(
    "/availability",
    response_model=list[AvailabilityResponse],
)
def list_availability(
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> list[AvailabilityResponse]:
    """Retrieve student-owned study availability windows."""

    snapshot = SqlAlchemySchedulingInputsRepository(
        session
    ).load_for_student(student_id)

    return [
        AvailabilityResponse(
            id=window.id,
            interval=IntervalSchema(
                start_at=window.interval.start_at,
                end_at=window.interval.end_at,
            ),
        )
        for window in snapshot.availability
    ]


@router.put(
    "/commitments/{commitment_id}",
    response_model=CommitmentResponse,
)
def save_commitment(
    commitment_id: UUID,
    request: SaveCommitmentRequest,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> CommitmentResponse:
    """Create or update a student-owned commitment."""

    commitment = Commitment(
        id=commitment_id,
        student_id=student_id,
        title=request.title,
        interval=TimeInterval(
            start_at=request.interval.start_at,
            end_at=request.interval.end_at,
        ),
        confirmed=request.confirmed,
    )

    with session.begin():
        _ensure_student(session, student_id)

        try:
            SqlAlchemySchedulingInputsWriter(
                session
            ).save_commitment_for_student(
                student_id,
                commitment,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=404,
                detail="Commitment not found.",
            ) from exc

    return CommitmentResponse(
        id=commitment_id,
        **request.model_dump(),
    )


@router.get(
    "/commitments",
    response_model=list[CommitmentResponse],
)
def list_commitments(
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> list[CommitmentResponse]:
    """Retrieve the authenticated student's commitments."""

    snapshot = SqlAlchemySchedulingInputsRepository(
        session
    ).load_for_student(student_id)

    return [
        CommitmentResponse(
            id=commitment.id,
            title=commitment.title,
            interval=IntervalSchema(
                start_at=commitment.interval.start_at,
                end_at=commitment.interval.end_at,
            ),
            confirmed=commitment.confirmed,
        )
        for commitment in snapshot.commitments
    ]
