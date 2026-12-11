from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.v1.auth import get_current_student_id
from app.api.v1.planning_schemas import ApiSchema
from app.application.intake.syllabus_parser import extract_syllabus
from app.infrastructure.pdf_text import UnreadablePdf, extract_pdf_text


MAX_UPLOAD_BYTES = 10 * 1024 * 1024

router = APIRouter(prefix="/api/v1/syllabus", tags=["Syllabus intake"])


class DetectedCourseResponse(ApiSchema):
    code: str | None
    name: str | None
    term: str | None


class AssessmentCandidateResponse(ApiSchema):
    title: str
    weight_percent: Decimal
    due_date: date | None
    due_week: int | None
    issues: list[str]


class SyllabusExtractionResponse(ApiSchema):
    course: DetectedCourseResponse
    candidates: list[AssessmentCandidateResponse]


@router.post("/extract", response_model=SyllabusExtractionResponse)
async def extract_syllabus_pdf(
    request: Request,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
) -> SyllabusExtractionResponse:
    if not request.headers.get("content-type", "").startswith("application/pdf"):
        raise HTTPException(status_code=415, detail="Upload the syllabus as application/pdf.")

    data = await request.body()
    if not data:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="PDF must be 10 MB or smaller.")

    try:
        text = extract_pdf_text(data)
    except UnreadablePdf as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    result = extract_syllabus(text, datetime.now(timezone.utc).year)

    return SyllabusExtractionResponse(
        course=DetectedCourseResponse(**vars(result.course)),
        candidates=[
            AssessmentCandidateResponse(
                title=c.title,
                weight_percent=c.weight_percent,
                due_date=c.due_date,
                due_week=c.due_week,
                issues=list(c.issues),
            )
            for c in result.candidates
        ],
    )