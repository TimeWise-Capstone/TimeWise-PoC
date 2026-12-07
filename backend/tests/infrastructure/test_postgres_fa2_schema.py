
"""Optional PostgreSQL integration tests for FA2 scheduling tables."""

import os
from uuid import uuid4

import pytest

from tests.infrastructure._postgres_test_safety import (
    isolated_url_matches,
    require_isolated_database,
)
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.infrastructure.database import create_database_engine


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_PG_TESTS") != "1",
    reason="Requires the local PostgreSQL integration environment.",
)
def test_postgres_fa2_schema_and_constraints():
    engine = create_database_engine()

    try:
        # Do not permit integration-test writes to other databases.
        if (
            engine.url.drivername != "postgresql+psycopg"
            or engine.url.host != "127.0.0.1"
            or not isolated_url_matches(engine.url, "general")
        ):
            pytest.fail("Expected an explicit isolated PostgreSQL test database.")

        require_isolated_database(engine, "general")

        with engine.connect() as connection:
            transaction = connection.begin()

            try:
                student_id = uuid4()
                course_id = uuid4()
                task_id = uuid4()
                plan_id = uuid4()
                commitment_id = uuid4()

                # Create valid reference records.
                connection.execute(
                    text("INSERT INTO students (id) VALUES (:id)"),
                    {"id": student_id},
                )

                connection.execute(
                    text("""
                        INSERT INTO courses
                            (id, student_id, code, name, term)
                        VALUES
                            (:id, :student_id, 'TEST401',
                             'FA2 Integration Test', 'Test Term')
                    """),
                    {
                        "id": course_id,
                        "student_id": student_id,
                    },
                )

                connection.execute(
                    text("""
                        INSERT INTO academic_tasks (
                            id, student_id, course_id, title, due_at,
                            weight_percent, estimated_effort_minutes,
                            remaining_effort_minutes, difficulty
                        )
                        VALUES (
                            :id, :student_id, :course_id,
                            'Valid Test Task',
                            TIMESTAMPTZ '2026-11-20 17:00:00+00',
                            25, 120, 180, 3
                        )
                    """),
                    {
                        "id": task_id,
                        "student_id": student_id,
                        "course_id": course_id,
                    },
                )

                connection.execute(
                    text("""
                        INSERT INTO study_plans (id, student_id)
                        VALUES (:id, :student_id)
                    """),
                    {
                        "id": plan_id,
                        "student_id": student_id,
                    },
                )

                connection.execute(
                    text("""
                        INSERT INTO commitments (
                            id, student_id, title, start_at, end_at
                        )
                        VALUES (
                            :id, :student_id,
                            'M7.4O Integration Test',
                            TIMESTAMPTZ '2026-11-20 05:00:00-05',
                            TIMESTAMPTZ '2026-11-20 07:00:00-05'
                        )
                    """),
                    {
                        "id": commitment_id,
                        "student_id": student_id,
                    },
                )

                # Verify commitment defaults and timezone conversion.
                commitment = connection.execute(
                    text("""
                        SELECT
                            confirmed,
                            start_at = TIMESTAMPTZ
                                '2026-11-20 10:00:00+00'
                                AS correct_start,
                            end_at = TIMESTAMPTZ
                                '2026-11-20 12:00:00+00'
                                AS correct_end
                        FROM commitments
                        WHERE id = :id
                    """),
                    {"id": commitment_id},
                ).one()

                assert commitment.confirmed is False
                assert commitment.correct_start is True
                assert commitment.correct_end is True

                # Remaining effort is allowed to exceed the estimate.
                task = connection.execute(
                    text("""
                        SELECT
                            estimated_effort_minutes,
                            remaining_effort_minutes
                        FROM academic_tasks
                        WHERE id = :id
                    """),
                    {"id": task_id},
                ).one()

                assert task.estimated_effort_minutes == 120
                assert task.remaining_effort_minutes == 180

                # Savepoints isolate expected constraint failures.
                def assert_rejected(sql, parameters, sqlstate):
                    with pytest.raises(IntegrityError) as error:
                        with connection.begin_nested():
                            connection.execute(
                                text(sql),
                                parameters,
                            )

                    assert error.value.orig.sqlstate == sqlstate

                # PostgreSQL 23514 = CHECK constraint violation.
                assert_rejected(
                    """
                    INSERT INTO availability_windows (
                        id, student_id, start_at, end_at
                    )
                    VALUES (
                        :id, :student_id,
                        TIMESTAMPTZ '2026-11-20 12:00:00+00',
                        TIMESTAMPTZ '2026-11-20 11:00:00+00'
                    )
                    """,
                    {"id": uuid4(), "student_id": student_id},
                    "23514",
                )

                assert_rejected(
                    """
                    INSERT INTO academic_tasks (
                        id, student_id, course_id, title, due_at,
                        weight_percent, estimated_effort_minutes,
                        remaining_effort_minutes, difficulty
                    )
                    VALUES (
                        :id, :student_id, :course_id,
                        'Invalid Effort',
                        TIMESTAMPTZ '2026-11-20 17:00:00+00',
                        25, 0, 0, 3
                    )
                    """,
                    {
                        "id": uuid4(),
                        "student_id": student_id,
                        "course_id": course_id,
                    },
                    "23514",
                )

                insert_block = """
                    INSERT INTO study_blocks (
                        id, plan_id, student_id, task_id,
                        start_at, end_at
                    )
                    VALUES (
                        :id, :plan_id, :student_id, :task_id,
                        :start_at, :end_at
                    )
                """

                block_parameters = {
                    "id": uuid4(),
                    "plan_id": plan_id,
                    "student_id": student_id,
                    "task_id": uuid4(),
                    "start_at": "2026-11-20 09:00:00+00",
                    "end_at": "2026-11-20 10:00:00+00",
                }

                # PostgreSQL 23503 = FOREIGN KEY violation.
                assert_rejected(
                    insert_block,
                    block_parameters,
                    "23503",
                )

                assert_rejected(
                    insert_block,
                    {
                        **block_parameters,
                        "id": uuid4(),
                        "task_id": task_id,
                        "start_at": "2026-11-20 12:00:00+00",
                        "end_at": "2026-11-20 11:00:00+00",
                    },
                    "23514",
                )

            finally:
                # Discard all temporary student and scheduling data.
                transaction.rollback()

            remaining = connection.scalar(
                text("""
                    SELECT COUNT(*)
                    FROM commitments
                    WHERE id = :id
                """),
                {"id": commitment_id},
            )
            assert remaining == 0

    finally:
        engine.dispose()
