
"""PostgreSQL integration tests for the FA1 assessment repository."""

import os
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4
from dataclasses import replace

import pytest

from tests.infrastructure._postgres_test_safety import (
    isolated_url_matches,
    require_isolated_database,
)
from sqlalchemy.orm import Session

from app.application.intake.assessment_service import (
    AssessmentNotFound,
    AssessmentService,
)
from app.infrastructure.database import create_database_engine
from app.infrastructure.models.assessment import AssessmentRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.repositories.assessment_repository import (
    SqlAlchemyAssessmentRepository,
)


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_PG_TESTS") != "1",
    reason="Requires the local PostgreSQL integration environment.",
)
def test_repository_enforces_student_ownership():
    engine = create_database_engine()

    try:
        # Protect non-development databases from test writes.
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
                with Session(bind=connection) as session:
                    student_a, student_b = uuid4(), uuid4()
                    course_a, course_b = uuid4(), uuid4()
                    assessment_a, assessment_b = uuid4(), uuid4()

                    session.add_all([
                        StudentRecord(id=student_a),
                        StudentRecord(id=student_b),
                    ])
                    session.flush()

                    session.add_all([
                        CourseRecord(
                            id=course_a,
                            student_id=student_a,
                            code="TEST101",
                            name="Student A Course",
                            term="Test Term",
                        ),
                        CourseRecord(
                            id=course_b,
                            student_id=student_b,
                            code="TEST102",
                            name="Student B Course",
                            term="Test Term",
                        ),
                    ])
                    session.flush()

                    for assessment_id, course_id in [
                        (assessment_a, course_a),
                        (assessment_b, course_b),
                    ]:
                        session.add(
                            AssessmentRecord(
                                id=assessment_id,
                                course_id=course_id,
                                title="Repository Test Assessment",
                                due_at=datetime(
                                    2026, 11, 20, 17,
                                    tzinfo=timezone.utc,
                                ),
                                weight_percent=Decimal("25.50"),
                                estimated_effort_minutes=180,
                                difficulty=3,
                                confirmed=False,
                            )
                        )

                    session.flush()
                    session.expunge_all()

                    repository = SqlAlchemyAssessmentRepository(session)

                    # Each student sees only their own assessment.
                    owned = repository.get_for_student(
                        student_a, assessment_a
                    )
                    assert owned is not None
                    assert owned.id == assessment_a
                    assert owned.weight_percent == Decimal("25.50")
                    assert owned.due_at.utcoffset() is not None
                    # Even the assessment owner cannot reassign it
                    # to another student's course.
                    with pytest.raises(ValueError, match="owning course"):
                        repository.save_for_student(
                            student_a,
                            replace(owned, course_id=course_b),
                        )

                    # The original course relationship remains intact.
                    unchanged = repository.get_for_student(
                        student_a, assessment_a
                    )
                    assert unchanged is not None
                    assert unchanged.course_id == course_a


                    assert repository.get_for_student(
                        student_b, assessment_a
                    ) is None

                    assert [
                        item.id
                        for item in repository.list_for_student(student_a)
                    ] == [assessment_a]

                    assert [
                        item.id
                        for item in repository.list_for_student(student_b)
                    ] == [assessment_b]

                    # Another student cannot modify the assessment.
                    with pytest.raises(LookupError):
                        repository.save_for_student(
                            student_b, owned.confirm()
                        )

                    service = AssessmentService(repository)

                    with pytest.raises(AssessmentNotFound):
                        service.confirm_assessment(
                            student_b, assessment_a
                        )

                    # The owner can confirm the assessment.
                    confirmed = service.confirm_assessment(
                        student_a, assessment_a
                    )
                    assert confirmed.confirmed is True

                    # Verify the database received the change.
                    session.expire_all()
                    saved = session.get(
                        AssessmentRecord, assessment_a
                    )
                    assert saved.confirmed is True

                    # Planning receives only confirmed owned work.
                    assert service.confirmed_for_planning(
                        student_a
                    ) == (confirmed,)

                    assert service.confirmed_for_planning(
                        student_b
                    ) == ()

            finally:
                # Discard every temporary test record.
                transaction.rollback()
    finally:
        engine.dispose()
