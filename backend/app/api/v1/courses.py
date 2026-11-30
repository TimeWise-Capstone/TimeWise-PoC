
"""Authenticated persistent course endpoints for TimeWise."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_student_id
from app.api.v1.course_schemas import (
    CourseResponse,
    SaveCourseRequest,
)
from app.api.v1.persistent_planning import get_db_session
from app.application.intake.assessment_service import CourseNotFound
from app.application.intake.course_service import (
    CourseHasPlanningData,
    CourseService,
)
from app.domain.academic.course import Course
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.repositories.assessment_repository import (
    SqlAlchemyAssessmentRepository,
)
from app.infrastructure.repositories.course_repository import (
    SqlAlchemyCourseRepository,
)
from app.infrastructure.student_transaction_lock import (
    lock_student_for_update,
)


router = APIRouter(
    prefix="/api/v1/courses",
    tags=["Courses"],
)


def _to_response(course: Course) -> CourseResponse:
    """Convert a validated domain course into an API response."""
    return CourseResponse(
        id=course.id,
        code=course.code,
        name=course.name,
        term=course.term,
    )


@router.put(
    "/{course_id}",
    response_model=CourseResponse,
)
def save_course(
    course_id: UUID,
    request: SaveCourseRequest,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> CourseResponse:
    """Create or update an authenticated student's course."""

    course = Course(
        id=course_id,
        code=request.code,
        name=request.name,
        term=request.term,
    )

    with session.begin():
        if not lock_student_for_update(session, student_id):
            raise HTTPException(
                status_code=404,
                detail="Student record not found.",
            )

        existing = session.get(CourseRecord, course_id)

        if (
            existing is not None
            and existing.student_id != student_id
        ):
            raise HTTPException(
                status_code=404,
                detail="Course not found.",
            )

        repository = SqlAlchemyCourseRepository(session)
        repository.save_for_student(student_id, course)

    # The transaction has committed before returning.
    return _to_response(course)


@router.get(
    "",
    response_model=list[CourseResponse],
)
def list_courses(
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> list[CourseResponse]:
    """List only the authenticated student's courses."""

    repository = SqlAlchemyCourseRepository(session)

    return [
        _to_response(course)
        for course in repository.list_for_student(student_id)
    ]


@router.get(
    "/{course_id}",
    response_model=CourseResponse,
)
def get_course(
    course_id: UUID,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> CourseResponse:
    """Retrieve a course without exposing another student's data."""

    repository = SqlAlchemyCourseRepository(session)

    course = repository.get_for_student(
        student_id,
        course_id,
    )

    if course is None:
        raise HTTPException(
            status_code=404,
            detail="Course not found.",
        )

    return _to_response(course)



@router.delete(
    "/{course_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_course(
    course_id: UUID,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> None:
    """Remove a course and its drafts if nothing is planned yet."""

    with session.begin():
        if not lock_student_for_update(session, student_id):
            raise HTTPException(
                status_code=404,
                detail="Student record not found.",
            )

        service = CourseService(
            SqlAlchemyCourseRepository(session),
            SqlAlchemyAssessmentRepository(session),
        )

        try:
            service.remove_course(student_id, course_id)
        except CourseNotFound as exc:
            raise HTTPException(
                status_code=404,
                detail="Course not found.",
            ) from exc
        except CourseHasPlanningData as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Courses with confirmed assessments or "
                    "planned tasks cannot be removed."
                ),
            ) from exc
