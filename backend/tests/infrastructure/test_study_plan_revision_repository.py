
"""M9.2B.3: SQLite-only tests for append-only plan history."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.time_interval import TimeInterval

from app.infrastructure.models import assessment  # noqa: F401
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_block import StudyBlockRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionBlockRecord,
    StudyPlanRevisionRecord,
)
from app.infrastructure.orm_base import Base
from app.infrastructure.repositories.study_plan_repository import (
    SqlAlchemyStudyPlanRepository,
)


def at(hour: int) -> datetime:
    return datetime(
        2026, 11, 24, hour, tzinfo=timezone.utc
    )


@pytest.fixture
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    try:
        Base.metadata.create_all(engine)

        student_id, course_id, task_id, plan_id = (
            uuid4() for _ in range(4)
        )

        with Session(engine) as session:
            session.add(StudentRecord(id=student_id))
            session.flush()

            session.add(
                CourseRecord(
                    id=course_id,
                    student_id=student_id,
                    code="M9B3",
                    name="History",
                    term="Fall",
                )
            )
            session.flush()

            session.add(
                AcademicTaskRecord(
                    id=task_id,
                    student_id=student_id,
                    course_id=course_id,
                    source_assessment_id=None,
                    title="History work",
                    due_at=at(22),
                    weight_percent=Decimal("25"),
                    estimated_effort_minutes=180,
                    remaining_effort_minutes=180,
                    difficulty=3,
                )
            )
            session.commit()

        yield engine, student_id, task_id, plan_id

    finally:
        engine.dispose()


def plan(student_id, task_id, plan_id, start: int):
    block = StudyBlock(
        id=uuid4(),
        student_id=student_id,
        task_id=task_id,
        interval=TimeInterval(
            at(start),
            at(start + 1),
        ),
    )

    return StudyPlan(
        id=plan_id,
        student_id=student_id,
        blocks=(block,),
    )


def test_first_save_creates_revision_and_preserves_snapshot(db):
    engine, student_id, task_id, plan_id = db
    original = plan(student_id, task_id, plan_id, 9)

    snapshot = {
        "schema_version": 1,
        "allocations": [{"minutes": 60}],
    }

    with Session(engine) as session:
        SqlAlchemyStudyPlanRepository(session).save_for_student(
            student_id,
            original,
            result_snapshot=snapshot,
        )
        session.commit()

    with Session(engine) as session:
        revisions = session.scalars(
            select(StudyPlanRevisionRecord)
        ).all()

        blocks = session.scalars(
            select(StudyPlanRevisionBlockRecord)
        ).all()

        assert len(revisions) == 1
        assert revisions[0].revision_number == 1
        assert revisions[0].result_snapshot == snapshot
        assert revisions[0].generated_at is not None

        assert len(blocks) == 1
        assert blocks[0].revision_id == revisions[0].id
        assert blocks[0].block_id == original.blocks[0].id
        assert blocks[0].task_id == task_id


def test_regeneration_preserves_original_and_current_blocks(db):
    engine, student_id, task_id, plan_id = db

    original = plan(student_id, task_id, plan_id, 9)
    revised = plan(student_id, task_id, plan_id, 12)

    with Session(engine) as session:
        repository = SqlAlchemyStudyPlanRepository(session)

        repository.save_for_student(
            student_id,
            original,
            result_snapshot={"revision": 1},
        )
        session.commit()

        repository.save_for_student(
            student_id,
            revised,
            result_snapshot={"revision": 2},
        )
        session.commit()

    with Session(engine) as session:
        revisions = session.scalars(
            select(StudyPlanRevisionRecord).order_by(
                StudyPlanRevisionRecord.revision_number
            )
        ).all()

        historical = session.scalars(
            select(StudyPlanRevisionBlockRecord)
        ).all()

        current = session.scalars(
            select(StudyBlockRecord)
        ).all()

        assert [r.revision_number for r in revisions] == [1, 2]

        assert [r.result_snapshot for r in revisions] == [
            {"revision": 1},
            {"revision": 2},
        ]

        assert {
            (b.revision_id, b.block_id)
            for b in historical
        } == {
            (revisions[0].id, original.blocks[0].id),
            (revisions[1].id, revised.blocks[0].id),
        }

        assert [b.id for b in current] == [
            revised.blocks[0].id
        ]


def test_rollback_discards_uncommitted_revision(db):
    engine, student_id, task_id, plan_id = db

    original = plan(student_id, task_id, plan_id, 9)
    revised = plan(student_id, task_id, plan_id, 12)

    with Session(engine) as session:
        SqlAlchemyStudyPlanRepository(session).save_for_student(
            student_id,
            original,
        )
        session.commit()

    with Session(engine) as session:
        SqlAlchemyStudyPlanRepository(session).save_for_student(
            student_id,
            revised,
        )
        session.flush()
        session.rollback()

    with Session(engine) as session:
        revisions = session.scalars(
            select(StudyPlanRevisionRecord)
        ).all()

        current = session.scalars(
            select(StudyBlockRecord)
        ).all()

        assert [r.revision_number for r in revisions] == [1]
        assert [b.id for b in current] == [
            original.blocks[0].id
        ]


def test_same_block_id_can_be_preserved_in_multiple_revisions(db):
    engine, student_id, task_id, plan_id = db
    original = plan(student_id, task_id, plan_id, 9)

    with Session(engine) as session:
        repository = SqlAlchemyStudyPlanRepository(session)

        repository.save_for_student(student_id, original)
        session.commit()

        repository.save_for_student(student_id, original)
        session.commit()

    with Session(engine) as session:
        historical = session.scalars(
            select(StudyPlanRevisionBlockRecord)
        ).all()

        assert len(historical) == 2
        assert {b.block_id for b in historical} == {
            original.blocks[0].id
        }
        assert len({
            b.revision_id for b in historical
        }) == 2


def test_multiple_saves_in_one_transaction_append_sequentially(db):
    engine, student_id, task_id, plan_id = db

    original = plan(student_id, task_id, plan_id, 9)
    revised = plan(student_id, task_id, plan_id, 12)

    with Session(engine) as session:
        repository = SqlAlchemyStudyPlanRepository(session)

        repository.save_for_student(
            student_id,
            original,
            result_snapshot={"revision": 1},
        )

        repository.save_for_student(
            student_id,
            revised,
            result_snapshot={"revision": 2},
        )

        session.commit()

    with Session(engine) as session:
        revisions = session.scalars(
            select(StudyPlanRevisionRecord).order_by(
                StudyPlanRevisionRecord.revision_number
            )
        ).all()

        assert [r.revision_number for r in revisions] == [1, 2]
        assert [r.result_snapshot for r in revisions] == [
            {"revision": 1},
            {"revision": 2},
        ]

        current = session.scalars(
            select(StudyBlockRecord)
        ).all()

        assert [b.id for b in current] == [
            revised.blocks[0].id
        ]


def test_existing_plan_without_backfilled_history_fails_closed(db):
    engine, student_id, task_id, plan_id = db

    with Session(engine) as session:
        session.add(
            StudyPlanRecord(
                id=plan_id,
                student_id=student_id,
            )
        )
        session.commit()

    with Session(engine) as session:
        repository = SqlAlchemyStudyPlanRepository(session)

        with pytest.raises(
            RuntimeError,
            match="no historical revision",
        ):
            repository.save_for_student(
                student_id,
                plan(student_id, task_id, plan_id, 9),
            )

        session.rollback()

    with Session(engine) as session:
        assert session.scalars(
            select(StudyPlanRevisionRecord)
        ).all() == []

        assert session.scalars(
            select(StudyBlockRecord)
        ).all() == []
