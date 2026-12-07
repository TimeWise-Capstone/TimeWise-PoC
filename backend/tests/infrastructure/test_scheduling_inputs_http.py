
"""Real HTTP and PostgreSQL integration for scheduling inputs."""

import os
from uuid import uuid4

import pytest

from tests.infrastructure._postgres_test_safety import (
    isolated_url_matches,
    require_isolated_database,
)
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.main import app
from app.infrastructure.database import create_database_engine
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.availability import AvailabilityWindowRecord
from app.infrastructure.models.commitment import CommitmentRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_block import StudyBlockRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionBlockRecord,
    StudyPlanRevisionRecord,
)
from app.infrastructure.models.study_session_report import (
    StudySessionReportRecord,
)


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_PG_TESTS") != "1",
    reason="Requires local PostgreSQL integration environment.",
)
def test_persistent_student_scheduling_workflow(monkeypatch):
    engine = create_database_engine()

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
    task_id = uuid4()
    window_id = uuid4()
    commitment_id = uuid4()
    plan_id = uuid4()
    seeded = False

    token = "test-only-" + ("A" * 40)
    headers = {"Authorization": f"Bearer {token}"}

    inputs = "/api/v1/scheduling-inputs"
    course_path = f"/api/v1/courses/{course_id}"
    task_path = f"{inputs}/tasks/{task_id}"
    window_path = f"{inputs}/availability/{window_id}"
    commitment_path = f"{inputs}/commitments/{commitment_id}"
    plan_path = f"/api/v1/planning/plans/{plan_id}"

    task_body = {
        "course_id": str(course_id),
        "title": "Capstone Assignment",
        "due_at": "2026-11-12T18:00:00+00:00",
        "weight_percent": "30",
        "estimated_effort_minutes": 120,
        "remaining_effort_minutes": 90,
        "difficulty": 3,
    }

    window_body = {
        "interval": {
            "start_at": "2026-11-12T10:00:00+00:00",
            "end_at": "2026-11-12T13:00:00+00:00",
        }
    }

    commitment_body = {
        "title": "Lecture",
        "interval": {
            "start_at": "2026-11-12T11:00:00+00:00",
            "end_at": "2026-11-12T12:00:00+00:00",
        },
        "confirmed": True,
    }

    plan_body = {
        "evaluated_at": "2026-11-12T09:00:00+00:00",
        "max_block_minutes": 60,
    }

    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", token)
    monkeypatch.setenv(
        "TIMEWISE_DEMO_STUDENT_ID",
        str(student_a),
    )

    try:
        with Session(engine) as session:
            with session.begin():
                session.add_all([
                    StudentRecord(id=student_a),
                    StudentRecord(id=student_b),
                ])

        seeded = True

        with TestClient(app) as client:

            # Create a course using the actual Course API.
            response = client.put(
                course_path,
                headers=headers,
                json={
                    "code": "TEST701",
                    "name": "Capstone Project",
                    "term": "Fall 2026",
                },
            )
            assert response.status_code == 200, response.text

            # Save all three scheduling input types.
            for path, body in (
                (task_path, task_body),
                (window_path, window_body),
                (commitment_path, commitment_body),
            ):
                response = client.put(
                    path,
                    headers=headers,
                    json=body,
                )
                assert response.status_code == 200, (
                    path,
                    response.text,
                )

            # Retrieve saved data through separate HTTP requests.
            for kind, identifier in (
                ("tasks", task_id),
                ("availability", window_id),
                ("commitments", commitment_id),
            ):
                response = client.get(
                    f"{inputs}/{kind}",
                    headers=headers,
                )
                assert response.status_code == 200, response.text
                assert [
                    item["id"] for item in response.json()
                ] == [str(identifier)]

            # Generate and persist a plan from the saved inputs.
            generated = client.put(
                plan_path,
                headers=headers,
                json=plan_body,
            )
            assert generated.status_code == 200, generated.text
            assert generated.json()["blocks"]
            assert all(
                block["task_id"] == str(task_id)
                for block in generated.json()["blocks"]
            )

            # The generated plan survives another HTTP request.
            retrieved = client.get(
                plan_path,
                headers=headers,
            )
            assert retrieved.status_code == 200, retrieved.text
            assert retrieved.json() == generated.json()

            # Move availability later and regenerate the same plan.
            later_window = {
                "interval": {
                    "start_at": "2026-11-12T13:00:00+00:00",
                    "end_at": "2026-11-12T16:00:00+00:00",
                }
            }

            changed = client.put(
                window_path,
                headers=headers,
                json=later_window,
            )
            assert changed.status_code == 200, changed.text

            regenerated = client.put(
                plan_path,
                headers=headers,
                json=plan_body,
            )
            assert regenerated.status_code == 200, regenerated.text
            assert regenerated.json()["blocks"]
            assert regenerated.json()["blocks"] != generated.json()["blocks"]

            final_plan = client.get(
                plan_path,
                headers=headers,
            )
            assert final_plan.status_code == 200
            assert final_plan.json() == regenerated.json()

            # Student B cannot see student A's saved information.
            monkeypatch.setenv(
                "TIMEWISE_DEMO_STUDENT_ID",
                str(student_b),
            )

            for kind in (
                "tasks",
                "availability",
                "commitments",
            ):
                response = client.get(
                    f"{inputs}/{kind}",
                    headers=headers,
                )
                assert response.status_code == 200
                assert response.json() == []

            assert client.get(
                plan_path,
                headers=headers,
            ).status_code == 404

            # Student B cannot overwrite student A's records.
            for path, body in (
                (task_path, task_body),
                (window_path, window_body),
                (commitment_path, commitment_body),
            ):
                denied = client.put(
                    path,
                    headers=headers,
                    json=body,
                )
                assert denied.status_code == 404, (
                    path,
                    denied.text,
                )

    finally:
        try:
            if seeded:
                # Delete only records belonging to this test.
                with engine.begin() as connection:
                    # Plan saves also write revision history (FA2 M9); remove it first.
                    revisions = select(StudyPlanRevisionRecord.id).where(
                        StudyPlanRevisionRecord.plan_id == plan_id
                    )
                    connection.execute(
                        delete(StudySessionReportRecord).where(
                            StudySessionReportRecord.revision_id.in_(revisions)
                        )
                    )
                    connection.execute(
                        delete(StudyPlanRevisionBlockRecord).where(
                            StudyPlanRevisionBlockRecord.revision_id.in_(revisions)
                        )
                    )
                    connection.execute(
                        delete(StudyPlanRevisionRecord).where(
                            StudyPlanRevisionRecord.plan_id == plan_id
                        )
                    )
                    connection.execute(
                        delete(StudyBlockRecord).where(
                            StudyBlockRecord.plan_id == plan_id
                        )
                    )
                    connection.execute(
                        delete(StudyPlanRecord).where(
                            StudyPlanRecord.id == plan_id
                        )
                    )
                    connection.execute(
                        delete(CommitmentRecord).where(
                            CommitmentRecord.id == commitment_id
                        )
                    )
                    connection.execute(
                        delete(AvailabilityWindowRecord).where(
                            AvailabilityWindowRecord.id == window_id
                        )
                    )
                    connection.execute(
                        delete(AcademicTaskRecord).where(
                            AcademicTaskRecord.id == task_id
                        )
                    )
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
