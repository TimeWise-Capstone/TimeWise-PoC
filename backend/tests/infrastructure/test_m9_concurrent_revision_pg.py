
"""Opt-in M9 concurrency test; disposable PostgreSQL only."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from threading import Condition
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.main import create_app
from app.infrastructure.models import assessment  # noqa: F401
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.availability import AvailabilityWindowRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_block import StudyBlockRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionBlockRecord,
    StudyPlanRevisionRecord,
)


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_M9_PG_TESTS") != "1",
    reason="Requires disposable M9 PostgreSQL.",
)
def test_concurrent_generation_serializes_history(monkeypatch):
    database_url = os.environ.get("TIMEWISE_M9_TEST_DATABASE_URL", "")

    if not database_url or database_url != os.environ.get(
        "TIMEWISE_DATABASE_URL"
    ):
        pytest.fail("Dedicated M9 database URL must match application URL.")

    parsed = make_url(database_url)

    if not (
        parsed.drivername == "postgresql+psycopg"
        and parsed.host == "127.0.0.1"
        and parsed.port is not None
        and parsed.port != 5432
        and parsed.username == "m9_validation"
        and parsed.database == "m9_validation"
    ):
        pytest.fail("Refusing non-disposable TimeWise database.")

    student_id, course_id, task_id, window_id, plan_id = (
        uuid4() for _ in range(5)
    )

    token = "m9-isolated-test-" + "A" * 40

    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", token)
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(student_id))

    def at(hour):
        return datetime(2026, 11, 24, hour, tzinfo=timezone.utc)

    engine = create_engine(database_url, pool_pre_ping=True)

    try:
        with Session(engine) as session, session.begin():
            session.add(StudentRecord(id=student_id))
            session.flush()

            session.add(
                CourseRecord(
                    id=course_id,
                    student_id=student_id,
                    code="M9CON",
                    name="M9 Concurrent Recovery",
                    term="Test",
                )
            )
            session.flush()

            session.add(
                AcademicTaskRecord(
                    id=task_id,
                    student_id=student_id,
                    course_id=course_id,
                    source_assessment_id=None,
                    title="Concurrent history",
                    due_at=at(18),
                    weight_percent=Decimal("25"),
                    estimated_effort_minutes=120,
                    remaining_effort_minutes=120,
                    difficulty=3,
                )
            )

            session.add(
                AvailabilityWindowRecord(
                    id=window_id,
                    student_id=student_id,
                    start_at=at(9),
                    end_at=at(12),
                )
            )

        app = create_app()
        api_engine = app.state.database_engine_manager.get_engine()

        condition = Condition()
        attempts = 0

        @event.listens_for(api_engine, "before_cursor_execute")
        def observe_student_lock(
            conn, cursor, statement, parameters, context, many
        ):
            nonlocal attempts

            sql = statement.upper()

            if "FOR UPDATE" in sql and "STUDENTS" in sql:
                with condition:
                    attempts += 1
                    condition.notify_all()

        path = f"/api/v1/planning/plans/{plan_id}"

        kwargs = {
            "headers": {"Authorization": f"Bearer {token}"},
            "json": {"evaluated_at": at(8).isoformat()},
        }

        with TestClient(app) as client:
            # Hold the student row lock with an independent session.
            with Session(engine) as holder:
                holder.begin()

                locked_id = holder.scalar(
                    select(StudentRecord.id)
                    .where(StudentRecord.id == student_id)
                    .with_for_update()
                )

                assert locked_id == student_id

                with ThreadPoolExecutor(max_workers=2) as workers:
                    try:
                        first = workers.submit(client.put, path, **kwargs)
                        second = workers.submit(client.put, path, **kwargs)

                        with condition:
                            observed = condition.wait_for(
                                lambda: attempts >= 2,
                                timeout=20,
                            )

                        assert observed, (
                            "Both requests must attempt the student row lock."
                        )

                        assert not first.done() and not second.done(), (
                            "Both requests should wait while the lock is held."
                        )

                    finally:
                        # Release the lock even if an assertion fails.
                        holder.commit()

                    responses = [
                        first.result(timeout=30),
                        second.result(timeout=30),
                    ]

            assert all(
                response.status_code == 200
                for response in responses
            ), [
                (response.status_code, response.text)
                for response in responses
            ]

            assert all(
                response.json()["plan_id"] == str(plan_id)
                and response.json()["total_scheduled_minutes"] == 120
                for response in responses
            )

            latest = client.get(path, headers=kwargs["headers"])

            assert latest.status_code == 200, latest.text
            assert latest.json() in [
                response.json() for response in responses
            ]

        with Session(engine) as session:
            revisions = session.scalars(
                select(StudyPlanRevisionRecord)
                .where(StudyPlanRevisionRecord.plan_id == plan_id)
                .order_by(StudyPlanRevisionRecord.revision_number)
            ).all()

            assert [
                revision.revision_number for revision in revisions
            ] == [1, 2]

            assert all(
                revision.result_snapshot is not None
                and revision.result_snapshot["schema_version"] == 1
                for revision in revisions
            )

            historical = session.scalars(
                select(StudyPlanRevisionBlockRecord).where(
                    StudyPlanRevisionBlockRecord.revision_id.in_(
                        [revision.id for revision in revisions]
                    )
                )
            ).all()

            current = session.scalars(
                select(StudyBlockRecord).where(
                    StudyBlockRecord.plan_id == plan_id
                )
            ).all()

            expected_ids = {
                block["id"]
                for block in latest.json()["blocks"]
            }

            assert len(current) == 2
            assert {
                str(block.id) for block in current
            } == expected_ids

            for revision in revisions:
                revision_blocks = [
                    block
                    for block in historical
                    if block.revision_id == revision.id
                ]

                assert len(revision_blocks) == 2

                assert {
                    str(block.block_id)
                    for block in revision_blocks
                } == expected_ids

    finally:
        engine.dispose()
