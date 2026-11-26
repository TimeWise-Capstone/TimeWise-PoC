"""FA1 assessment endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.v1.assessment_schemas import (
    AssessmentResponse,
    ConfirmAssessmentResponse,
    SaveAssessmentRequest,
)
from app.api.v1.auth import get_current_student_id
from app.api.v1.persistent_planning import get_db_session
from app.application.intake.assessment_service import (
    AssessmentAlreadyConfirmed,
    AssessmentNotFound,
    AssessmentService,
    CourseNotFound,
    planning_task_id_for,
)
from app.application.planning.assessment_inputs import PlanningAssessment
from app.application.planning.task_factory import create_task_from_assessment
from app.domain.academic.assessment import Assessment
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.assessment import AssessmentRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.repositories.assessment_repository import (
    SqlAlchemyAssessmentRepository,
)
from app.infrastructure.repositories.course_repository import (
    SqlAlchemyCourseRepository,
)
from app.infrastructure.repositories.scheduling_inputs_writer import (
    SqlAlchemySchedulingInputsWriter,
)
from app.infrastructure.student_transaction_lock import (
    lock_student_for_update,
)


router = APIRouter(
    prefix="/api/v1/courses/{course_id}/assessments",
    tags=["Assessments"],
)


def _not_found(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)


def _to_response(assessment: Assessment) -> AssessmentResponse:
    return AssessmentResponse(
        id=assessment.id,
        course_id=assessment.course_id,
        title=assessment.title,
        due_at=assessment.due_at,
        weight_percent=assessment.weight_percent,
        estimated_effort_minutes=assessment.estimated_effort_minutes,
        difficulty=assessment.difficulty,
        confirmed=assessment.confirmed,
    )


def _ensure_owned_course(
    session: Session,
    student_id: UUID,
    course_id: UUID,
    *,
    lock_student: bool = False,
) -> None:
    """Validate ownership, locking first for academic-data writes."""
    if lock_student:
        student_exists = lock_student_for_update(session, student_id)
    else:
        student_exists = session.get(StudentRecord, student_id) is not None

    if not student_exists:
        raise _not_found("Student record not found.")

    course = SqlAlchemyCourseRepository(session).get_for_student(student_id, course_id)
    if course is None:
        raise _not_found("Course not found.")


@router.get("", response_model=list[AssessmentResponse])
def list_assessments(
    course_id: UUID,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> list[AssessmentResponse]:
    _ensure_owned_course(session, student_id, course_id)

    service = AssessmentService(SqlAlchemyAssessmentRepository(session))
    return [_to_response(a) for a in service.list_for_course(student_id, course_id)]


@router.put("/{assessment_id}", response_model=AssessmentResponse)
def save_assessment(
    course_id: UUID,
    assessment_id: UUID,
    request: SaveAssessmentRequest,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> AssessmentResponse:
    try:
        assessment = Assessment(
            id=assessment_id,
            course_id=course_id,
            title=request.title,
            due_at=request.due_at,
            weight_percent=request.weight_percent,
            estimated_effort_minutes=request.estimated_effort_minutes,
            difficulty=request.difficulty,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    with session.begin():
        _ensure_owned_course(
            session, student_id, course_id, lock_student=True
        )

        repository = SqlAlchemyAssessmentRepository(session)
        service = AssessmentService(repository)
        existing = repository.get_for_student(student_id, assessment_id)

        try:
            if existing is None:
                # id might belong to someone elses assessment
                if session.get(AssessmentRecord, assessment_id) is not None:
                    raise _not_found("Assessment not found.")
                saved = service.create_assessment(student_id, assessment)
            else:
                saved = service.update_assessment(student_id, assessment)
        except (AssessmentNotFound, CourseNotFound) as exc:
            raise _not_found("Assessment not found.") from exc
        except AssessmentAlreadyConfirmed as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Confirmed assessments cannot be edited.",
            ) from exc

    return _to_response(saved)

@router.post("/{assessment_id}/confirm", response_model=ConfirmAssessmentResponse)
def confirm_assessment(
    course_id: UUID,
    assessment_id: UUID,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> ConfirmAssessmentResponse:
    with session.begin():
        _ensure_owned_course(
            session, student_id, course_id, lock_student=True
        )

        repository = SqlAlchemyAssessmentRepository(session)
        existing = repository.get_for_student(student_id, assessment_id)

        if existing is None or existing.course_id != course_id:
            raise _not_found("Assessment not found.")

        confirmed = AssessmentService(repository).confirm_assessment(student_id, assessment_id)

        # FA1 -> FA2 handoff, only make the task once
        task_id = planning_task_id_for(confirmed.id)

        if session.get(AcademicTaskRecord, task_id) is None:
            task = create_task_from_assessment(
                PlanningAssessment(
                    id=confirmed.id,
                    course_id=confirmed.course_id,
                    title=confirmed.title,
                    due_at=confirmed.due_at,
                    weight_percent=confirmed.weight_percent,
                    estimated_effort_minutes=confirmed.estimated_effort_minutes,
                    difficulty=confirmed.difficulty,
                ),
                task_id=task_id,
            )
            SqlAlchemySchedulingInputsWriter(session).save_task_for_student(student_id, task)

    return ConfirmAssessmentResponse(
        **_to_response(confirmed).model_dump(),
        planning_task_id=task_id,
    )

@router.delete("/{assessment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_assessment(
    course_id: UUID,
    assessment_id: UUID,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> None:
    with session.begin():
        _ensure_owned_course(
            session, student_id, course_id, lock_student=True
        )

        repository = SqlAlchemyAssessmentRepository(session)
        existing = repository.get_for_student(student_id, assessment_id)

        if existing is None or existing.course_id != course_id:
            raise _not_found("Assessment not found.")

        try:
            AssessmentService(repository).delete_assessment(student_id, assessment_id)
        except AssessmentAlreadyConfirmed as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Confirmed assessments cannot be deleted.",
            ) from exc
