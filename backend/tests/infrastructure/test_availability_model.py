
"""Tests for persistent FA2 study availability."""

from datetime import datetime, timezone
from uuid import uuid4

from app.infrastructure.database import (
    create_database_engine,
    create_session_factory,
)
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.availability import (
    AvailabilityWindowRecord,
)
from app.infrastructure.orm_base import Base


def test_availability_window_persists_across_sessions():
    engine = create_database_engine(
        "sqlite+pysqlite:///:memory:"
    )

    try:
        Base.metadata.create_all(engine)
        session_factory = create_session_factory(engine)

        student_id = uuid4()
        availability_id = uuid4()

        start_at = datetime(
            2026, 11, 20, 9, 0,
            tzinfo=timezone.utc,
        )
        end_at = datetime(
            2026, 11, 20, 12, 0,
            tzinfo=timezone.utc,
        )

        # Session 1: save the student and availability.
        with session_factory() as session:
            session.add(StudentRecord(id=student_id))
            session.flush()

            session.add(
                AvailabilityWindowRecord(
                    id=availability_id,
                    student_id=student_id,
                    start_at=start_at,
                    end_at=end_at,
                )
            )
            session.commit()

        # Session 2: retrieve the saved availability.
        with session_factory() as session:
            saved = session.get(
                AvailabilityWindowRecord,
                availability_id,
            )

            assert saved is not None
            assert saved.id == availability_id
            assert saved.student_id == student_id

            # SQLite does not preserve timezone information.
            assert saved.start_at == start_at.replace(
                tzinfo=None
            )
            assert saved.end_at == end_at.replace(
                tzinfo=None
            )

            assert saved.end_at > saved.start_at

    finally:
        engine.dispose()
