
"""Tests for persistent FA2 academic scheduling tasks."""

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
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.orm_base import Base


def test_academic_task_persists_and_remaining_effort_can_increase():
    engine = create_database_engine(
        "sqlite+pysqlite:///:memory:"
    )

    try:
        Base.metadata.create_all(engine)
        session_factory = create_session_factory(engine)

        student_id = uuid4()
        course_id = uuid4()
        task_id = uuid4()

        due_at = datetime(
            2026, 11, 20, 17, 0,
            tzinfo=timezone.utc,
        )

        # Session 1: create a student, course, and scheduling task.
        with session_factory() as session:
            session.add(StudentRecord(id=student_id))
            session.flush()

            session.add(
                CourseRecord(
                    id=course_id,
                    student_id=student_id,
                    code="TEST201",
                    name="Scheduling Persistence Test",
                    term="Test Term",
                )
            )
            session.flush()

            session.add(
                AcademicTaskRecord(
                    id=task_id,
                    student_id=student_id,
                    course_id=course_id,
                    source_assessment_id=None,
                    title="Study for Assessment",
                    due_at=due_at,
                    weight_percent=Decimal("25.50"),
                    estimated_effort_minutes=180,
                    remaining_effort_minutes=120,
                    difficulty=3,
                )
            )

            session.commit()

        # Session 2: retrieve the task and revise remaining effort.
        with session_factory() as session:
            saved = session.get(AcademicTaskRecord, task_id)

            assert saved is not None
            assert saved.student_id == student_id
            assert saved.course_id == course_id
            assert saved.source_assessment_id is None
            assert saved.title == "Study for Assessment"
            assert saved.weight_percent == Decimal("25.50")
            assert saved.estimated_effort_minutes == 180
            assert saved.remaining_effort_minutes == 120

            # Remaining effort may exceed the original estimate.
            saved.remaining_effort_minutes = 240
            session.commit()

        # Session 3: verify the revision persisted.
        with session_factory() as session:
            revised = session.get(AcademicTaskRecord, task_id)

            assert revised is not None
            assert revised.estimated_effort_minutes == 180
            assert revised.remaining_effort_minutes == 240
            assert revised.student_id == student_id
            assert revised.course_id == course_id

    finally:
        engine.dispose()
