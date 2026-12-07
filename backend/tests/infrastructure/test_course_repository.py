
"""PostgreSQL integration test for student-owned courses."""

import os
from dataclasses import replace
from uuid import uuid4

import pytest

from tests.infrastructure._postgres_test_safety import (
    isolated_url_matches,
    require_isolated_database,
)
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.domain.academic.course import Course
from app.infrastructure.database import create_database_engine
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.repositories.course_repository import (
    SqlAlchemyCourseRepository,
)


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_PG_TESTS") != "1",
    reason="Requires local PostgreSQL integration environment.",
)
def test_course_persistence_and_student_ownership():
    engine = create_database_engine()

    student_a = uuid4()
    student_b = uuid4()
    course_id = uuid4()
    created = False

    try:
        # Never write test records to a remote database.
        if (
            engine.url.drivername != "postgresql+psycopg"
            or engine.url.host != "127.0.0.1"
            or not isolated_url_matches(engine.url, "general")
        ):
            pytest.fail("Expected an explicit isolated PostgreSQL test database.")

        require_isolated_database(engine, "general")

        course = Course(
            id=course_id,
            code="TEST701",
            name="Capstone Project",
            term="Fall 2026",
        )

        # Create student records and save a real course.
        with Session(engine) as session:
            with session.begin():
                session.add_all([
                    StudentRecord(id=student_a),
                    StudentRecord(id=student_b),
                ])
                session.flush()

                repository = SqlAlchemyCourseRepository(session)
                repository.save_for_student(student_a, course)

                assert repository.get_for_student(
                    student_a, course_id
                ) == course

                # Another student cannot read or overwrite it.
                assert repository.get_for_student(
                    student_b, course_id
                ) is None

                with pytest.raises(ValueError):
                    repository.save_for_student(student_b, course)

        created = True

        # A new session must retrieve committed data.
        with Session(engine) as session:
            repository = SqlAlchemyCourseRepository(session)

            assert repository.get_for_student(
                student_a, course_id
            ) == course

            assert repository.list_for_student(
                student_a
            ) == (course,)

            assert repository.list_for_student(
                student_b
            ) == ()

            # Update the original student's course.
            updated = replace(
                course,
                name="Advanced Capstone Project",
            )
            repository.save_for_student(student_a, updated)
            session.commit()

        # Verify the update survived another connection.
        with Session(engine) as session:
            repository = SqlAlchemyCourseRepository(session)

            assert repository.get_for_student(
                student_a, course_id
            ) == updated

            assert repository.get_for_student(
                student_b, course_id
            ) is None

    finally:
        try:
            if created:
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
