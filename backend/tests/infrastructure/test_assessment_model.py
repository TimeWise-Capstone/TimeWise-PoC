
"""Tests for persistent academic assessment records."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from app.infrastructure.database import (
    create_database_engine,
    create_session_factory,
)
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.assessment import AssessmentRecord
from app.infrastructure.orm_base import Base


def test_assessment_persists_and_confirmation_can_change():
    engine = create_database_engine(
        "sqlite+pysqlite:///:memory:"
    )

    try:
        Base.metadata.create_all(engine)
        session_factory = create_session_factory(engine)

        student_id = uuid4()
        course_id = uuid4()
        assessment_id = uuid4()

        # Session 1: create a student, course, and assessment.
        with session_factory() as session:
            session.add(StudentRecord(id=student_id))

            session.add(
                CourseRecord(
                    id=course_id,
                    student_id=student_id,
                    code="CS101",
                    name="Introduction to Programming",
                    term="Fall 2026",
                )
            )

            session.add(
                AssessmentRecord(
                    id=assessment_id,
                    course_id=course_id,
                    title="Programming Assignment",
                    due_at=datetime(
                        2026, 11, 20, 17, 0,
                        tzinfo=timezone.utc,
                    ),
                    weight_percent=Decimal("25.5"),
                    estimated_effort_minutes=180,
                    difficulty=3,
                )
            )

            session.commit()

        # Session 2: retrieve the assessment and confirm it.
        with session_factory() as session:
            saved = session.get(
                AssessmentRecord,
                assessment_id,
            )

            assert saved is not None
            assert saved.course_id == course_id
            assert saved.title == "Programming Assignment"
            assert saved.weight_percent == Decimal("25.5")
            assert saved.estimated_effort_minutes == 180
            assert saved.difficulty == 3
            assert saved.confirmed is False

            saved.confirmed = True
            session.commit()

        # Session 3: verify the confirmation was saved.
        with session_factory() as session:
            confirmed = session.get(
                AssessmentRecord,
                assessment_id,
            )

            assert confirmed is not None
            assert confirmed.confirmed is True
            assert confirmed.course_id == course_id

    finally:
        engine.dispose()
