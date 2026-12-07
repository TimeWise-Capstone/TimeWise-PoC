
"""HTTP-to-PostgreSQL integration test for persistent FA2 planning."""

import os
from datetime import datetime, timezone
from decimal import Decimal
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
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.commitment import Commitment
from app.domain.planning.time_interval import TimeInterval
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
from app.infrastructure.repositories.scheduling_inputs_writer import (
    SqlAlchemySchedulingInputsWriter,
)


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_PG_TESTS") != "1",
    reason="Requires local PostgreSQL integration environment.",
)
def test_authenticated_http_plan_persists_and_replans(monkeypatch):
    engine = create_database_engine()

    # Never run this integration test against a remote database.
    if (
        engine.url.drivername != "postgresql+psycopg"
        or engine.url.host != "127.0.0.1"
        or not isolated_url_matches(engine.url, "general")
    ):
        engine.dispose()
        pytest.fail("Expected an explicit isolated PostgreSQL test database.")

    require_isolated_database(engine, "general")

    student_id = uuid4()
    other_student_id = uuid4()
    course_id = uuid4()
    task_id = uuid4()
    availability_id = uuid4()
    commitment_id = uuid4()
    plan_id = uuid4()

    token = "test-only-" + ("A" * 40)
    headers = {"Authorization": f"Bearer {token}"}
    path = f"/api/v1/planning/plans/{plan_id}"

    def utc(hour, minute=0):
        return datetime(
            2026, 11, 20, hour, minute,
            tzinfo=timezone.utc,
        )

    def intervals(response_body):
        return [
            (
                datetime.fromisoformat(
                    block["interval"]["start_at"]
                ),
                datetime.fromisoformat(
                    block["interval"]["end_at"]
                ),
            )
            for block in response_body["blocks"]
        ]

    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", token)
    monkeypatch.setenv(
        "TIMEWISE_DEMO_STUDENT_ID",
        str(student_id),
    )

    request_body = {
        "evaluated_at": utc(8).isoformat(),
    }

    try:
        # Seed actual PostgreSQL data for two distinct students.
        with engine.begin() as connection:
            with Session(bind=connection) as session:
                session.add_all([
                    StudentRecord(id=student_id),
                    StudentRecord(id=other_student_id),
                ])
                session.flush()

                session.add(
                    CourseRecord(
                        id=course_id,
                        student_id=student_id,
                        code="TEST901",
                        name="HTTP Planning Course",
                        term="Test Term",
                    )
                )
                session.flush()

                writer = SqlAlchemySchedulingInputsWriter(session)

                writer.save_task_for_student(
                    student_id,
                    AcademicTask(
                        id=task_id,
                        course_id=course_id,
                        title="Prepare for Exam",
                        due_at=utc(17),
                        weight_percent=Decimal("25"),
                        estimated_effort_minutes=150,
                        remaining_effort_minutes=150,
                        difficulty=3,
                    ),
                )

                writer.save_availability_for_student(
                    student_id,
                    AvailabilityWindow(
                        id=availability_id,
                        student_id=student_id,
                        interval=TimeInterval(
                            utc(9), utc(13)
                        ),
                    ),
                )

                writer.save_commitment_for_student(
                    student_id,
                    Commitment(
                        id=commitment_id,
                        student_id=student_id,
                        title="Morning Lecture",
                        interval=TimeInterval(
                            utc(10), utc(11)
                        ),
                        confirmed=True,
                    ),
                )

        with TestClient(app) as client:
            # An unauthenticated student cannot read the plan.
            assert client.get(path).status_code == 401

            # The plan does not exist until generated.
            assert client.get(
                path, headers=headers
            ).status_code == 404

            # Generate and commit through the actual API.
            generated = client.put(
                path,
                headers=headers,
                json=request_body,
            )

            assert generated.status_code == 200, generated.text
            first = generated.json()

            assert first["plan_id"] == str(plan_id)
            assert first["total_scheduled_minutes"] == 150

            assert intervals(first) == [
                (utc(9), utc(10)),
                (utc(11), utc(12)),
                (utc(12), utc(12, 30)),
            ]

            # A separate HTTP request must retrieve the saved plan.
            retrieved = client.get(
                path,
                headers=headers,
            )

            assert retrieved.status_code == 200
            assert retrieved.json() == first

            # The other authenticated student cannot access it.
            monkeypatch.setenv(
                "TIMEWISE_DEMO_STUDENT_ID",
                str(other_student_id),
            )

            assert client.get(
                path, headers=headers
            ).status_code == 404

            assert client.put(
                path,
                headers=headers,
                json=request_body,
            ).status_code == 404

            # Return to the original student.
            monkeypatch.setenv(
                "TIMEWISE_DEMO_STUDENT_ID",
                str(student_id),
            )

            # Change availability in PostgreSQL.
            with engine.begin() as connection:
                with Session(bind=connection) as session:
                    writer = SqlAlchemySchedulingInputsWriter(
                        session
                    )

                    writer.save_availability_for_student(
                        student_id,
                        AvailabilityWindow(
                            id=availability_id,
                            student_id=student_id,
                            interval=TimeInterval(
                                utc(13), utc(16)
                            ),
                        ),
                    )

            # Regenerate the existing plan through HTTP.
            regenerated = client.put(
                path,
                headers=headers,
                json=request_body,
            )

            assert regenerated.status_code == 200, regenerated.text
            revised = regenerated.json()

            assert revised["plan_id"] == str(plan_id)
            assert revised["total_scheduled_minutes"] == 150

            assert intervals(revised) == [
                (utc(13), utc(14)),
                (utc(14), utc(15)),
                (utc(15), utc(15, 30)),
            ]

            old_ids = {block["id"] for block in first["blocks"]}
            new_ids = {block["id"] for block in revised["blocks"]}

            assert old_ids.isdisjoint(new_ids)

            # A subsequent request reads the regenerated plan.
            restored = client.get(
                path,
                headers=headers,
            )

            assert restored.status_code == 200
            assert restored.json() == revised

    finally:
        # Remove only this test's records, including on failure.
        try:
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
                        AvailabilityWindowRecord.id == availability_id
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
                            student_id,
                            other_student_id,
                        ])
                    )
                )
        finally:
            engine.dispose()
