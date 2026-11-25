"""Opt-in real-PostgreSQL integration test for FA2 adaptive recovery.

This test requires a dedicated disposable database.
Never run against the TimeWise development database.
"""

import os
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.time_interval import TimeInterval
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.availability import AvailabilityWindowRecord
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
from app.main import create_app


pytestmark = pytest.mark.skipif(
    os.environ.get("TIMEWISE_FA2_RECOVERY_PG_TESTS") != "1",
    reason="Requires explicitly isolated FA2 PostgreSQL environment.",
)


EXPECTED = {
    "drivername": "postgresql+psycopg",
    "host": "127.0.0.1",
    "port": 55432,
    "database": "timewise_fa2_recovery_test",
    "username": "timewise_fa2_test",
}


def assert_isolated(engine):
    """Verify URL, actual connection and migrated empty database."""

    for key, value in EXPECTED.items():
        assert getattr(engine.url, key) == value, (
            f"Unsafe PostgreSQL target: {key}"
        )

    with engine.connect() as connection:
        database, role = connection.execute(
            text("SELECT current_database(), current_user")
        ).one()

        assert database == EXPECTED["database"]
        assert role == EXPECTED["username"]

        revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()

        assert revision == "d9e63f2a718b"

        required = (
            "students",
            "courses",
            "academic_tasks",
            "study_plans",
            "study_plan_revisions",
            "study_plan_revision_blocks",
            "study_session_reports",
        )

        for table in required:
            count = connection.execute(
                text(f"SELECT COUNT(*) FROM {table}")
            ).scalar_one()

            assert count == 0, (
                f"Test database must initially be empty: {table}"
            )


def read_immutable_state(engine):
    """Read plan and academic data using a fresh SQL connection.

    Session reports are excluded deliberately because inserting the
    student's report is the single intended application mutation.
    """

    tables = (
        "students",
        "courses",
        "academic_tasks",
        "availability_windows",
        "commitments",
        "study_plans",
        "study_blocks",
        "study_plan_revisions",
        "study_plan_revision_blocks",
    )

    with engine.connect() as connection:
        return {
            table: [
                dict(record)
                for record in connection.execute(
                    text(f"SELECT * FROM {table} ORDER BY 1")
                ).mappings().all()
            ]
            for table in tables
        }


def cleanup_fixture(engine, student, other, course, task, plan):
    """Remove only the generated test fixture's UUID-scoped rows."""

    revisions = select(StudyPlanRevisionRecord.id).where(
        StudyPlanRevisionRecord.plan_id == plan
    )

    with engine.begin() as connection:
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
                StudyPlanRevisionRecord.plan_id == plan
            )
        )

        connection.execute(
            delete(StudyBlockRecord).where(
                StudyBlockRecord.plan_id == plan
            )
        )

        connection.execute(
            delete(StudyPlanRecord).where(
                StudyPlanRecord.id == plan
            )
        )

        connection.execute(
            delete(AvailabilityWindowRecord).where(
                AvailabilityWindowRecord.student_id == student
            )
        )

        connection.execute(
            delete(AcademicTaskRecord).where(
                AcademicTaskRecord.id == task
            )
        )

        connection.execute(
            delete(CourseRecord).where(
                CourseRecord.id == course
            )
        )

        connection.execute(
            delete(StudentRecord).where(
                StudentRecord.id.in_((student, other))
            )
        )


def test_authenticated_reporting_and_recovery_on_postgresql(
    monkeypatch,
):
    """Verify the full authenticated report-to-preview workflow."""

    url_text = os.environ.get(
        "TIMEWISE_FA2_RECOVERY_TEST_DATABASE_URL",
        "",
    )

    assert url_text, "Isolated test database URL is required."

    parsed = make_url(url_text)

    for key, value in EXPECTED.items():
        assert getattr(parsed, key) == value, (
            f"Unsafe test database URL: {key}"
        )

    engine = create_engine(parsed, pool_pre_ping=True)

    try:
        # All identity and migration checks run before SQL writes.
        assert_isolated(engine)

        print(
            "PASS: Isolated database, migration and empty tables verified."
        )

        student, other, course, task, plan = (
            uuid4() for _ in range(5)
        )

        past_availability = uuid4()
        future_availability = uuid4()

        now = datetime.now(timezone.utc).replace(
            second=0,
            microsecond=0,
        )

        initial_evaluation = now - timedelta(hours=4)
        recovery_evaluation = now + timedelta(minutes=5)
        report_time = now - timedelta(minutes=1)

        token = secrets.token_urlsafe(48)
        headers = {"Authorization": f"Bearer {token}"}

        monkeypatch.setenv("TIMEWISE_DATABASE_URL", url_text)
        monkeypatch.setenv(
            "TIMEWISE_ENVIRONMENT",
            "development",
        )
        monkeypatch.setenv(
            "TIMEWISE_AUTH_MODE",
            "local-demo",
        )
        monkeypatch.setenv(
            "TIMEWISE_DEMO_STUDENT_ID",
            str(student),
        )
        monkeypatch.setenv(
            "TIMEWISE_DEMO_TOKEN",
            token,
        )

        try:
            # ------------------------------------------------
            # A. Seed a real student and scheduling inputs
            # ------------------------------------------------

            with engine.begin() as connection:
                with Session(bind=connection) as session:
                    session.add_all([
                        StudentRecord(id=student),
                        StudentRecord(id=other),
                    ])
                    session.flush()

                    session.add(
                        CourseRecord(
                            id=course,
                            student_id=student,
                            code="FA2PG901",
                            name="Isolated Adaptive Recovery",
                            term="Test Term",
                        )
                    )
                    session.flush()

                    writer = SqlAlchemySchedulingInputsWriter(
                        session
                    )

                    writer.save_task_for_student(
                        student,
                        AcademicTask(
                            id=task,
                            course_id=course,
                            title="Recover a study session",
                            due_at=now + timedelta(days=2),
                            weight_percent=Decimal("25"),
                            estimated_effort_minutes=180,
                            remaining_effort_minutes=180,
                            difficulty=3,
                        ),
                    )

                    writer.save_availability_for_student(
                        student,
                        AvailabilityWindow(
                            id=past_availability,
                            student_id=student,
                            interval=TimeInterval(
                                now - timedelta(hours=2),
                                now - timedelta(hours=1),
                            ),
                        ),
                    )

                    writer.save_availability_for_student(
                        student,
                        AvailabilityWindow(
                            id=future_availability,
                            student_id=student,
                            interval=TimeInterval(
                                now + timedelta(hours=1),
                                now + timedelta(hours=5),
                            ),
                        ),
                    )

            print("PASS: Academic inputs persisted in PostgreSQL.")

            # ------------------------------------------------
            # B. Generate an authenticated, persisted plan
            # ------------------------------------------------

            with TestClient(create_app()) as client:
                plan_path = (
                    f"/api/v1/planning/plans/{plan}"
                )

                unauthenticated = client.get(plan_path)

                assert unauthenticated.status_code == 401

                generation = client.put(
                    plan_path,
                    headers=headers,
                    json={
                        "evaluated_at":
                            initial_evaluation.isoformat(),
                    },
                )

                assert generation.status_code == 200, (
                    generation.text
                )

                generated = generation.json()

                assert generated["plan_id"] == str(plan)
                assert generated["total_scheduled_minutes"] == 180

                blocks = generated["blocks"]

                assert len(blocks) == 3, blocks

                past = [
                    block
                    for block in blocks
                    if datetime.fromisoformat(
                        block["interval"]["end_at"]
                    ) <= now
                ]

                future = [
                    block
                    for block in blocks
                    if datetime.fromisoformat(
                        block["interval"]["start_at"]
                    ) > now
                ]

                assert len(past) == 1, blocks
                assert len(future) == 2, blocks

                print(
                    "PASS: Authenticated generation saved "
                    "three study blocks."
                )

                # --------------------------------------------
                # C. Retrieve the historical revision
                # --------------------------------------------

                revisions_response = client.get(
                    f"{plan_path}/revisions",
                    headers=headers,
                )

                assert revisions_response.status_code == 200, (
                    revisions_response.text
                )

                revisions = revisions_response.json()["revisions"]

                assert len(revisions) == 1

                revision_id = revisions[0]["revision_id"]

                assert revisions[0]["revision_number"] == 1

                immutable_before = read_immutable_state(
                    engine
                )

                preview_path = (
                    "/api/v1/planning/revisions/"
                    f"{revision_id}/recovery/preview"
                )

                preview_request = {
                    "evaluated_at":
                        recovery_evaluation.isoformat(),
                    "max_block_minutes": 60,
                }

                # --------------------------------------------
                # D. Unreported past session needs review
                # --------------------------------------------

                before_report = client.post(
                    preview_path,
                    headers=headers,
                    json=preview_request,
                )

                assert before_report.status_code == 200, (
                    before_report.text
                )

                initial_preview = before_report.json()

                assert initial_preview["status"] == "needs_review"
                assert initial_preview["can_propose_blocks"] is False
                assert not initial_preview["proposed_blocks"]
                assert initial_preview["review_reasons"]

                assert (
                    read_immutable_state(engine)
                    == immutable_before
                )

                print(
                    "PASS: Unreported past session requires "
                    "review without modifying the plan."
                )

                # --------------------------------------------
                # E. Submit a partial-session progress report
                # --------------------------------------------

                block_id = past[0]["id"]

                report_path = (
                    "/api/v1/planning/revisions/"
                    f"{revision_id}/blocks/{block_id}/report"
                )

                payload = {
                    "outcome": "partially_completed",
                    "completed_minutes": 30,
                    "reported_at": report_time.isoformat(),
                }

                saved = client.put(
                    report_path,
                    headers=headers,
                    json=payload,
                )

                assert saved.status_code == 200, saved.text

                assert saved.json()["planned_minutes"] == 60
                assert saved.json()["completed_minutes"] == 30
                assert saved.json()["unfinished_minutes"] == 30

                assert (
                    read_immutable_state(engine)
                    == immutable_before
                )

                # Independently reload from PostgreSQL.
                with Session(engine) as fresh_session:
                    stored = fresh_session.get(
                        StudySessionReportRecord,
                        (UUID(revision_id), UUID(block_id)),
                    )

                    assert stored is not None
                    assert stored.completed_minutes == 30

                retrieved = client.get(
                    report_path,
                    headers=headers,
                )

                assert retrieved.status_code == 200
                assert (
                    retrieved.json()["completed_minutes"]
                    == 30
                )

                report_listing = client.get(
                    (
                        "/api/v1/planning/revisions/"
                        f"{revision_id}/reports"
                    ),
                    headers=headers,
                )

                assert report_listing.status_code == 200

                assert (
                    len(report_listing.json()["reports"])
                    == 1
                )

                print(
                    "PASS: Partial report committed and "
                    "retrieved through a new database session."
                )

                # --------------------------------------------
                # F. Test idempotence and conflict protection
                # --------------------------------------------

                repeated = client.put(
                    report_path,
                    headers=headers,
                    json=payload,
                )

                assert repeated.status_code == 200
                assert repeated.json() == saved.json()

                conflict = client.put(
                    report_path,
                    headers=headers,
                    json={
                        **payload,
                        "outcome": "completed",
                        "completed_minutes": 60,
                    },
                )

                assert conflict.status_code == 409

                with engine.connect() as connection:
                    count = connection.execute(
                        text(
                            "SELECT COUNT(*) "
                            "FROM study_session_reports"
                        )
                    ).scalar_one()

                assert count == 1

                print(
                    "PASS: Exact retry is idempotent; "
                    "conflicting retry rejected."
                )

                # --------------------------------------------
                # G. Calculate recovery from persisted progress
                # --------------------------------------------

                recovered = client.post(
                    preview_path,
                    headers=headers,
                    json=preview_request,
                )

                assert recovered.status_code == 200, (
                    recovered.text
                )

                recovery = recovered.json()

                assert recovery["status"] == "ready", recovery
                assert recovery["can_propose_blocks"] is True
                assert recovery["source_revision_id"] == revision_id
                assert recovery["source_plan_id"] == str(plan)
                assert recovery["unallocated_minutes"] == 0

                protected_ids = {
                    block["id"]
                    for block in recovery["protected_blocks"]
                }

                future_ids = {
                    block["id"]
                    for block in future
                }

                assert protected_ids == future_ids

                proposed_minutes = sum(
                    block["duration_minutes"]
                    for block in recovery["proposed_blocks"]
                )

                assert proposed_minutes == 30, recovery

                allocated_minutes = sum(
                    allocation["allocated_minutes"]
                    for allocation in recovery["allocations"]
                )

                assert allocated_minutes == proposed_minutes

                assert recovery["priorities"]
                assert recovery["task_balances"]

                assert (
                    read_immutable_state(engine)
                    == immutable_before
                )

                # A second preview must still be non-mutating.
                again = client.post(
                    preview_path,
                    headers=headers,
                    json=preview_request,
                )

                assert again.status_code == 200

                assert (
                    read_immutable_state(engine)
                    == immutable_before
                )

                print(
                    "PASS: Recovery proposes 30 minutes "
                    "and protects two future sessions."
                )

                print(
                    "PASS: Repeated previews do not modify "
                    "the saved plan, tasks, or revision history."
                )

                # --------------------------------------------
                # H. Student ownership isolation
                # --------------------------------------------

                monkeypatch.setenv(
                    "TIMEWISE_DEMO_STUDENT_ID",
                    str(other),
                )

                foreign_report = client.get(
                    report_path,
                    headers=headers,
                )

                foreign_preview = client.post(
                    preview_path,
                    headers=headers,
                    json=preview_request,
                )

                assert foreign_report.status_code == 404
                assert foreign_preview.status_code == 404

                monkeypatch.setenv(
                    "TIMEWISE_DEMO_STUDENT_ID",
                    str(student),
                )

                print(
                    "PASS: Foreign student cannot read "
                    "reports or recovery proposals."
                )

        finally:
            # Clean only the UUID-scoped fixture.
            cleanup_fixture(
                engine,
                student,
                other,
                course,
                task,
                plan,
            )

            with engine.connect() as connection:
                assert connection.execute(
                    text(
                        "SELECT COUNT(*) "
                        "FROM study_session_reports"
                    )
                ).scalar_one() == 0

                assert connection.execute(
                    text(
                        "SELECT COUNT(*) "
                        "FROM study_plans"
                    )
                ).scalar_one() == 0

                assert connection.execute(
                    text(
                        "SELECT COUNT(*) "
                        "FROM students"
                    )
                ).scalar_one() == 0

            print(
                "PASS: Isolated fixture removed; "
                "migrated database schema retained."
            )

    finally:
        engine.dispose()
