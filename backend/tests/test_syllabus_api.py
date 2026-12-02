from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import syllabus
from app.infrastructure.pdf_text import UnreadablePdf, extract_pdf_text


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")

TOKEN = "test-only-" + ("A" * 40)
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
PDF_HEADERS = {**HEADERS, "Content-Type": "application/pdf"}
PATH = "/api/v1/syllabus/extract"


def make_pdf(lines: list[str]) -> bytes:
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

    with TestClient(application) as client:
        yield client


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


def test_extract_returns_course_and_draft_candidates(api):
    pdf = make_pdf([
        "Course Code: INFO49635",
        "Course Name: Systems Development Capstone",
        "Fall 2026",
        "Assignment 1 - Due Oct 3 - 10%",
        "Midterm Exam October 21, 2026 25%",
        "Lab Reports 15%",
        "Final Project 50% Week 13",
        "A+ 90-100%",
    ])

    response = api.post(PATH, content=pdf, headers=PDF_HEADERS)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["course"] == {
        "code": "INFO49635",
        "name": "Systems Development Capstone",
        "term": "Fall 2026",
    }
    titles = {c["title"]: c for c in body["candidates"]}
    assert set(titles) == {"Assignment 1", "Midterm Exam", "Lab Reports", "Final Project"}
    assert titles["Final Project"]["due_week"] == 13
    assert titles["Midterm Exam"]["due_date"] == "2026-10-21"
    assert titles["Midterm Exam"]["weight_percent"] in ("25", 25, "25.0")
    assert titles["Lab Reports"]["due_date"] is None
    assert titles["Lab Reports"]["issues"] == ["due date not found"]
    assert titles["Lab Reports"]["due_week"] is None


def test_unknown_course_details_are_null(api):
    response = api.post(PATH, content=make_pdf(["Final Exam 40%"]), headers=PDF_HEADERS)

    assert response.status_code == 200
    assert response.json()["course"] == {"code": None, "name": None, "term": None}


def test_wrong_content_type_is_rejected(api):
    response = api.post(
        PATH, content=b"a,b,c", headers={**HEADERS, "Content-Type": "text/csv"}
    )

    assert response.status_code == 415


def test_empty_and_unreadable_files_are_rejected(api):
    empty = api.post(PATH, content=b"", headers=PDF_HEADERS)
    fake = api.post(PATH, content=b"not really a pdf", headers=PDF_HEADERS)

    assert empty.status_code == 422
    assert fake.status_code == 422
    assert "not a PDF" in fake.json()["detail"]


def test_oversized_upload_is_rejected(api, monkeypatch):
    monkeypatch.setattr(syllabus, "MAX_UPLOAD_BYTES", 100)

    response = api.post(PATH, content=make_pdf(["Quiz 5%"] * 10), headers=PDF_HEADERS)

    assert response.status_code == 413