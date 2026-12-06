"""SQLite tests for the student-scoped FA4 effort history reader."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.domain.estimation.history import build_samples
from app.domain.planning.study_session_report import StudySessionOutcome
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
from app.infrastructure.repositories.effort_history_reader import (
    SqlAlchemyEffortHistoryReader,
)


DUE = datetime(2026, 12, 10, 18, tzinfo=timezone.utc)


class Seeder:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.revisions: dict[UUID, UUID] = {}
        self.courses: dict[UUID, UUID] = {}

    def student(self) -> UUID:
        student_id = uuid4()
        course_id = uuid4()
        plan_id = uuid4()
        revision_id = uuid4()

        self.session.add(StudentRecord(id=student_id))
        self.session.flush()
        self.session.add_all([
            CourseRecord(
                id=course_id,
                student_id=student_id,
                code="EST101",
                name="Effort",
                term="Test Term",
            ),
            StudyPlanRecord(id=plan_id, student_id=student_id),
        ])
        self.session.flush()
        self.session.add(
            StudyPlanRevisionRecord(
                id=revision_id,
                plan_id=plan_id,
                student_id=student_id,
                revision_number=1,
                result_snapshot=None,
                generated_at=DUE - timedelta(days=7),
                recorded_at=DUE - timedelta(days=7),
            )
        )
        self.session.flush()
        self.revisions[student_id] = revision_id
        self.courses[student_id] = course_id
        return student_id

    def task(self, student_id: UUID, estimate: int = 120) -> UUID:
        task_id = uuid4()
        self.session.add(
            AcademicTaskRecord(
                id=task_id,
                student_id=student_id,
                course_id=self.courses[student_id],
                source_assessment_id=None,
                title="Essay",
                due_at=DUE,
                weight_percent=Decimal("25.00"),
                estimated_effort_minutes=estimate,
                remaining_effort_minutes=estimate,
                difficulty=4,
            )
        )
        self.session.flush()
        return task_id

    def session_report(
        self,
        student_id: UUID,
        task_id: UUID,
        outcome: StudySessionOutcome,
        completed: int,
        days_before_due: int,
        planned: int = 60,
    ) -> None:
        block_id = uuid4()
        start = DUE - timedelta(days=days_before_due)
        revision_id = self.revisions[student_id]

        self.session.add(
            StudyPlanRevisionBlockRecord(
                revision_id=revision_id,
                block_id=block_id,
                student_id=student_id,
                task_id=task_id,
                start_at=start,
                end_at=start + timedelta(minutes=planned),
            )
        )
        self.session.flush()
        self.session.add(
            StudySessionReportRecord(
                revision_id=revision_id,
                block_id=block_id,
                outcome=outcome.value,
                planned_minutes=planned,
                completed_minutes=completed,
                reported_at=start + timedelta(minutes=planned),
                recorded_at=start + timedelta(minutes=planned),
            )
        )
        self.session.flush()


@pytest.fixture
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)

    with Session(engine) as db_session:
        yield db_session

    engine.dispose()


def test_reads_only_the_students_own_sessions(session):
    seed = Seeder(session)
    owner = seed.student()
    other = seed.student()
    owner_task = seed.task(owner)
    other_task = seed.task(other)
    seed.session_report(owner, owner_task, StudySessionOutcome.COMPLETED, 60, 3)
    seed.session_report(other, other_task, StudySessionOutcome.MISSED, 0, 2)

    rows = SqlAlchemyEffortHistoryReader(session).list_session_rows(owner)

    assert [row.task_id for row in rows] == [owner_task]
    assert rows[0].outcome is StudySessionOutcome.COMPLETED
    assert rows[0].start_at.tzinfo is not None
    assert rows[0].due_at == DUE


def test_leaves_out_the_excluded_task(session):
    seed = Seeder(session)
    owner = seed.student()
    first = seed.task(owner)
    second = seed.task(owner)
    seed.session_report(owner, first, StudySessionOutcome.COMPLETED, 60, 3)
    seed.session_report(owner, second, StudySessionOutcome.PARTIALLY_COMPLETED, 30, 1)

    rows = SqlAlchemyEffortHistoryReader(session).list_session_rows(
        owner,
        exclude_task_id=second,
    )

    assert {row.task_id for row in rows} == {first}


def test_rows_build_into_samples(session):
    seed = Seeder(session)
    owner = seed.student()
    task_id = seed.task(owner)
    seed.session_report(owner, task_id, StudySessionOutcome.COMPLETED, 60, 4)
    seed.session_report(owner, task_id, StudySessionOutcome.PARTIALLY_COMPLETED, 30, 2)
    seed.session_report(owner, task_id, StudySessionOutcome.MISSED, 0, 1)

    reader = SqlAlchemyEffortHistoryReader(session)
    samples = build_samples(reader.list_session_rows(owner))

    assert len(samples) == 1
    assert samples[0].planned_minutes == 120
    assert samples[0].completed_minutes == 90
    assert samples[0].lead_days == pytest.approx(3.0)


def test_get_task_is_student_scoped(session):
    seed = Seeder(session)
    owner = seed.student()
    other = seed.student()
    task_id = seed.task(owner, estimate=90)
    reader = SqlAlchemyEffortHistoryReader(session)

    task = reader.get_task(owner, task_id)

    assert task is not None
    assert task.estimated_effort_minutes == 90
    assert task.due_at == DUE
    assert reader.get_task(other, task_id) is None
    assert reader.get_task(owner, uuid4()) is None
