
"""PostgreSQL integration test for the persistent FA2 workflow."""

import os
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from tests.infrastructure._postgres_test_safety import (
    isolated_url_matches,
    require_isolated_database,
)
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.application.planning.persistent_planning import (
    PersistentPlanningService,
)
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.commitment import Commitment
from app.domain.planning.time_interval import TimeInterval
from app.infrastructure.database import create_database_engine
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.availability import AvailabilityWindowRecord
from app.infrastructure.models.commitment import CommitmentRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_block import StudyBlockRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionBlockRecord,
    StudyPlanRevisionRecord,
)
from app.infrastructure.models.study_session_report import (
    StudySessionReportRecord,
)
from app.infrastructure.repositories.scheduling_inputs_repository import (
    SqlAlchemySchedulingInputsRepository,
)
from app.infrastructure.repositories.scheduling_inputs_writer import (
    SqlAlchemySchedulingInputsWriter,
)
from app.infrastructure.repositories.study_plan_repository import (
    SqlAlchemyStudyPlanRepository,
)


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_PG_TESTS") != "1",
    reason="Requires local PostgreSQL integration environment.",
)
def test_generated_plan_survives_commit_and_new_connection():
    engine = create_database_engine()

    student_id = uuid4()
    course_id = uuid4()
    task_id = uuid4()
    availability_id = uuid4()
    commitment_id = uuid4()
    plan_id = uuid4()

    def utc(hour: int, minute: int = 0) -> datetime:
        return datetime(
            2026, 11, 20, hour, minute,
            tzinfo=timezone.utc,
        )

    try:
        if (
            engine.url.drivername != "postgresql+psycopg"
            or engine.url.host != "127.0.0.1"
            or not isolated_url_matches(engine.url, "general")
        ):
            pytest.fail("Expected an explicit isolated PostgreSQL test database.")

        require_isolated_database(engine, "general")

        try:
            # Keep this connection open while verifying through
            # a separate PostgreSQL connection.
            with engine.connect() as write_connection:

                # 1. Save real academic and scheduling inputs.
                with write_connection.begin():
                    with Session(bind=write_connection) as session:
                        session.add(
                            StudentRecord(id=student_id)
                        )
                        session.flush()

                        session.add(
                            CourseRecord(
                                id=course_id,
                                student_id=student_id,
                                code="TEST801",
                                name="Persistent Planning Course",
                                term="Test Term",
                            )
                        )
                        session.flush()

                        writer = SqlAlchemySchedulingInputsWriter(
                            session
                        )

                        writer.save_task_for_student(
                            student_id,
                            AcademicTask(
                                id=task_id,
                                course_id=course_id,
                                title="Prepare for Exam",
                                due_at=utc(17),
                                weight_percent=Decimal("25"),
                                estimated_effort_minutes=150,
                                remaining_effort_minutes=150,
                                difficulty=3,
                            ),
                        )

                        writer.save_availability_for_student(
                            student_id,
                            AvailabilityWindow(
                                id=availability_id,
                                student_id=student_id,
                                interval=TimeInterval(
                                    utc(9), utc(13)
                                ),
                            ),
                        )

                        writer.save_commitment_for_student(
                            student_id,
                            Commitment(
                                id=commitment_id,
                                student_id=student_id,
                                title="Morning Lecture",
                                interval=TimeInterval(
                                    utc(10), utc(11)
                                ),
                                confirmed=True,
                            ),
                        )

                        # 2. Generate using saved PostgreSQL inputs.
                        planning = PersistentPlanningService(
                            SqlAlchemySchedulingInputsRepository(
                                session
                            ),
                            SqlAlchemyStudyPlanRepository(
                                session
                            ),
                        )

                        result = planning.generate_for_student(
                            student_id=student_id,
                            plan_id=plan_id,
                            evaluated_at=utc(8),
                        )

                        expected_plan = result.allocation.plan

                        assert expected_plan.student_id == student_id
                        assert len(expected_plan.blocks) == 3

                        assert [
                            (
                                block.interval.start_at,
                                block.interval.end_at,
                            )
                            for block in expected_plan.blocks
                        ] == [
                            (utc(9), utc(10)),
                            (utc(11), utc(12)),
                            (utc(12), utc(12, 30)),
                        ]

                # Leaving write_connection.begin() commits.

                # 3. Retrieve through a different connection.
                with engine.connect() as read_connection:
                    with Session(bind=read_connection) as session:
                        repository = SqlAlchemyStudyPlanRepository(
                            session
                        )

                        restored = repository.get_for_student(
                            student_id,
                            plan_id,
                        )

                        assert restored is not None
                        assert restored == expected_plan

                        # Another student cannot retrieve this plan.
                        assert repository.get_for_student(
                            uuid4(),
                            plan_id,
                        ) is None

                # 4. Change availability and regenerate the same plan.
                with write_connection.begin():
                    with Session(bind=write_connection) as session:
                        writer = SqlAlchemySchedulingInputsWriter(
                            session
                        )

                        writer.save_availability_for_student(
                            student_id,
                            AvailabilityWindow(
                                id=availability_id,
                                student_id=student_id,
                                interval=TimeInterval(
                                    utc(13), utc(16)
                                ),
                            ),
                        )

                        planning = PersistentPlanningService(
                            SqlAlchemySchedulingInputsRepository(
                                session
                            ),
                            SqlAlchemyStudyPlanRepository(
                                session
                            ),
                        )

                        revised = planning.generate_for_student(
                            student_id=student_id,
                            plan_id=plan_id,
                            evaluated_at=utc(8),
                        )

                        revised_plan = revised.allocation.plan

                        assert revised_plan.id == plan_id
                        assert len(revised_plan.blocks) == 3

                        assert [
                            (
                                block.interval.start_at,
                                block.interval.end_at,
                            )
                            for block in revised_plan.blocks
                        ] == [
                            (utc(13), utc(14)),
                            (utc(14), utc(15)),
                            (utc(15), utc(15, 30)),
                        ]

                # Leaving write_connection.begin() commits
                # both the new availability and revised plan.

                # 5. Verify replacement through a new connection.
                with engine.connect() as read_connection:
                    with Session(bind=read_connection) as session:
                        repository = SqlAlchemyStudyPlanRepository(
                            session
                        )

                        restored = repository.get_for_student(
                            student_id,
                            plan_id,
                        )

                        assert restored == revised_plan

                        stored_ids = set(
                            session.scalars(
                                select(StudyBlockRecord.id).where(
                                    StudyBlockRecord.plan_id == plan_id
                                )
                            ).all()
                        )

                        old_ids = {
                            block.id
                            for block in expected_plan.blocks
                        }

                        new_ids = {
                            block.id
                            for block in revised_plan.blocks
                        }

                        # All old blocks must have been replaced.
                        assert stored_ids == new_ids
                        assert old_ids.isdisjoint(stored_ids)

                        # Verify the new availability persisted too.
                        snapshot = (
                            SqlAlchemySchedulingInputsRepository(
                                session
                            ).load_for_student(student_id)
                        )

                        assert len(snapshot.availability) == 1
                        assert snapshot.availability[0].interval == (
                            TimeInterval(utc(13), utc(16))
                        )


        finally:
            # 4. Remove only this test's committed records.
            # Delete children before their referenced parents.
            with engine.begin() as cleanup:
                # Plan saves also write revision history (FA2 M9); remove it first.
                revisions = select(StudyPlanRevisionRecord.id).where(
                    StudyPlanRevisionRecord.plan_id == plan_id
                )
                cleanup.execute(
                    delete(StudySessionReportRecord).where(
                        StudySessionReportRecord.revision_id.in_(revisions)
                    )
                )
                cleanup.execute(
                    delete(StudyPlanRevisionBlockRecord).where(
                        StudyPlanRevisionBlockRecord.revision_id.in_(revisions)
                    )
                )
                cleanup.execute(
                    delete(StudyPlanRevisionRecord).where(
                        StudyPlanRevisionRecord.plan_id == plan_id
                    )
                )
                cleanup.execute(
                    delete(StudyBlockRecord).where(
                        StudyBlockRecord.plan_id == plan_id
                    )
                )
                cleanup.execute(
                    delete(StudyPlanRecord).where(
                        StudyPlanRecord.id == plan_id
                    )
                )
                cleanup.execute(
                    delete(CommitmentRecord).where(
                        CommitmentRecord.id == commitment_id
                    )
                )
                cleanup.execute(
                    delete(AvailabilityWindowRecord).where(
                        AvailabilityWindowRecord.id == availability_id
                    )
                )
                cleanup.execute(
                    delete(AcademicTaskRecord).where(
                        AcademicTaskRecord.id == task_id
                    )
                )
                cleanup.execute(
                    delete(CourseRecord).where(
                        CourseRecord.id == course_id
                    )
                )
                cleanup.execute(
                    delete(StudentRecord).where(
                        StudentRecord.id == student_id
                    )
                )

    finally:
        engine.dispose()
