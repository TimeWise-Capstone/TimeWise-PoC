"""Opt-in real-PostgreSQL test for cross-session plan generation locking.

This test must run only in a separate, explicitly named S23 test database.
Never point this at the TimeWise development or production database.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from threading import Condition
from uuid import uuid4

import pytest

from tests.infrastructure._postgres_test_safety import (
    expected_migration_head,
    isolated_url_matches,
    require_isolated_database,
)
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, event, inspect, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.main import create_app
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.availability import AvailabilityWindowRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_block import StudyBlockRecord
from app.infrastructure.models.study_plan import StudyPlanRecord


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_S23_PG_TESTS") != "1",
    reason="Requires explicit isolated S23 PostgreSQL test database.",
)
def test_same_student_simultaneous_plan_generation_is_serialized(monkeypatch):
    """Concurrent HTTP PUTs wait on the student row and both commit safely."""

    database_url = os.environ.get("TIMEWISE_S23_TEST_DATABASE_URL", "")
    if not database_url:
        pytest.fail("TIMEWISE_S23_TEST_DATABASE_URL must be set explicitly.")

    parsed = make_url(database_url)
    if not (
        parsed.drivername == "postgresql+psycopg"
        and parsed.host == "127.0.0.1"
        and isolated_url_matches(parsed, "legacy")
        and parsed.database == "timewise_s23_test"
        and parsed.username == "timewise_s23_test"
    ):
        pytest.fail("Refusing any database other than local timewise_s23_test.")

    # Explicitly keep the real app manager pointed at the isolated database.
    monkeypatch.setenv("TIMEWISE_DATABASE_URL", database_url)
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    token = "s23-test-only-" + "T" * 40
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", token)

    student_id, course_id, task_id = uuid4(), uuid4(), uuid4()
    window_id, plan_id = uuid4(), uuid4()
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(student_id))

    def utc(hour):
        return datetime(2026, 11, 20, hour, tzinfo=timezone.utc)

    engine = create_engine(database_url, pool_pre_ping=True)
    seeded = False
    try:
        require_isolated_database(engine, "legacy")

        required = ["students", "courses", "academic_tasks", "availability_windows",
                    "study_plans", "study_blocks"]
        missing = [name for name in required if not inspect(engine).has_table(name)]
        if missing:
            pytest.fail(
                "Isolated test DB has no complete schema; apply Alembic migrations "
                f"to timewise_s23_test first: {missing}"
            )

        with Session(engine) as session, session.begin():
            session.add(StudentRecord(id=student_id))
            session.flush()
            session.add(CourseRecord(
                id=course_id, student_id=student_id, code="S23T", name="S23 Test",
                term="Test Term",
            ))
            session.flush()
            session.add(AcademicTaskRecord(
                id=task_id, student_id=student_id, course_id=course_id,
                source_assessment_id=None, title="S23 Concurrent Task", due_at=utc(18),
                weight_percent=Decimal("25"), estimated_effort_minutes=120,
                remaining_effort_minutes=120, difficulty=3,
            ))
            session.add(AvailabilityWindowRecord(
                id=window_id, student_id=student_id,
                start_at=utc(9), end_at=utc(12),
            ))
        seeded = True

        application = create_app()
        api_engine = application.state.database_engine_manager.get_engine()
        condition = Condition()
        lock_attempts = 0

        @event.listens_for(api_engine, "before_cursor_execute")
        def record_plan_lock(conn, cursor, statement, parameters, context, executemany):
            nonlocal lock_attempts
            sql = statement.upper()
            if "FOR UPDATE" in sql and "STUDENTS" in sql:
                with condition:
                    lock_attempts += 1
                    condition.notify_all()

        request_path = f"/api/v1/planning/plans/{plan_id}"
        request_kwargs = {
            "headers": {"Authorization": f"Bearer {token}"},
            "json": {"evaluated_at": utc(8).isoformat()},
        }

        with TestClient(application) as client:
            # A separate connection holds the row lock to force overlapping requests.
            with Session(engine) as holder:
                holder.begin()
                holder.execute(
                    select(StudentRecord.id)
                    .where(StudentRecord.id == student_id)
                    .with_for_update()
                ).scalar_one()

                with ThreadPoolExecutor(max_workers=2) as workers:
                    try:
                        first = workers.submit(client.put, request_path, **request_kwargs)
                        second = workers.submit(client.put, request_path, **request_kwargs)
                        with condition:
                            both_attempted = condition.wait_for(
                                lambda: lock_attempts >= 2, timeout=8
                            )
                        assert both_attempted, (
                            "Both API requests must attempt the PostgreSQL row lock."
                        )
                        assert not first.done() and not second.done(), (
                            "Both requests should be blocked while lock is held."
                        )
                    finally:
                        # Always release the blocking lock, even if an assertion fails.
                        holder.commit()
                    results = [first.result(timeout=15), second.result(timeout=15)]

            assert all(response.status_code == 200 for response in results), [
                (response.status_code, response.text) for response in results
            ]
            bodies = [response.json() for response in results]
            assert all(body["plan_id"] == str(plan_id) for body in bodies)
            assert all(body["total_scheduled_minutes"] == 120 for body in bodies)

            saved = client.get(request_path, headers=request_kwargs["headers"])
            assert saved.status_code == 200
            assert saved.json() == bodies[-1]
            assert saved.json()["explanation_available"] is True

            with Session(engine) as session:
                persisted_blocks = session.scalars(
                    select(StudyBlockRecord)
                    .where(StudyBlockRecord.plan_id == plan_id)
                ).all()
            assert len(persisted_blocks) == len(saved.json()["blocks"])

        print("PASS: Original S23 functional assertions completed.")

    finally:
        # Delete only our randomly generated test records in the isolated test DB.
        try:
            if seeded:
                with engine.begin() as conn:
                    conn.execute(delete(StudyBlockRecord).where(StudyBlockRecord.plan_id == plan_id))
                    # Test-only cleanup for the current revision schema.
                    # Restrict every deletion to the synthetic plan owner.
                    from sqlalchemy import text as cleanup_sql

                    fixture_parameters = {
                        "plan_id": plan_id,
                        "student_id": student_id,
                    }

                    owned_revisions = (
                        "SELECT r.id FROM study_plan_revisions r "
                        "JOIN study_plans p ON p.id = r.plan_id "
                        "WHERE p.id = :plan_id AND p.student_id = :student_id"
                    )

                    for child_table in (
                        "study_session_reports",
                        "study_plan_revision_blocks",
                    ):
                        conn.execute(
                            cleanup_sql(
                                f"DELETE FROM {child_table} "
                                f"WHERE revision_id IN ({owned_revisions})"
                            ),
                            fixture_parameters,
                        )

                    conn.execute(
                        cleanup_sql(
                            "DELETE FROM study_plan_revisions "
                            f"WHERE id IN ({owned_revisions})"
                        ),
                        fixture_parameters,
                    )

                    assert conn.execute(
                        cleanup_sql(
                            f"SELECT COUNT(*) FROM ({owned_revisions}) AS remaining"
                        ),
                        fixture_parameters,
                    ).scalar_one() == 0

                    print(
                        "PASS: S23 revision-dependent fixture records removed."
                    )

                    conn.execute(delete(StudyPlanRecord).where(StudyPlanRecord.id == plan_id))
                    conn.execute(delete(AvailabilityWindowRecord).where(AvailabilityWindowRecord.id == window_id))
                    conn.execute(delete(AcademicTaskRecord).where(AcademicTaskRecord.id == task_id))
                    conn.execute(delete(CourseRecord).where(CourseRecord.id == course_id))
                    conn.execute(delete(StudentRecord).where(StudentRecord.id == student_id))
        finally:
            engine.dispose()
