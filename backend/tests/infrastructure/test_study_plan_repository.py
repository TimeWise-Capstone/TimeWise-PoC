
"""PostgreSQL integration tests for persistent FA2 study plans."""

import os
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from tests.infrastructure._postgres_test_safety import (
    isolated_url_matches,
    require_isolated_database,
)
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.time_interval import TimeInterval
from app.infrastructure.database import create_database_engine
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_block import StudyBlockRecord
from app.infrastructure.repositories.study_plan_repository import (
    SqlAlchemyStudyPlanRepository,
)


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_PG_TESTS") != "1",
    reason="Requires the local PostgreSQL integration environment.",
)
def test_study_plan_save_load_replace_and_ownership():
    engine = create_database_engine()

    try:
        if (
            engine.url.drivername != "postgresql+psycopg"
            or engine.url.host != "127.0.0.1"
            or not isolated_url_matches(engine.url, "general")
        ):
            pytest.fail("Expected an explicit isolated PostgreSQL test database.")

        require_isolated_database(engine, "general")

        student_a, student_b = uuid4(), uuid4()
        course_a, course_b = uuid4(), uuid4()
        task_a, task_b = uuid4(), uuid4()
        plan_id = uuid4()

        def utc(hour: int) -> datetime:
            return datetime(
                2026, 11, 20, hour, 0,
                tzinfo=timezone.utc,
            )

        def block(
            block_id,
            student_id,
            task_id,
            start_hour,
            end_hour,
        ):
            return StudyBlock(
                id=block_id,
                student_id=student_id,
                task_id=task_id,
                interval=TimeInterval(
                    utc(start_hour),
                    utc(end_hour),
                ),
            )

        first_block = block(
            uuid4(), student_a, task_a, 9, 10
        )
        second_block = block(
            uuid4(), student_a, task_a, 10, 11
        )

        original_plan = StudyPlan(
            id=plan_id,
            student_id=student_a,
            blocks=(second_block, first_block),
        )

        with engine.connect() as connection:
            transaction = connection.begin()

            try:
                # 1. Create two students and their academic tasks.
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
                            code="TEST701",
                            name="Student A Course",
                            term="Test Term",
                        ),
                        CourseRecord(
                            id=course_b,
                            student_id=student_b,
                            code="TEST702",
                            name="Student B Course",
                            term="Test Term",
                        ),
                    ])
                    session.flush()

                    for student_id, course_id, task_id in [
                        (student_a, course_a, task_a),
                        (student_b, course_b, task_b),
                    ]:
                        session.add(
                            AcademicTaskRecord(
                                id=task_id,
                                student_id=student_id,
                                course_id=course_id,
                                source_assessment_id=None,
                                title="Prepare for Exam",
                                due_at=utc(17),
                                weight_percent=Decimal("25"),
                                estimated_effort_minutes=180,
                                remaining_effort_minutes=180,
                                difficulty=3,
                            )
                        )

                    session.flush()

                    repository = SqlAlchemyStudyPlanRepository(
                        session
                    )

                    # 2. Save Student A's two-block plan.
                    repository.save_for_student(
                        student_a,
                        original_plan,
                    )

                # 3. Retrieve using a separate SQLAlchemy session.
                with Session(bind=connection) as session:
                    repository = SqlAlchemyStudyPlanRepository(
                        session
                    )

                    loaded = repository.get_for_student(
                        student_a, plan_id
                    )

                    assert loaded == original_plan
                    assert len(loaded.blocks) == 2
                    assert [b.id for b in loaded.blocks] == [
                        first_block.id,
                        second_block.id,
                    ]

                    # Student B cannot access Student A's plan.
                    assert repository.get_for_student(
                        student_b, plan_id
                    ) is None

                    # 4. Reject a plan referencing Student B's task.
                    foreign_task_plan = StudyPlan(
                        id=uuid4(),
                        student_id=student_a,
                        blocks=(
                            block(
                                uuid4(), student_a, task_b, 12, 13
                            ),
                        ),
                    )

                    with pytest.raises(
                        ValueError,
                        match="inaccessible academic task",
                    ):
                        repository.save_for_student(
                            student_a,
                            foreign_task_plan,
                        )

                    # 5. Reject caller/plan ownership mismatch.
                    with pytest.raises(
                        ValueError,
                        match="specified student",
                    ):
                        repository.save_for_student(
                            student_b,
                            original_plan,
                        )

                    # 6. Reject takeover of an existing plan.
                    with pytest.raises(
                        ValueError,
                        match="another student's study plan",
                    ):
                        repository.save_for_student(
                            student_b,
                            StudyPlan(
                                id=plan_id,
                                student_id=student_b,
                            ),
                        )

                    # 7. A block ID cannot belong to two plans.
                    with pytest.raises(
                        ValueError,
                        match="Study block ID belongs",
                    ):
                        repository.save_for_student(
                            student_a,
                            StudyPlan(
                                id=uuid4(),
                                student_id=student_a,
                                blocks=(first_block,),
                            ),
                        )

                    # 8. Replace the original plan after replanning.
                    revised_block = block(
                        uuid4(), student_a, task_a, 12, 13
                    )
                    revised_plan = StudyPlan(
                        id=plan_id,
                        student_id=student_a,
                        blocks=(revised_block,),
                    )

                    repository.save_for_student(
                        student_a,
                        revised_plan,
                    )

                # 9. Verify replacement from another session.
                with Session(bind=connection) as session:
                    repository = SqlAlchemyStudyPlanRepository(
                        session
                    )

                    retrieved = repository.get_for_student(
                        student_a, plan_id
                    )

                    assert retrieved == revised_plan

                    remaining_block_ids = session.scalars(
                        select(StudyBlockRecord.id).where(
                            StudyBlockRecord.plan_id == plan_id
                        )
                    ).all()

                    assert remaining_block_ids == [
                        revised_block.id
                    ]

            finally:
                # No records are permanently committed.
                transaction.rollback()

        # 10. Verify rollback from a fresh connection.
        with engine.connect() as verification:
            plan_count = verification.scalar(
                text("""
                    SELECT COUNT(*)
                    FROM study_plans
                    WHERE id = :plan_id
                """),
                {"plan_id": plan_id},
            )

            block_count = verification.scalar(
                text("""
                    SELECT COUNT(*)
                    FROM study_blocks
                    WHERE plan_id = :plan_id
                """),
                {"plan_id": plan_id},
            )

            assert plan_count == 0
            assert block_count == 0

    finally:
        engine.dispose()
