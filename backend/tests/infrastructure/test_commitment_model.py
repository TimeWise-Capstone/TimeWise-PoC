
"""Tests for persistent FA2 student commitments."""

from datetime import datetime, timezone
from uuid import uuid4

from app.infrastructure.database import (
    create_database_engine,
    create_session_factory,
)
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.commitment import CommitmentRecord
from app.infrastructure.orm_base import Base


def test_commitment_persists_and_can_be_confirmed():
    engine = create_database_engine(
        "sqlite+pysqlite:///:memory:"
    )

    try:
        Base.metadata.create_all(engine)
        session_factory = create_session_factory(engine)

        student_id = uuid4()
        commitment_id = uuid4()

        start_at = datetime(
            2026, 11, 20, 10, 0,
            tzinfo=timezone.utc,
        )
        end_at = datetime(
            2026, 11, 20, 12, 0,
            tzinfo=timezone.utc,
        )

        # Session 1: save an initially unconfirmed commitment.
        with session_factory() as session:
            session.add(StudentRecord(id=student_id))
            session.flush()

            session.add(
                CommitmentRecord(
                    id=commitment_id,
                    student_id=student_id,
                    title="Computer Science Lecture",
                    start_at=start_at,
                    end_at=end_at,
                )
            )

            session.commit()

        # Session 2: retrieve and confirm the commitment.
        with session_factory() as session:
            saved = session.get(
                CommitmentRecord,
                commitment_id,
            )

            assert saved is not None
            assert saved.id == commitment_id
            assert saved.student_id == student_id
            assert saved.title == "Computer Science Lecture"

            # The database default should be false.
            assert saved.confirmed is False

            # Confirm the commitment.
            saved.confirmed = True
            session.commit()

        # Session 3: confirm the update persisted.
        with session_factory() as session:
            revised = session.get(
                CommitmentRecord,
                commitment_id,
            )

            assert revised is not None
            assert revised.confirmed is True
            assert revised.student_id == student_id
            assert revised.title == "Computer Science Lecture"

            # SQLite stores these values without timezone metadata.
            assert revised.start_at == start_at.replace(
                tzinfo=None
            )
            assert revised.end_at == end_at.replace(
                tzinfo=None
            )

            assert revised.end_at > revised.start_at

    finally:
        engine.dispose()
