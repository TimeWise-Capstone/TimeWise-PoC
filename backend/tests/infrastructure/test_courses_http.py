
"""End-to-end HTTP and PostgreSQL verification for courses."""

import os
from uuid import uuid4

import pytest

from tests.infrastructure._postgres_test_safety import (
    isolated_url_matches,
    require_isolated_database,
)
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.main import app
from app.infrastructure.database import create_database_engine
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_PG_TESTS") != "1",
    reason="Requires local PostgreSQL integration environment.",
)
def test_course_http_persistence_and_ownership(monkeypatch):
    engine = create_database_engine()

    # Protect against accidentally testing a remote database.
    if (
        engine.url.drivername != "postgresql+psycopg"
        or engine.url.host != "127.0.0.1"
        or not isolated_url_matches(engine.url, "general")
    ):
        engine.dispose()
        pytest.fail("Expected an explicit isolated PostgreSQL test database.")

    require_isolated_database(engine, "general")

    student_a = uuid4()
    student_b = uuid4()
    course_id = uuid4()
    seeded = False

    token = "test-only-" + ("A" * 40)
    headers = {"Authorization": f"Bearer {token}"}
    path = f"/api/v1/courses/{course_id}"

    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", token)
    monkeypatch.setenv(
        "TIMEWISE_DEMO_STUDENT_ID",
        str(student_a),
    )

    try:
        # Create isolated student records.
        with Session(engine) as session:
            with session.begin():
                session.add_all([
                    StudentRecord(id=student_a),
                    StudentRecord(id=student_b),
                ])

        seeded = True

        with TestClient(app) as client:
            # The new student initially has no courses.
            response = client.get(
                "/api/v1/courses",
                headers=headers,
            )
            assert response.status_code == 200
            assert response.json() == []

            # Create a course through the real API.
            created = client.put(
                path,
                headers=headers,
                json={
                    "code": "TEST701",
                    "name": "Capstone Project",
                    "term": "Fall 2026",
                },
            )
            assert created.status_code == 200, created.text
            assert created.json()["id"] == str(course_id)
            assert created.json()["name"] == "Capstone Project"

            # A subsequent HTTP request reads committed data.
            retrieved = client.get(path, headers=headers)
            assert retrieved.status_code == 200
            assert retrieved.json() == created.json()

            listed = client.get(
                "/api/v1/courses",
                headers=headers,
            )
            assert listed.status_code == 200
            assert listed.json() == [created.json()]

            # Switch the authenticated identity to student B.
            monkeypatch.setenv(
                "TIMEWISE_DEMO_STUDENT_ID",
                str(student_b),
            )

            assert client.get(
                path, headers=headers
            ).status_code == 404

            assert client.get(
                "/api/v1/courses",
                headers=headers,
            ).json() == []

            # Student B cannot overwrite student A's course.
            denied = client.put(
                path,
                headers=headers,
                json={
                    "code": "TEST701",
                    "name": "Unauthorized Update",
                    "term": "Fall 2026",
                },
            )
            assert denied.status_code == 404

            # Restore student A and update the saved course.
            monkeypatch.setenv(
                "TIMEWISE_DEMO_STUDENT_ID",
                str(student_a),
            )

            updated = client.put(
                path,
                headers=headers,
                json={
                    "code": "TEST701",
                    "name": "Advanced Capstone Project",
                    "term": "Fall 2026",
                },
            )
            assert updated.status_code == 200, updated.text

            # Verify the update persisted.
            final = client.get(path, headers=headers)
            assert final.status_code == 200
            assert final.json() == updated.json()
            assert (
                final.json()["name"]
                == "Advanced Capstone Project"
            )

    finally:
        try:
            if seeded:
                # Remove only records created by this test.
                with engine.begin() as connection:
                    connection.execute(
                        delete(CourseRecord).where(
                            CourseRecord.id == course_id
                        )
                    )
                    connection.execute(
                        delete(StudentRecord).where(
                            StudentRecord.id.in_([
                                student_a,
                                student_b,
                            ])
                        )
                    )
        finally:
            engine.dispose()
