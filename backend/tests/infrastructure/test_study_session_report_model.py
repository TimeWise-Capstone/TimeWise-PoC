"""SQLite-only tests for FA2 historical session reports."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.infrastructure.models import assessment  # noqa: F401
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionBlockRecord,
    StudyPlanRevisionRecord,
)
from app.infrastructure.models.study_session_report import (
    StudySessionReportRecord,
)
from app.infrastructure.orm_base import Base


def utc(hour: int) -> datetime:
    return datetime(2026, 11, 23, hour, tzinfo=timezone.utc)


@pytest.fixture
def database():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enforce_foreign_keys(dbapi_connection, _):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    try:
        Base.metadata.create_all(engine)

        student_id = uuid4()
        course_id = uuid4()
        task_id = uuid4()
        plan_id = uuid4()
        block_id = uuid4()
        first_revision_id = uuid4()
        second_revision_id = uuid4()

        with Session(engine) as session:
            session.add(StudentRecord(id=student_id))
            session.flush()

            session.add(
                CourseRecord(
                    id=course_id,
                    student_id=student_id,
                    code="M9301",
                    name="Session Reporting",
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
                    title="Study for Exam",
                    due_at=utc(18),
                    weight_percent=Decimal("30.00"),
                    estimated_effort_minutes=120,
                    remaining_effort_minutes=120,
                    difficulty=3,
                )
            )

            session.add(
                StudyPlanRecord(
                    id=plan_id,
                    student_id=student_id,
                )
            )
            session.flush()

            for number, revision_id in (
                (1, first_revision_id),
                (2, second_revision_id),
            ):
                session.add(
                    StudyPlanRevisionRecord(
                        id=revision_id,
                        plan_id=plan_id,
                        student_id=student_id,
                        revision_number=number,
                        result_snapshot=None,
                        generated_at=utc(10),
                        recorded_at=utc(10),
                    )
                )
                session.flush()

                # Reuse the same block ID across revisions.
                session.add(
                    StudyPlanRevisionBlockRecord(
                        revision_id=revision_id,
                        block_id=block_id,
                        student_id=student_id,
                        task_id=task_id,
                        start_at=utc(11),
                        end_at=utc(12),
                    )
                )

            session.commit()

        yield engine, first_revision_id, second_revision_id, block_id
    finally:
        engine.dispose()


def report(revision_id, block_id, **changes):
    values = dict(
        revision_id=revision_id,
        block_id=block_id,
        outcome="completed",
        planned_minutes=60,
        completed_minutes=60,
        reported_at=utc(13),
        recorded_at=utc(13),
    )
    values.update(changes)
    return StudySessionReportRecord(**values)


def test_unreported_block_has_no_report(database):
    engine, revision_id, _, block_id = database

    with Session(engine) as session:
        assert session.get(
            StudySessionReportRecord,
            (revision_id, block_id),
        ) is None


def test_reports_remain_separate_across_revisions(database):
    engine, first, second, block_id = database

    with Session(engine) as session:
        session.add_all([
            report(first, block_id),
            report(
                second,
                block_id,
                outcome="partially_completed",
                completed_minutes=25,
            ),
        ])
        session.commit()

    with Session(engine) as session:
        old = session.get(
            StudySessionReportRecord,
            (first, block_id),
        )
        new = session.get(
            StudySessionReportRecord,
            (second, block_id),
        )

        assert old is not None
        assert new is not None
        assert old.outcome == "completed"
        assert old.completed_minutes == 60
        assert new.outcome == "partially_completed"
        assert new.completed_minutes == 25


def test_duplicate_report_is_rejected(database):
    engine, revision_id, _, block_id = database

    with Session(engine) as session:
        session.add(report(revision_id, block_id))
        session.commit()

    with Session(engine) as session:
        session.add(report(revision_id, block_id))
        with pytest.raises(IntegrityError):
            session.commit()


def test_unknown_historical_block_is_rejected(database):
    engine, revision_id, _, _ = database

    with Session(engine) as session:
        session.add(report(revision_id, uuid4()))
        with pytest.raises(IntegrityError):
            session.commit()


@pytest.mark.parametrize(
    ("outcome", "planned", "completed"),
    [
        ("completed", 60, 59),
        ("missed", 60, 1),
        ("partially_completed", 60, 0),
        ("partially_completed", 60, 60),
        ("unknown", 60, 0),
        ("completed", 0, 0),
        ("missed", 60, -1),
        ("completed", 60, 61),
    ],
)
def test_invalid_progress_is_rejected(
    database,
    outcome,
    planned,
    completed,
):
    engine, revision_id, _, block_id = database

    with Session(engine) as session:
        session.add(
            report(
                revision_id,
                block_id,
                outcome=outcome,
                planned_minutes=planned,
                completed_minutes=completed,
            )
        )

        with pytest.raises(IntegrityError):
            session.commit()