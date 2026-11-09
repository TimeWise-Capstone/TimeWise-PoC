"""SQLite-only recovery tests: no PostgreSQL connections or writes."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

# Import related models to register foreign keys for Base.create_all.
from app.infrastructure.models import (  # noqa: F401
    academic_task,
    assessment,
    availability,
    commitment,
    course,
    student,
    study_block,
    study_plan,
)
from app.application.ports.study_plan_repository import SavedStudyPlan
from app.domain.planning.study_plan import StudyPlan
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.orm_base import Base
from app.infrastructure.repositories.study_plan_repository import (
    SqlAlchemyStudyPlanRepository,
)


def test_saved_and_legacy_plan_recovery_without_postgresql():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    try:
        Base.metadata.create_all(engine)
        own, other = uuid4(), uuid4()
        plan_id, legacy_id = uuid4(), uuid4()
        snapshot = {
            "schema_version": 1,
            "evaluated_at": "2026-11-20T08:00:00+00:00",
            "priorities": [{"rank": 1, "task_id": str(uuid4())}],
            "allocations": [],
        }
        with Session(engine) as session:
            session.add_all([StudentRecord(id=own), StudentRecord(id=other)])
            session.commit()
            repository = SqlAlchemyStudyPlanRepository(session)
            plan = StudyPlan(id=plan_id, student_id=own)
            repository.save_for_student(own, plan, result_snapshot=snapshot)
            repository.save_for_student(own, StudyPlan(id=legacy_id, student_id=own))
            session.commit()

        with Session(engine) as session:
            repository = SqlAlchemyStudyPlanRepository(session)
            saved = repository.get_saved_for_student(own, plan_id)
            assert isinstance(saved, SavedStudyPlan)
            assert saved.plan == StudyPlan(id=plan_id, student_id=own)
            assert saved.result_snapshot == snapshot
            assert saved.last_generated_at is not None
            assert repository.get_for_student(own, plan_id) == saved.plan
            assert repository.get_saved_for_student(other, plan_id) is None
            assert repository.get_saved_for_student(own, uuid4()) is None

            legacy = repository.get_saved_for_student(own, legacy_id)
            assert legacy.plan.id == legacy_id
            assert legacy.result_snapshot is None
            assert legacy.last_generated_at is None

            newest = repository.get_latest_saved_for_student(own)
            assert newest.plan.id == plan_id
            assert repository.get_latest_saved_for_student(other) is None
    finally:
        engine.dispose()


def test_latest_plan_is_student_scoped_and_uses_generation_timestamp():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    try:
        Base.metadata.create_all(engine)
        owner, other = uuid4(), uuid4()
        older, newer, foreign = uuid4(), uuid4(), uuid4()
        snapshot = {
            "schema_version": 1,
            "evaluated_at": "2026-11-20T08:00:00+00:00",
            "priorities": [],
            "allocations": [],
        }
        with Session(engine) as session:
            session.add_all([StudentRecord(id=owner), StudentRecord(id=other)])
            session.commit()
            repo = SqlAlchemyStudyPlanRepository(session)
            for sid, pid in [(owner, older), (owner, newer), (other, foreign)]:
                repo.save_for_student(
                    sid, StudyPlan(id=pid, student_id=sid),
                    result_snapshot=snapshot,
                )
            # Set controlled times to verify ordering independent of UUIDs.
            origin = datetime(2026, 11, 20, 8, tzinfo=timezone.utc)
            session.get(StudyPlanRecord, older).last_generated_at = origin
            session.get(StudyPlanRecord, newer).last_generated_at = origin + timedelta(minutes=1)
            session.get(StudyPlanRecord, foreign).last_generated_at = origin + timedelta(days=1)
            session.commit()

        with Session(engine) as session:
            repo = SqlAlchemyStudyPlanRepository(session)
            assert repo.get_latest_saved_for_student(owner).plan.id == newer
            assert repo.get_latest_saved_for_student(other).plan.id == foreign
            assert repo.get_saved_for_student(owner, foreign) is None
            assert repo.get_for_student(other, older) is None
    finally:
        engine.dispose()


def test_legacy_only_plan_is_retrievable_but_not_latest():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    try:
        Base.metadata.create_all(engine)
        owner, plan_id = uuid4(), uuid4()
        with Session(engine) as session:
            session.add(StudentRecord(id=owner))
            session.commit()
            repo = SqlAlchemyStudyPlanRepository(session)
            repo.save_for_student(owner, StudyPlan(id=plan_id, student_id=owner))
            session.commit()

        with Session(engine) as session:
            repo = SqlAlchemyStudyPlanRepository(session)
            assert repo.get_saved_for_student(owner, plan_id).result_snapshot is None
            assert repo.get_latest_saved_for_student(owner) is None
    finally:
        engine.dispose()
