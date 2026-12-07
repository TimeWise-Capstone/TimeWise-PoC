
"""Optional PostgreSQL schema integration tests."""

import os
from datetime import datetime, timezone
from decimal import Decimal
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
def test_postgres_assessment_constraints_and_defaults():
    engine = create_database_engine()

    try:
        # Never run this test against a remote or production database.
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

                connection.execute(
                    text("INSERT INTO students (id) VALUES (:id)"),
                    {"id": student_id},
                )

                connection.execute(
                    text("""
                        INSERT INTO courses
                            (id, student_id, code, name, term)
                        VALUES
                            (:id, :student_id, 'TEST101',
                             'Integration Test', 'Test Term')
                    """),
                    {"id": course_id, "student_id": student_id},
                )

                insert_assessment = text("""
                    INSERT INTO assessments (
                        id, course_id, title, due_at,
                        weight_percent, estimated_effort_minutes,
                        difficulty
                    )
                    VALUES (
                        :id, :course_id, :title, :due_at,
                        :weight, :minutes, :difficulty
                    )
                """)

                values = {
                    "id": uuid4(),
                    "course_id": course_id,
                    "title": "PostgreSQL Test Assessment",
                    "due_at": datetime(
                        2026, 11, 20, 17, 0, tzinfo=timezone.utc
                    ),
                    "weight": Decimal("25.50"),
                    "minutes": 180,
                    "difficulty": 3,
                }

                connection.execute(insert_assessment, values)

                saved = connection.execute(
                    text("""
                        SELECT confirmed, weight_percent,
                               due_at AT TIME ZONE 'UTC'
                        FROM assessments
                        WHERE id = :id
                    """),
                    {"id": values["id"]},
                ).one()

                assert saved.confirmed is False
                assert saved.weight_percent == Decimal("25.50")
                assert saved[2] == datetime(2026, 11, 20, 17, 0)

                invalid_cases = [
                    ({"course_id": uuid4()}, "23503"),
                    ({"difficulty": 6}, "23514"),
                    ({"minutes": 0}, "23514"),
                    ({"weight": Decimal("101")}, "23514"),
                    ({"title": "   "}, "23514"),
                ]

                for changes, expected_state in invalid_cases:
                    savepoint = connection.begin_nested()

                    try:
                        with pytest.raises(IntegrityError) as error:
                            connection.execute(
                                insert_assessment,
                                {
                                    **values,
                                    "id": uuid4(),
                                    **changes,
                                },
                            )

                        assert error.value.orig.sqlstate == expected_state
                    finally:
                        savepoint.rollback()

            finally:
                # All inserted records are discarded.
                transaction.rollback()
    finally:
        engine.dispose()
