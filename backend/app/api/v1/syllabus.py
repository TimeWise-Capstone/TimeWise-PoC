"""FA1 syllabus upload: suggest assessments from a PDF.

Nothing is saved here. The student reviews the suggestions and
saves the ones they want through the normal assessment endpoint,
so they start as drafts and never reach FA2 until confirmed.
"""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_student_id
from app.api.v1.persistent_planning import get_db_session
from app.api.v1.planning_schemas import ApiSchema
from app.application.intake.syllabus_parser import parse_assessment_candidates
from app.infrastructure.pdf_text import UnreadablePdf, extract_pdf_text
from app.infrastructure.repositories.course_repository import (
    SqlAlchemyCourseRepository,
)


MAX_UPLOAD_BYTES = 10 * 1024 * 1024

router = APIRouter(
    prefix="/api/v1/courses/{course_id}/syllabus",
    tags=["Syllabus intake"],
)


class AssessmentCandidateResponse(ApiSchema):
    title: str
    weight_percent: Decimal | None
    due_date: date | None
    issues: list[str]


class SyllabusExtractionResponse(ApiSchema):
    course_id: UUID
    candidates: list[AssessmentCandidateResponse]


@router.post("/extract", response_model=SyllabusExtractionResponse)
async def extract_syllabus(
    course_id: UUID,
    request: Request,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> SyllabusExtractionResponse:
    """Read an uploaded syllabus PDF and suggest draft assessments."""

    course = SqlAlchemyCourseRepository(session).get_for_student(
        student_id, course_id
    )
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found.")

    content_type = request.headers.get("content-type", "")
    if not content_type.startswith("application/pdf"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Upload the syllabus as application/pdf.",
        )

    data = await request.body()
    if not data:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="PDF must be 10 MB or smaller.",
        )

    try:
        text = extract_pdf_text(data)
    except UnreadablePdf as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    candidates = parse_assessment_candidates(
        text,
        default_year=datetime.now(timezone.utc).year,
    )

    return SyllabusExtractionResponse(
        course_id=course_id,
        candidates=[
            AssessmentCandidateResponse(
                title=c.title,
                weight_percent=c.weight_percent,
                due_date=c.due_date,
                issues=list(c.issues),
            )
            for c in candidates
        ],
    )