
"""PostgreSQL integration test for FA2 scheduling input isolation."""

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
from sqlalchemy.orm import Session

from app.infrastructure.database import create_database_engine
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.assessment import AssessmentRecord
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.availability import AvailabilityWindowRecord
from app.infrastructure.models.commitment import CommitmentRecord
from app.infrastructure.repositories.scheduling_inputs_repository import (
    SqlAlchemySchedulingInputsRepository,
)


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_PG_TESTS") != "1",
    reason="Requires the local PostgreSQL integration environment.",
)
def test_scheduling_inputs_are_student_scoped():
    engine = create_database_engine()

    try:
        # Never run against another database.
        if (
            engine.url.drivername != "postgresql+psycopg"
            or engine.url.host != "127.0.0.1"
            or not isolated_url_matches(engine.url, "general")
        ):
            pytest.fail("Expected an explicit isolated PostgreSQL test database.")

        require_isolated_database(engine, "general")

        with engine.connect() as connection:
            transaction = connection.begin()

            student_a, student_b = uuid4(), uuid4()
            course_a, course_b = uuid4(), uuid4()
            assessment_a, assessment_b = uuid4(), uuid4()
            draft_assessment_id = uuid4()

            task_a = uuid4()
            task_b = uuid4()
            task_without_source = uuid4()
            task_wrong_course = uuid4()
            task_wrong_assessment = uuid4()
            task_unconfirmed = uuid4()

            due_at = datetime(
                2026, 11, 20, 17, 0,
                tzinfo=timezone.utc,
            )
            start_at = datetime(
                2026, 11, 20, 9, 0,
                tzinfo=timezone.utc,
            )
            end_at = datetime(
                2026, 11, 20, 12, 0,
                tzinfo=timezone.utc,
            )

            try:
                # Seed records in one session.
                with Session(bind=connection) as session:
                    session.add_all([
                        StudentRecord(id=student_a),
                        StudentRecord(id=student_b),
                    ])
                    session.flush()

                    session.add_all([
                        CourseRecord(
                            id=course_a,
                            student_id=student_a,
                            code="TEST501",
                            name="Student A Course",
                            term="Test Term",
                        ),
                        CourseRecord(
                            id=course_b,
                            student_id=student_b,
                            code="TEST502",
                            name="Student B Course",
                            term="Test Term",
                        ),
                    ])
                    session.flush()

                    def assessment(assessment_id, course_id):
                        return AssessmentRecord(
                            id=assessment_id,
                            course_id=course_id,
                            title="Source Assessment",
                            due_at=due_at,
                            weight_percent=Decimal("25.50"),
                            estimated_effort_minutes=120,
                            difficulty=3,
                            confirmed=True,
                        )


                    session.add_all([
                        assessment(assessment_a, course_a),
                        assessment(assessment_b, course_b),
                        AssessmentRecord(
                            id=draft_assessment_id,
                            course_id=course_a,
                            title="Unconfirmed Assessment",
                            due_at=due_at,
                            weight_percent=Decimal("15"),
                            estimated_effort_minutes=90,
                            difficulty=2,
                            confirmed=False,
                        ),
                    ])

                    session.flush()

                    def task(
                        task_id,
                        student_id,
                        course_id,
                        source_id,
                    ):
                        return AcademicTaskRecord(
                            id=task_id,
                            student_id=student_id,
                            course_id=course_id,
                            source_assessment_id=source_id,
                            title="Scheduling Repository Task",
                            due_at=due_at,
                            weight_percent=Decimal("25.50"),
                            estimated_effort_minutes=120,
                            remaining_effort_minutes=180,
                            difficulty=3,
                        )

                    session.add_all([
                        task(
                            task_a, student_a,
                            course_a, assessment_a,
                        ),
                        task(
                            task_b, student_b,
                            course_b, assessment_b,
                        ),
                        task(
                            task_without_source,
                            student_a, course_a, None,
                        ),
                        # Deliberately inconsistent relationships.
                        task(
                            task_wrong_course,
                            student_a, course_b, None,
                        ),
                        task(
                            task_wrong_assessment,
                            student_a, course_a, assessment_b,
                        ),
                        task(
                            task_unconfirmed,
                            student_a, course_a, draft_assessment_id,
                        ),
                    ])
                    session.flush()

                    session.add_all([
                        AvailabilityWindowRecord(
                            id=uuid4(),
                            student_id=student_a,
                            start_at=start_at,
                            end_at=end_at,
                        ),
                        AvailabilityWindowRecord(
                            id=uuid4(),
                            student_id=student_b,
                            start_at=start_at,
                            end_at=end_at,
                        ),
                        CommitmentRecord(
                            id=uuid4(),
                            student_id=student_a,
                            title="Student A Lecture",
                            start_at=start_at,
                            end_at=end_at,
                            confirmed=True,
                        ),
                        CommitmentRecord(
                            id=uuid4(),
                            student_id=student_b,
                            title="Student B Tentative Event",
                            start_at=start_at,
                            end_at=end_at,
                            confirmed=False,
                        ),
                    ])
                    session.flush()

                # Load everything from a separate session.
                with Session(bind=connection) as session:
                    repository = (
                        SqlAlchemySchedulingInputsRepository(session)
                    )

                    snapshot_a = repository.load_for_student(
                        student_a
                    )
                    snapshot_b = repository.load_for_student(
                        student_b
                    )
                    # Unconfirmed FA1 assessments cannot enter scheduling.
                    assert task_unconfirmed not in {
                        item.id for item in snapshot_a.tasks
                    }

                    # The two students see only valid owned tasks.
                    assert {t.id for t in snapshot_a.tasks} == {
                        task_a,
                        task_without_source,
                    }
                    assert {t.id for t in snapshot_b.tasks} == {
                        task_b,
                    }

                    # Invalid cross-student references are excluded.
                    assert task_wrong_course not in {
                        t.id for t in snapshot_a.tasks
                    }
                    assert task_wrong_assessment not in {
                        t.id for t in snapshot_a.tasks
                    }

                    sourced = next(
                        t for t in snapshot_a.tasks
                        if t.id == task_a
                    )

                    assert sourced.course_id == course_a
                    assert sourced.source_assessment_id == assessment_a
                    assert sourced.weight_percent == Decimal("25.50")
                    assert sourced.estimated_effort_minutes == 120
                    assert sourced.remaining_effort_minutes == 180
                    assert sourced.due_at.utcoffset() is not None

                    unsourced = next(
                        t for t in snapshot_a.tasks
                        if t.id == task_without_source
                    )
                    assert unsourced.source_assessment_id is None

                    # Availability is isolated and timezone-aware.
                    assert len(snapshot_a.availability) == 1
                    assert len(snapshot_b.availability) == 1

                    for owner, snapshot in (
                        (student_a, snapshot_a),
                        (student_b, snapshot_b),
                    ):
                        window = snapshot.availability[0]
                        assert window.student_id == owner
                        assert window.interval.start_at == start_at
                        assert window.interval.end_at == end_at
                        assert window.interval.start_at.utcoffset() is not None

                    # Commitment ownership and confirmation survive.
                    assert len(snapshot_a.commitments) == 1
                    assert len(snapshot_b.commitments) == 1

                    assert snapshot_a.commitments[0].student_id == student_a
                    assert snapshot_a.commitments[0].confirmed is True

                    assert snapshot_b.commitments[0].student_id == student_b
                    assert snapshot_b.commitments[0].confirmed is False

                    # Reading must not cause pending changes.
                    assert not session.new
                    assert not session.dirty

            finally:
                # Remove every test record, even on assertion failure.
                transaction.rollback()

            # Verify temporary students were discarded.
            remaining = connection.scalar(
                text("""
                    SELECT COUNT(*)
                    FROM students
                    WHERE id IN (:student_a, :student_b)
                """),
                {
                    "student_a": student_a,
                    "student_b": student_b,
                },
            )
            assert remaining == 0

    finally:
        engine.dispose()
