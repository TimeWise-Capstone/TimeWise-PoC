
"""Tests for persistent academic course records."""

from uuid import uuid4

from app.infrastructure.database import (
    create_database_engine,
    create_session_factory,
)
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.orm_base import Base


def test_course_record_survives_new_database_session():
    engine = create_database_engine(
        "sqlite+pysqlite:///:memory:"
    )

    try:
        Base.metadata.create_all(engine)
        session_factory = create_session_factory(engine)

        student_id = uuid4()
        course_id = uuid4()

        # First session: create the student and their course.
        with session_factory() as session:
            session.add(StudentRecord(id=student_id))

            session.add(
                CourseRecord(
                    id=course_id,
                    student_id=student_id,
                    code="INFO 47546",
                    name="Theory of Computation",
                    term="Fall 2026",
                )
            )

            session.commit()

        # Second session: retrieve the saved course.
        with session_factory() as session:
            saved_course = session.get(CourseRecord, course_id)

            assert saved_course is not None
            assert saved_course.id == course_id
            assert saved_course.student_id == student_id
            assert saved_course.code == "INFO 47546"
            assert saved_course.name == "Theory of Computation"
            assert saved_course.term == "Fall 2026"

    finally:
        engine.dispose()
