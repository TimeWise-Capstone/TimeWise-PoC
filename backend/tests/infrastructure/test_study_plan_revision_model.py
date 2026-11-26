
"""M9.2B SQLite-only tests for historical plan-revision ORM mappings."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

# Register the existing dependent SQLAlchemy tables.
from app.infrastructure.models import (  # noqa: F401
    academic_task,
    assessment,
    course,
    student,
    study_plan,
)
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionBlockRecord,
    StudyPlanRevisionRecord,
)
from app.infrastructure.orm_base import Base


def utc(hour: int) -> datetime:
    return datetime(2026, 11, 24, hour, tzinfo=timezone.utc)


def seed(session: Session):
    student_id, course_id, task_id, plan_id = (
        uuid4() for _ in range(4)
    )

    session.add(StudentRecord(id=student_id))
    session.flush()

    session.add(
        CourseRecord(
            id=course_id,
            student_id=student_id,
            code="M9201",
            name="Recovery History",
            term="Fall 2026",
        )
    )
    session.flush()

    session.add(
        AcademicTaskRecord(
            id=task_id,
            student_id=student_id,
            course_id=course_id,
            source_assessment_id=None,
            title="Study",
            due_at=utc(20),
            weight_percent=Decimal("25"),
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

    return student_id, task_id, plan_id


def test_revision_and_block_are_persisted_and_read_back():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    try:
        Base.metadata.create_all(engine)
        revision_id, block_id = uuid4(), uuid4()

        with Session(engine) as session:
            student_id, task_id, plan_id = seed(session)

            session.add(
                StudyPlanRevisionRecord(
                    id=revision_id,
                    plan_id=plan_id,
                    student_id=student_id,
                    revision_number=1,
                    result_snapshot={"allocations": []},
                    generated_at=utc(8),
                    recorded_at=utc(9),
                )
            )

            session.add(
                StudyPlanRevisionBlockRecord(
                    revision_id=revision_id,
                    block_id=block_id,
                    student_id=student_id,
                    task_id=task_id,
                    start_at=utc(10),
                    end_at=utc(11),
                )
            )
            session.commit()

        with Session(engine) as session:
            historical = session.get(
                StudyPlanRevisionRecord,
                revision_id,
            )
            block = session.get(
                StudyPlanRevisionBlockRecord,
                (revision_id, block_id),
            )

            assert historical is not None
            assert historical.plan_id == plan_id
            assert historical.revision_number == 1
            assert historical.result_snapshot == {
                "allocations": []
            }

            assert block is not None
            assert block.task_id == task_id
            assert block.block_id == block_id
    finally:
        engine.dispose()


def test_same_original_block_id_can_be_preserved_across_revisions():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    try:
        Base.metadata.create_all(engine)
        block_id = uuid4()

        with Session(engine) as session:
            student_id, task_id, plan_id = seed(session)

            for number in (1, 2):
                revision_id = uuid4()

                session.add(
                    StudyPlanRevisionRecord(
                        id=revision_id,
                        plan_id=plan_id,
                        student_id=student_id,
                        revision_number=number,
                        result_snapshot=None,
                        generated_at=None,
                        recorded_at=utc(9),
                    )
                )

                session.add(
                    StudyPlanRevisionBlockRecord(
                        revision_id=revision_id,
                        block_id=block_id,
                        student_id=student_id,
                        task_id=task_id,
                        start_at=utc(10),
                        end_at=utc(11),
                    )
                )

            session.commit()

            rows = session.scalars(
                select(StudyPlanRevisionBlockRecord).where(
                    StudyPlanRevisionBlockRecord.block_id == block_id
                )
            ).all()

            assert len(rows) == 2
    finally:
        engine.dispose()


def test_duplicate_revision_number_is_rejected():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    try:
        Base.metadata.create_all(engine)

        with Session(engine) as session:
            student_id, _, plan_id = seed(session)

            for _ in range(2):
                session.add(
                    StudyPlanRevisionRecord(
                        id=uuid4(),
                        plan_id=plan_id,
                        student_id=student_id,
                        revision_number=1,
                        result_snapshot=None,
                        generated_at=None,
                        recorded_at=utc(9),
                    )
                )

            with pytest.raises(IntegrityError):
                session.flush()
    finally:
        engine.dispose()


def test_revision_block_composite_primary_key():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    try:
        Base.metadata.create_all(engine)
        inspector = inspect(engine)

        primary_key = inspector.get_pk_constraint(
            "study_plan_revision_blocks"
        )["constrained_columns"]

        assert primary_key == ["revision_id", "block_id"]
        assert "study_plan_revisions" in inspector.get_table_names()
    finally:
        engine.dispose()
