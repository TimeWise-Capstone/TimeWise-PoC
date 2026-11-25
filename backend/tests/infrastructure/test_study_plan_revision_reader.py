"""SQLite verification of immutable FA2 historical revision reads."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.time_interval import TimeInterval
from app.infrastructure.models import assessment  # noqa: F401
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionBlockRecord,
    StudyPlanRevisionRecord,
)
from app.infrastructure.orm_base import Base
from app.infrastructure.repositories.study_plan_repository import (
    SqlAlchemyStudyPlanRepository,
)
from app.infrastructure.repositories.study_plan_revision_reader import (
    SqlAlchemyStudyPlanRevisionReader,
)


def at(hour):
    return datetime(2026, 11, 24, hour, tzinfo=timezone.utc)


@pytest.fixture
def history():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    ids = {
        key: uuid4()
        for key in (
            "owner", "other", "course", "task", "plan",
            "original_block", "current_block",
            "other_course", "other_task", "other_plan",
            "other_block",
        )
    }

    try:
        Base.metadata.create_all(engine)

        with Session(engine) as session:
            session.add_all([
                StudentRecord(id=ids["owner"]),
                StudentRecord(id=ids["other"]),
            ])
            session.flush()

            session.add_all([
                CourseRecord(
                    id=ids["course"],
                    student_id=ids["owner"],
                    code="M94",
                    name="Recovery History",
                    term="Test",
                ),
                CourseRecord(
                    id=ids["other_course"],
                    student_id=ids["other"],
                    code="M94B",
                    name="Other Student",
                    term="Test",
                ),
            ])
            session.flush()

            session.add_all([
                AcademicTaskRecord(
                    id=ids["task"],
                    student_id=ids["owner"],
                    course_id=ids["course"],
                    source_assessment_id=None,
                    title="Historical study task",
                    due_at=at(22),
                    weight_percent=Decimal("30"),
                    estimated_effort_minutes=120,
                    remaining_effort_minutes=120,
                    difficulty=3,
                ),
                AcademicTaskRecord(
                    id=ids["other_task"],
                    student_id=ids["other"],
                    course_id=ids["other_course"],
                    source_assessment_id=None,
                    title="Other student's task",
                    due_at=at(22),
                    weight_percent=Decimal("30"),
                    estimated_effort_minutes=120,
                    remaining_effort_minutes=120,
                    difficulty=3,
                ),
            ])
            session.commit()

            repository = SqlAlchemyStudyPlanRepository(session)

            original = StudyPlan(
                id=ids["plan"],
                student_id=ids["owner"],
                blocks=(
                    StudyBlock(
                        id=ids["original_block"],
                        student_id=ids["owner"],
                        task_id=ids["task"],
                        interval=TimeInterval(at(9), at(10)),
                    ),
                ),
            )

            revised = StudyPlan(
                id=ids["plan"],
                student_id=ids["owner"],
                blocks=(
                    StudyBlock(
                        id=ids["current_block"],
                        student_id=ids["owner"],
                        task_id=ids["task"],
                        interval=TimeInterval(at(12), at(13)),
                    ),
                ),
            )

            def snapshot(number):
                return {
                    "schema_version": 1,
                    "evaluated_at": at(8).isoformat(),
                    "allocations": [
                        {
                            "task_id": str(ids["task"]),
                            "allocated_minutes": 60,
                            "unallocated_minutes": 60,
                        }
                    ],
                    "revision_test_marker": number,
                }

            repository.save_for_student(
                ids["owner"],
                original,
                result_snapshot=snapshot(1),
            )
            session.commit()

            repository.save_for_student(
                ids["owner"],
                revised,
                result_snapshot=snapshot(2),
            )
            session.commit()

            other_plan = StudyPlan(
                id=ids["other_plan"],
                student_id=ids["other"],
                blocks=(
                    StudyBlock(
                        id=ids["other_block"],
                        student_id=ids["other"],
                        task_id=ids["other_task"],
                        interval=TimeInterval(at(14), at(15)),
                    ),
                ),
            )

            repository.save_for_student(
                ids["other"],
                other_plan,
                result_snapshot={
                    "schema_version": 1,
                    "allocations": [],
                },
            )
            session.commit()

            owner_revisions = session.scalars(
                select(StudyPlanRevisionRecord)
                .where(
                    StudyPlanRevisionRecord.plan_id == ids["plan"]
                )
                .order_by(
                    StudyPlanRevisionRecord.revision_number
                )
            ).all()

            ids["revision_1"] = owner_revisions[0].id
            ids["revision_2"] = owner_revisions[1].id

        yield engine, ids
    finally:
        engine.dispose()


def test_original_revision_survives_regeneration(history):
    engine, ids = history

    with Session(engine) as session:
        reader = SqlAlchemyStudyPlanRevisionReader(session)

        first = reader.get_for_student(
            ids["owner"], ids["revision_1"]
        )
        second = reader.get_for_student(
            ids["owner"], ids["revision_2"]
        )

        assert first.revision_number == 1
        assert second.revision_number == 2
        assert first.plan.id == second.plan.id == ids["plan"]

        assert [block.id for block in first.plan.blocks] == [
            ids["original_block"]
        ]
        assert [block.id for block in second.plan.blocks] == [
            ids["current_block"]
        ]

        assert first.plan.blocks[0].interval.start_at == at(9)
        assert second.plan.blocks[0].interval.start_at == at(12)

        assert first.result_snapshot["revision_test_marker"] == 1
        assert second.result_snapshot["revision_test_marker"] == 2

        assert first.generated_at is not None
        assert first.generated_at.utcoffset() is not None


def test_generation_allocations_remain_revision_scoped(history):
    engine, ids = history

    with Session(engine) as session:
        reader = SqlAlchemyStudyPlanRevisionReader(session)

        first = reader.get_for_student(
            ids["owner"], ids["revision_1"]
        )
        second = reader.get_for_student(
            ids["owner"], ids["revision_2"]
        )

        assert first.result_snapshot["allocations"][0]["task_id"] == str(
            ids["task"]
        )

        assert second.result_snapshot["allocations"][0]["task_id"] == str(
            ids["task"]
        )

        assert first.revision_id != second.revision_id
        assert first.result_snapshot is not second.result_snapshot


def test_latest_revision_uses_revision_number(history):
    engine, ids = history

    with Session(engine) as session:
        reader = SqlAlchemyStudyPlanRevisionReader(session)

        latest = reader.get_latest_for_plan(
            ids["owner"], ids["plan"]
        )

        assert latest is not None
        assert latest.revision_id == ids["revision_2"]
        assert latest.revision_number == 2
        assert latest.plan.blocks[0].id == ids["current_block"]


def test_foreign_student_cannot_read_history(history):
    engine, ids = history

    with Session(engine) as session:
        reader = SqlAlchemyStudyPlanRevisionReader(session)

        assert reader.get_for_student(
            ids["other"], ids["revision_1"]
        ) is None

        assert reader.get_latest_for_plan(
            ids["other"], ids["plan"]
        ) is None

        assert reader.get_latest_for_plan(
            ids["owner"], ids["other_plan"]
        ) is None


def test_unknown_revision_returns_none(history):
    engine, ids = history

    with Session(engine) as session:
        reader = SqlAlchemyStudyPlanRevisionReader(session)

        assert reader.get_for_student(
            ids["owner"], uuid4()
        ) is None

        assert reader.get_latest_for_plan(
            ids["owner"], uuid4()
        ) is None


def test_reader_rejects_inconsistent_archived_block_owner(history):
    engine, ids = history

    with Session(engine) as session:
        record = session.get(
            StudyPlanRevisionBlockRecord,
            (ids["revision_1"], ids["original_block"]),
        )

        record.student_id = ids["other"]
        session.commit()

    with Session(engine) as session:
        reader = SqlAlchemyStudyPlanRevisionReader(session)

        with pytest.raises(RuntimeError, match="incorrectly owned"):
            reader.get_for_student(
                ids["owner"], ids["revision_1"]
            )


def test_reader_rejects_inaccessible_historical_task(history):
    engine, ids = history

    with Session(engine) as session:
        task = session.get(AcademicTaskRecord, ids["task"])
        task.student_id = ids["other"]
        session.commit()

    with Session(engine) as session:
        reader = SqlAlchemyStudyPlanRevisionReader(session)

        with pytest.raises(RuntimeError, match="inaccessible task"):
            reader.get_for_student(
                ids["owner"], ids["revision_1"]
            )


def test_reader_does_not_modify_any_database_record(history):
    engine, ids = history

    with Session(engine) as session:
        reader = SqlAlchemyStudyPlanRevisionReader(session)

        first = reader.get_for_student(
            ids["owner"], ids["revision_1"]
        )

        assert first is not None
        assert not session.new
        assert not session.dirty
        assert not session.deleted

        # Mutating the returned copy must not change the ORM snapshot.
        first.result_snapshot["revision_test_marker"] = 999
        session.commit()

    with Session(engine) as session:
        original = SqlAlchemyStudyPlanRevisionReader(
            session
        ).get_for_student(
            ids["owner"], ids["revision_1"]
        )

        assert original.result_snapshot["revision_test_marker"] == 1
        assert original.plan.blocks[0].id == ids["original_block"]


def test_current_plan_selection_is_student_scoped(history):
    engine, ids = history

    with Session(engine) as session:
        reader = SqlAlchemyStudyPlanRevisionReader(session)

        assert reader.get_current_plan_id_for_student(
            ids["owner"]
        ) == ids["plan"]

        assert reader.get_current_plan_id_for_student(
            ids["other"]
        ) == ids["other_plan"]

        assert reader.get_current_plan_id_for_student(
            uuid4()
        ) is None

        assert not session.new
        assert not session.dirty
        assert not session.deleted


def test_newer_saved_plan_supersedes_older_plan(history):
    engine, ids = history

    newer_plan_id = uuid4()

    with Session(engine) as session:
        original = session.get(
            StudyPlanRecord, ids["plan"]
        )

        original.last_generated_at = at(8)

        session.add(
            StudyPlanRecord(
                id=newer_plan_id,
                student_id=ids["owner"],
                last_generated_at=at(12),
                result_snapshot=None,
            )
        )

        session.commit()

    with Session(engine) as session:
        reader = SqlAlchemyStudyPlanRevisionReader(session)

        assert reader.get_current_plan_id_for_student(
            ids["owner"]
        ) == newer_plan_id

        # History of the older plan remains accessible.
        latest_old = reader.get_latest_for_plan(
            ids["owner"], ids["plan"]
        )

        assert latest_old.revision_id == ids["revision_2"]

        assert reader.get_current_plan_id_for_student(
            ids["other"]
        ) == ids["other_plan"]


def test_current_plan_selection_excludes_legacy_plans(history):
    engine, ids = history

    with Session(engine) as session:
        session.add(
            StudyPlanRecord(
                id=uuid4(),
                student_id=ids["owner"],
                last_generated_at=None,
                result_snapshot=None,
            )
        )

        session.commit()

    with Session(engine) as session:
        reader = SqlAlchemyStudyPlanRevisionReader(session)

        assert reader.get_current_plan_id_for_student(
            ids["owner"]
        ) == ids["plan"]

        original = session.get(
            StudyPlanRecord, ids["plan"]
        )

        original.last_generated_at = None
        session.commit()

    with Session(engine) as session:
        reader = SqlAlchemyStudyPlanRevisionReader(session)

        assert reader.get_current_plan_id_for_student(
            ids["owner"]
        ) is None


def test_current_plan_selection_breaks_timestamp_ties_by_id(history):
    engine, ids = history

    alternative_id = uuid4()

    with Session(engine) as session:
        original = session.get(
            StudyPlanRecord, ids["plan"]
        )

        original.last_generated_at = at(12)

        session.add(
            StudyPlanRecord(
                id=alternative_id,
                student_id=ids["owner"],
                last_generated_at=at(12),
                result_snapshot=None,
            )
        )

        session.commit()

    with Session(engine) as session:
        reader = SqlAlchemyStudyPlanRevisionReader(session)

        expected = min(
            ids["plan"],
            alternative_id,
        )

        assert reader.get_current_plan_id_for_student(
            ids["owner"]
        ) == expected
