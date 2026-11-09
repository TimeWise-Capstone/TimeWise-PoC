
"""Tests for persistent student records."""

from uuid import uuid4

from app.infrastructure.database import (
    create_database_engine,
    create_session_factory,
)
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.orm_base import Base


def test_student_record_survives_new_database_session():
    engine = create_database_engine(
        "sqlite+pysqlite:///:memory:"
    )

    try:
        Base.metadata.create_all(engine)
        session_factory = create_session_factory(engine)
        student_id = uuid4()

        # First session: save the student.
        with session_factory() as session:
            session.add(StudentRecord(id=student_id))
            session.commit()

        # Second session: retrieve the saved student.
        with session_factory() as session:
            saved_student = session.get(StudentRecord, student_id)

            assert saved_student is not None
            assert saved_student.id == student_id
    finally:
        engine.dispose()
