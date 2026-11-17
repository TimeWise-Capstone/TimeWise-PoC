
"""Tests for persistent FA2 study plans and study blocks."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select

from app.infrastructure.database import (
    create_database_engine,
    create_session_factory,
)
from app.infrastructure.models import assessment  # noqa: F401
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_block import StudyBlockRecord
from app.infrastructure.orm_base import Base


def test_study_plan_and_blocks_persist_across_sessions():
    engine = create_database_engine(
        "sqlite+pysqlite:///:memory:"
    )

    try:
        Base.metadata.create_all(engine)
        session_factory = create_session_factory(engine)

        student_id = uuid4()
        course_id = uuid4()
        task_id = uuid4()
        plan_id = uuid4()
        first_block_id = uuid4()
        second_block_id = uuid4()

        def utc(hour):
            return datetime(
                2026, 11, 20, hour, 0,
                tzinfo=timezone.utc,
            )

        # Session 1: create a student, task, plan and two blocks.
        with session_factory() as session:
            session.add(StudentRecord(id=student_id))
            session.flush()

            session.add(
                CourseRecord(
                    id=course_id,
                    student_id=student_id,
                    code="TEST301",
                    name="Study Plan Persistence",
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
                    title="Prepare for Exam",
                    due_at=utc(17),
                    weight_percent=Decimal("30.00"),
                    estimated_effort_minutes=180,
                    remaining_effort_minutes=180,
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

            # Deliberately insert blocks in reverse time order.
            session.add_all([
                StudyBlockRecord(
                    id=second_block_id,
                    plan_id=plan_id,
                    student_id=student_id,
                    task_id=task_id,
                    start_at=utc(11),
                    end_at=utc(12),
                ),
                StudyBlockRecord(
                    id=first_block_id,
                    plan_id=plan_id,
                    student_id=student_id,
                    task_id=task_id,
                    start_at=utc(9),
                    end_at=utc(10),
                ),
            ])

            session.commit()

        # Session 2: retrieve the complete plan.
        with session_factory() as session:
            saved_plan = session.get(StudyPlanRecord, plan_id)

            assert saved_plan is not None
            assert saved_plan.student_id == student_id

            blocks = session.scalars(
                select(StudyBlockRecord)
                .where(StudyBlockRecord.plan_id == plan_id)
                .order_by(
                    StudyBlockRecord.start_at,
                    StudyBlockRecord.id,
                )
            ).all()

            assert len(blocks) == 2

            # Blocks must be returned chronologically.
            assert [block.id for block in blocks] == [
                first_block_id,
                second_block_id,
            ]

            for block in blocks:
                assert block.plan_id == plan_id
                assert block.student_id == student_id
                assert block.task_id == task_id
                assert block.end_at > block.start_at

            # SQLite does not retain timezone metadata.
            assert blocks[0].start_at == utc(9).replace(
                tzinfo=None
            )
            assert blocks[0].end_at == utc(10).replace(
                tzinfo=None
            )
            assert blocks[1].start_at == utc(11).replace(
                tzinfo=None
            )
            assert blocks[1].end_at == utc(12).replace(
                tzinfo=None
            )

            # This particular saved plan contains no overlaps.
            assert blocks[0].end_at <= blocks[1].start_at

    finally:
        engine.dispose()
