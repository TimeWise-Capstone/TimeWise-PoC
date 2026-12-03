"""SQLite tests for revision-scoped FA2 session-report persistence."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.domain.planning.study_session_report import (
    StudySessionOutcome,
)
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
from app.infrastructure.repositories.study_session_report_repository import (
    SqlAlchemyStudySessionReportRepository,
)


def at(hour: int) -> datetime:
    return datetime(2026, 11, 24, hour, tzinfo=timezone.utc)


@pytest.fixture
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    ids = {
        name: uuid4()
        for name in (
            "owner",
            "other",
            "owner_course",
            "other_course",
            "owner_task",
            "other_task",
            "owner_plan",
            "other_plan",
            "revision_1",
            "revision_2",
            "other_revision",
            "shared_block",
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

            for who in ("owner", "other"):
                session.add(
                    CourseRecord(
                        id=ids[f"{who}_course"],
                        student_id=ids[who],
                        code=f"M93{who[:1].upper()}",
                        name="Session Reporting",
                        term="Test Term",
                    )
                )
            session.flush()

            for who in ("owner", "other"):
                session.add(
                    AcademicTaskRecord(
                        id=ids[f"{who}_task"],
                        student_id=ids[who],
                        course_id=ids[f"{who}_course"],
                        source_assessment_id=None,
                        title="Study session",
                        due_at=at(18),
                        weight_percent=Decimal("30.00"),
                        estimated_effort_minutes=120,
                        remaining_effort_minutes=120,
                        difficulty=3,
                    )
                )

                session.add(
                    StudyPlanRecord(
                        id=ids[f"{who}_plan"],
                        student_id=ids[who],
                    )
                )

            session.flush()

            revisions = (
                ("owner", "revision_1", 1),
                ("owner", "revision_2", 2),
                ("other", "other_revision", 1),
            )

            for who, key, number in revisions:
                session.add(
                    StudyPlanRevisionRecord(
                        id=ids[key],
                        plan_id=ids[f"{who}_plan"],
                        student_id=ids[who],
                        revision_number=number,
                        result_snapshot=None,
                        generated_at=at(10),
                        recorded_at=at(10),
                    )
                )
                session.flush()

                # Deliberately reuse the same block UUID in all revisions.
                session.add(
                    StudyPlanRevisionBlockRecord(
                        revision_id=ids[key],
                        block_id=ids["shared_block"],
                        student_id=ids[who],
                        task_id=ids[f"{who}_task"],
                        start_at=at(11),
                        end_at=at(12),
                    )
                )

            session.commit()

        yield engine, ids
    finally:
        engine.dispose()


def submit(
    repository,
    ids,
    *,
    student="owner",
    revision="revision_1",
    outcome=StudySessionOutcome.COMPLETED,
    completed=60,
    reported_at=None,
):
    return repository.save_for_student(
        ids[student],
        revision_id=ids[revision],
        block_id=ids["shared_block"],
        outcome=outcome,
        completed_minutes=completed,
        reported_at=reported_at or at(13),
    )


def test_unreported_block_is_not_missed(db):
    engine, ids = db

    with Session(engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(session)

        assert repository.get_for_student(
            ids["owner"],
            revision_id=ids["revision_1"],
            block_id=ids["shared_block"],
        ) is None

        assert repository.list_for_revision(
            ids["owner"],
            ids["revision_1"],
        ) == ()


def test_valid_partial_report_derives_duration_and_rehydrates(db):
    engine, ids = db

    with Session(engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(session)

        result = submit(
            repository,
            ids,
            outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
            completed=25,
        )
        session.commit()

        assert result.plan_id == ids["owner_plan"]
        assert result.planned_minutes == 60
        assert result.completed_minutes == 25
        assert result.unfinished_minutes == 35

    with Session(engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(session)

        saved = repository.get_for_student(
            ids["owner"],
            revision_id=ids["revision_1"],
            block_id=ids["shared_block"],
        )

        assert saved is not None
        assert saved.outcome is StudySessionOutcome.PARTIALLY_COMPLETED
        assert saved.planned_minutes == 60
        assert saved.unfinished_minutes == 35
        assert saved.reported_at == at(13)


def test_exact_retry_is_idempotent(db):
    engine, ids = db

    with Session(engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(session)

        original = submit(repository, ids)
        session.commit()

        recorded_before = session.get(
            StudySessionReportRecord,
            (ids["revision_1"], ids["shared_block"]),
        ).recorded_at

        repeated = submit(repository, ids)
        session.commit()

        recorded_after = session.get(
            StudySessionReportRecord,
            (ids["revision_1"], ids["shared_block"]),
        ).recorded_at

        assert repeated == original
        assert recorded_after == recorded_before

        rows = session.scalars(
            select(StudySessionReportRecord)
        ).all()

        assert len(rows) == 1


def test_conflicting_retry_does_not_overwrite(db):
    engine, ids = db

    with Session(engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(session)
        submit(repository, ids)
        session.commit()

        with pytest.raises(ValueError, match="Conflicting"):
            submit(
                repository,
                ids,
                outcome=StudySessionOutcome.MISSED,
                completed=0,
            )

        session.rollback()

    with Session(engine) as session:
        row = session.get(
            StudySessionReportRecord,
            (ids["revision_1"], ids["shared_block"]),
        )

        assert row.outcome == "completed"
        assert row.completed_minutes == 60


def test_same_block_id_is_independent_between_revisions(db):
    engine, ids = db

    with Session(engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(session)

        submit(repository, ids, revision="revision_1")

        submit(
            repository,
            ids,
            revision="revision_2",
            outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
            completed=25,
        )

        session.commit()

    with Session(engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(session)

        first = repository.list_for_revision(
            ids["owner"],
            ids["revision_1"],
        )
        second = repository.list_for_revision(
            ids["owner"],
            ids["revision_2"],
        )

        assert len(first) == len(second) == 1
        assert first[0].completed_minutes == 60
        assert second[0].completed_minutes == 25


def test_foreign_student_cannot_save_report(db):
    engine, ids = db

    with Session(engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(session)

        with pytest.raises(ValueError, match="not found"):
            submit(
                repository,
                ids,
                student="other",
                revision="revision_1",
            )

        session.rollback()

        assert not session.scalars(
            select(StudySessionReportRecord)
        ).all()


def test_foreign_student_cannot_read_report(db):
    engine, ids = db

    with Session(engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(session)

        submit(repository, ids)
        session.commit()

        assert repository.get_for_student(
            ids["other"],
            revision_id=ids["revision_1"],
            block_id=ids["shared_block"],
        ) is None

        assert repository.list_for_revision(
            ids["other"],
            ids["revision_1"],
        ) == ()


def test_same_block_id_can_be_reported_by_other_student(db):
    engine, ids = db

    with Session(engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(session)

        submit(repository, ids)

        submit(
            repository,
            ids,
            student="other",
            revision="other_revision",
            outcome=StudySessionOutcome.MISSED,
            completed=0,
        )

        session.commit()

    with Session(engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(session)

        owner = repository.list_for_revision(
            ids["owner"],
            ids["revision_1"],
        )
        other = repository.list_for_revision(
            ids["other"],
            ids["other_revision"],
        )

        assert len(owner) == len(other) == 1
        assert owner[0].outcome is StudySessionOutcome.COMPLETED
        assert other[0].outcome is StudySessionOutcome.MISSED


@pytest.mark.parametrize(
    ("outcome", "completed"),
    [
        (StudySessionOutcome.COMPLETED, 59),
        (StudySessionOutcome.MISSED, 1),
        (StudySessionOutcome.PARTIALLY_COMPLETED, 0),
        (StudySessionOutcome.PARTIALLY_COMPLETED, 60),
        (StudySessionOutcome.COMPLETED, 61),
        (StudySessionOutcome.MISSED, -1),
    ],
)
def test_invalid_progress_is_rejected(db, outcome, completed):
    engine, ids = db

    with Session(engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(session)

        with pytest.raises(ValueError):
            submit(
                repository,
                ids,
                outcome=outcome,
                completed=completed,
            )

        session.rollback()

    with Session(engine) as session:
        assert session.scalars(
            select(StudySessionReportRecord)
        ).all() == []


def test_naive_report_time_is_rejected(db):
    engine, ids = db

    with Session(engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(session)

        with pytest.raises(ValueError, match="timezone-aware"):
            submit(
                repository,
                ids,
                reported_at=datetime(2026, 11, 24, 13),
            )

        session.rollback()


def test_caller_rollback_discards_uncommitted_report(db):
    engine, ids = db

    with Session(engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(session)

        submit(repository, ids)
        session.rollback()

    with Session(engine) as session:
        assert session.scalars(
            select(StudySessionReportRecord)
        ).all() == []