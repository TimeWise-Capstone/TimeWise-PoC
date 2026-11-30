"""HTTP tests for FA1 syllabus upload and extraction."""

from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import SessionTransactionOrigin

from app.api.v1 import syllabus
from app.domain.academic.course import Course
from app.infrastructure.pdf_text import UnreadablePdf, extract_pdf_text


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
COURSE_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")

TOKEN = "test-only-" + ("A" * 40)
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
PDF_HEADERS = {**HEADERS, "Content-Type": "application/pdf"}
PATH = f"/api/v1/courses/{COURSE_ID}/syllabus/extract"


def make_pdf(lines: list[str]) -> bytes:
    """Build a tiny one-page PDF with real text for testing."""

    text_ops = "BT /F1 12 Tf 72 720 Td 14 TL " + " ".join(
        "(" + line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") '"
        for line in lines
    ) + " ET"
    stream = text_ops.encode("latin-1")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"

    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_at}\n%%EOF\n"
    ).encode()
    return bytes(out)


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", TOKEN)
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(STUDENT))

    application = FastAPI()
    application.include_router(syllabus.router)

    session = MagicMock()
    session.get_transaction.return_value = SimpleNamespace(
        is_active=True, origin=SessionTransactionOrigin.BEGIN
    )

    def test_session():
        yield session

    application.dependency_overrides[syllabus.get_db_session] = test_session

    with TestClient(application) as client:
        yield client


@pytest.fixture
def owned_course(monkeypatch):
    class FakeRepository:
        def __init__(self, session):
            pass

        def get_for_student(self, student_id, course_id):
            assert student_id == STUDENT
            if course_id != COURSE_ID:
                return None
            return Course(
                id=COURSE_ID, code="INFO49635", name="Capstone", term="Fall 2026"
            )

    monkeypatch.setattr(syllabus, "SqlAlchemyCourseRepository", FakeRepository)


def test_pdf_text_is_read_from_a_real_pdf():
    text = extract_pdf_text(make_pdf(["Midterm Exam Oct 21 25%"]))

    assert "Midterm Exam" in text
    assert "25%" in text


def test_non_pdf_bytes_are_rejected():
    with pytest.raises(UnreadablePdf):
        extract_pdf_text(b"hello, not a pdf")


def test_pdf_without_text_is_rejected():
    with pytest.raises(UnreadablePdf, match="Scanned"):
        extract_pdf_text(make_pdf([]))


def test_upload_requires_authentication(api):
    response = api.post(PATH, content=make_pdf(["Quiz 5%"]),
                        headers={"Content-Type": "application/pdf"})

    assert response.status_code == 401


def test_extract_returns_draft_candidates(api, owned_course):
    pdf = make_pdf([
        "Assignment 1 - Due Oct 3 - 10%",
        "Midterm Exam October 21, 2026 25%",
        "Lab Reports 15%",
    ])

    response = api.post(PATH, content=pdf, headers=PDF_HEADERS)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["course_id"] == str(COURSE_ID)
    titles = {c["title"]: c for c in body["candidates"]}
    assert titles["Midterm Exam"]["due_date"] == "2026-10-21"
    assert titles["Midterm Exam"]["weight_percent"] in ("25", 25, "25.0")
    assert titles["Lab Reports"]["due_date"] is None
    assert titles["Lab Reports"]["issues"] == ["due date not found"]


def test_other_students_course_is_hidden(api, owned_course):
    other = "/api/v1/courses/dddddddd-dddd-4ddd-8ddd-dddddddddddd/syllabus/extract"

    response = api.post(other, content=make_pdf(["Quiz 5%"]), headers=PDF_HEADERS)

    assert response.status_code == 404


def test_wrong_content_type_is_rejected(api, owned_course):
    response = api.post(
        PATH, content=b"a,b,c", headers={**HEADERS, "Content-Type": "text/csv"}
    )

    assert response.status_code == 415


def test_empty_and_unreadable_files_are_rejected(api, owned_course):
    empty = api.post(PATH, content=b"", headers=PDF_HEADERS)
    fake = api.post(PATH, content=b"not really a pdf", headers=PDF_HEADERS)

    assert empty.status_code == 422
    assert fake.status_code == 422
    assert "not a PDF" in fake.json()["detail"]


def test_oversized_upload_is_rejected(api, owned_course, monkeypatch):
    monkeypatch.setattr(syllabus, "MAX_UPLOAD_BYTES", 100)

    response = api.post(PATH, content=make_pdf(["Quiz 5%"] * 10), headers=PDF_HEADERS)

    assert response.status_code == 413