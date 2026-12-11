
"""PostgreSQL integration tests for student-scoped FA2 task writes."""

import os
from dataclasses import replace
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

from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.commitment import Commitment
from app.domain.planning.time_interval import TimeInterval
from app.infrastructure.database import create_database_engine
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.availability import AvailabilityWindowRecord
from app.infrastructure.models.commitment import CommitmentRecord
from app.infrastructure.models.assessment import AssessmentRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.repositories.scheduling_inputs_writer import (
    SqlAlchemySchedulingInputsWriter,
)


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_PG_TESTS") != "1",
    reason="Requires the local PostgreSQL integration environment.",
)
def test_task_writer_enforces_ownership_and_rollback():
    engine = create_database_engine()

    try:
        # Restrict the test to the local development database.
        if (
            engine.url.drivername != "postgresql+psycopg"
            or engine.url.host != "127.0.0.1"
            or not isolated_url_matches(engine.url, "general")
        ):
            pytest.fail("Expected an explicit isolated PostgreSQL test database.")

        require_isolated_database(engine, "general")

        student_a, student_b = uuid4(), uuid4()
        course_a, course_a2, course_b = uuid4(), uuid4(), uuid4()
        assessment_a, assessment_b = uuid4(), uuid4()
        draft_assessment_id = uuid4()
        task_id = uuid4()

        due_at = datetime(
            2026, 11, 20, 17, 0,
            tzinfo=timezone.utc,
        )

        with engine.connect() as connection:
            transaction = connection.begin()

            try:
                with Session(bind=connection) as session:
                    # Create two students.
                    session.add_all([
                        StudentRecord(id=student_a),
                        StudentRecord(id=student_b),
                    ])
                    session.flush()

                    # Student A owns two courses.
                    # Student B owns one different course.
                    session.add_all([
                        CourseRecord(
                            id=course_a,
                            student_id=student_a,
                            code="TEST601",
                            name="Student A Course",
                            term="Test Term",
                        ),
                        CourseRecord(
                            id=course_a2,
                            student_id=student_a,
                            code="TEST602",
                            name="Student A Second Course",
                            term="Test Term",
                        ),
                        CourseRecord(
                            id=course_b,
                            student_id=student_b,
                            code="TEST603",
                            name="Student B Course",
                            term="Test Term",
                        ),
                    ])
                    session.flush()

                    # Create an assessment for each student.
                    for assessment_id, course_id in [
                        (assessment_a, course_a),
                        (assessment_b, course_b),
                    ]:
                        session.add(
                            AssessmentRecord(
                                id=assessment_id,
                                course_id=course_id,
                                title="Test Assessment",
                                due_at=due_at,
                                weight_percent=Decimal("25.50"),
                                estimated_effort_minutes=120,
                                difficulty=3,
                                confirmed=True,
                            )
                        )


                    # An assessment belonging to Student A
                    # that has not yet been confirmed.
                    session.add(
                        AssessmentRecord(
                            id=draft_assessment_id,
                            course_id=course_a,
                            title="Unconfirmed Assignment",
                            due_at=due_at,
                            weight_percent=Decimal("15"),
                            estimated_effort_minutes=90,
                            difficulty=2,
                            confirmed=False,
                        )
                    )

                    session.flush()

                    writer = SqlAlchemySchedulingInputsWriter(session)

                    task = AcademicTask(
                        id=task_id,
                        course_id=course_a,
                        title="Prepare for Exam",
                        due_at=due_at,
                        weight_percent=Decimal("25.50"),
                        estimated_effort_minutes=120,
                        remaining_effort_minutes=90,
                        difficulty=3,
                        source_assessment_id=assessment_a,
                    )

                    # Test 1: Student A creates a valid task.
                    writer.save_task_for_student(student_a, task)

                    session.expire_all()
                    saved = session.get(AcademicTaskRecord, task_id)

                    assert saved is not None
                    assert saved.student_id == student_a
                    assert saved.course_id == course_a
                    assert saved.source_assessment_id == assessment_a
                    assert saved.remaining_effort_minutes == 90

                    # Test 2: Increase remaining effort to 240.
                    updated_task = task.with_remaining_effort(240)

                    writer.save_task_for_student(
                        student_a,
                        updated_task,
                    )

                    session.expire_all()
                    updated = session.get(AcademicTaskRecord, task_id)

                    assert updated is not None
                    assert updated.estimated_effort_minutes == 120
                    assert updated.remaining_effort_minutes == 240

                    # Test 3: Reject creation in another student's course.
                    with pytest.raises(
                        ValueError,
                        match="does not belong to the student",
                    ):
                        writer.save_task_for_student(
                            student_b,
                            replace(task, id=uuid4()),
                        )

                    # Test 4: Reject an assessment from another course.
                    with pytest.raises(
                        ValueError,
                        match="Source assessment",
                    ):
                        writer.save_task_for_student(
                            student_a,
                            replace(
                                task,
                                id=uuid4(),
                                source_assessment_id=assessment_b,
                            ),
                        )

                    # Reject an unconfirmed FA1 assessment,
                    # even when the student owns its course.
                    with pytest.raises(
                        ValueError,
                        match="confirmed",
                    ):
                        writer.save_task_for_student(
                            student_a,
                            replace(
                                task,
                                id=uuid4(),
                                source_assessment_id=draft_assessment_id,
                            ),
                        )

                    # Test 5: Reject takeover of Student A's task.
                    with pytest.raises(
                        ValueError,
                        match="specified student",
                    ):
                        writer.save_task_for_student(
                            student_b,
                            replace(
                                task,
                                course_id=course_b,
                                source_assessment_id=assessment_b,
                            ),
                        )

                    # Test 6: Reject reassignment to another
                    # course, even when Student A owns that course.
                    with pytest.raises(
                        ValueError,
                        match="owning course",
                    ):
                        writer.save_task_for_student(
                            student_a,
                            replace(
                                task,
                                course_id=course_a2,
                                source_assessment_id=None,
                            ),
                        )

                    # Verify rejected updates did not alter ownership.
                    session.expire_all()
                    unchanged = session.get(
                        AcademicTaskRecord,
                        task_id,
                    )

                    assert unchanged is not None
                    assert unchanged.student_id == student_a
                    assert unchanged.course_id == course_a
                    assert unchanged.source_assessment_id == assessment_a
                    assert unchanged.remaining_effort_minutes == 240

                # Test 7: A different session can read the
                # flushed record before the outer transaction ends.
                with Session(bind=connection) as reader:
                    persisted = reader.get(
                        AcademicTaskRecord,
                        task_id,
                    )

                    assert persisted is not None
                    assert persisted.remaining_effort_minutes == 240

            finally:
                # The writer must not commit this transaction.
                transaction.rollback()

        # Test 8: The outer rollback removed the entire fixture.
        with engine.connect() as verification:
            remaining = verification.scalar(
                text("""
                    SELECT COUNT(*)
                    FROM academic_tasks
                    WHERE id = :task_id
                """),
                {"task_id": task_id},
            )

            assert remaining == 0

    finally:
        engine.dispose()


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_PG_TESTS") != "1",
    reason="Requires the local PostgreSQL integration environment.",
)
def test_availability_and_commitment_writer_enforces_ownership():
    engine = create_database_engine()

    try:
        # Only use the local TimeWise development database.
        if (
            engine.url.drivername != "postgresql+psycopg"
            or engine.url.host != "127.0.0.1"
            or not isolated_url_matches(engine.url, "general")
        ):
            pytest.fail("Expected an explicit isolated PostgreSQL test database.")

        require_isolated_database(engine, "general")

        student_a, student_b = uuid4(), uuid4()
        availability_id = uuid4()
        commitment_id = uuid4()

        def utc(hour: int) -> datetime:
            return datetime(
                2026, 11, 20, hour, 0,
                tzinfo=timezone.utc,
            )

        initial_interval = TimeInterval(
            start_at=utc(9),
            end_at=utc(12),
        )

        revised_interval = TimeInterval(
            start_at=utc(10),
            end_at=utc(13),
        )

        with engine.connect() as connection:
            transaction = connection.begin()

            try:
                with Session(bind=connection) as session:
                    session.add_all([
                        StudentRecord(id=student_a),
                        StudentRecord(id=student_b),
                    ])
                    session.flush()

                    writer = SqlAlchemySchedulingInputsWriter(session)

                    availability = AvailabilityWindow(
                        id=availability_id,
                        student_id=student_a,
                        interval=initial_interval,
                    )

                    commitment = Commitment(
                        id=commitment_id,
                        student_id=student_a,
                        title="Computer Science Lecture",
                        interval=initial_interval,
                        confirmed=False,
                    )

                    # 1. Create both records.
                    writer.save_availability_for_student(
                        student_a, availability
                    )
                    writer.save_commitment_for_student(
                        student_a, commitment
                    )

                    session.expire_all()

                    saved_window = session.get(
                        AvailabilityWindowRecord,
                        availability_id,
                    )
                    saved_commitment = session.get(
                        CommitmentRecord,
                        commitment_id,
                    )

                    assert saved_window is not None
                    assert saved_commitment is not None
                    assert saved_window.student_id == student_a
                    assert saved_window.start_at == utc(9)
                    assert saved_window.end_at == utc(12)
                    assert saved_commitment.confirmed is False

                    # 2. Update the student's availability.
                    writer.save_availability_for_student(
                        student_a,
                        replace(
                            availability,
                            interval=revised_interval,
                        ),
                    )

                    # 3. Confirm the existing commitment.
                    writer.save_commitment_for_student(
                        student_a,
                        commitment.confirm(),
                    )

                    session.expire_all()

                    updated_window = session.get(
                        AvailabilityWindowRecord,
                        availability_id,
                    )
                    updated_commitment = session.get(
                        CommitmentRecord,
                        commitment_id,
                    )

                    assert updated_window is not None
                    assert updated_commitment is not None
                    assert updated_window.start_at == utc(10)
                    assert updated_window.end_at == utc(13)
                    assert updated_commitment.confirmed is True

                    # 4. Reject a caller/student mismatch.
                    with pytest.raises(
                        ValueError,
                        match="specified student",
                    ):
                        writer.save_availability_for_student(
                            student_b, availability
                        )

                    with pytest.raises(
                        ValueError,
                        match="specified student",
                    ):
                        writer.save_commitment_for_student(
                            student_b, commitment
                        )

                    # 5. Reject takeover of Student A's records.
                    with pytest.raises(
                        ValueError,
                        match="another student's availability",
                    ):
                        writer.save_availability_for_student(
                            student_b,
                            replace(
                                availability,
                                student_id=student_b,
                            ),
                        )

                    with pytest.raises(
                        ValueError,
                        match="another student's commitment",
                    ):
                        writer.save_commitment_for_student(
                            student_b,
                            replace(
                                commitment,
                                student_id=student_b,
                            ),
                        )

                    # 6. Rejected operations must not alter data.
                    session.expire_all()

                    unchanged_window = session.get(
                        AvailabilityWindowRecord,
                        availability_id,
                    )
                    unchanged_commitment = session.get(
                        CommitmentRecord,
                        commitment_id,
                    )

                    assert unchanged_window.student_id == student_a
                    assert unchanged_window.start_at == utc(10)
                    assert unchanged_commitment.student_id == student_a
                    assert unchanged_commitment.confirmed is True

            finally:
                # Discard all temporary records.
                transaction.rollback()

        # 7. Verify nothing was committed.
        with engine.connect() as verification:
            remaining_windows = verification.scalar(
                text("""
                    SELECT COUNT(*)
                    FROM availability_windows
                    WHERE id = :id
                """),
                {"id": availability_id},
            )

            remaining_commitments = verification.scalar(
                text("""
                    SELECT COUNT(*)
                    FROM commitments
                    WHERE id = :id
                """),
                {"id": commitment_id},
            )

            assert remaining_windows == 0
            assert remaining_commitments == 0

    finally:
        engine.dispose()
