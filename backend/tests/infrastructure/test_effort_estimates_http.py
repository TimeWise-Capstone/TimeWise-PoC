"""FA4 effort estimate HTTP flow against a real (in-memory SQLite) database."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.v1 import effort_estimates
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


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
OTHER = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)

TOKEN = "test-only-" + ("A" * 40)
HEADERS = {"Authorization": f"Bearer {TOKEN}"}


def seed_student(session: Session, student_id: UUID, past_tasks: int) -> UUID:
    """Seed a student with past tasks finished at half the planned time,
    and return a new task to estimate."""

    course_id, plan_id, revision_id = uuid4(), uuid4(), uuid4()

    session.add(StudentRecord(id=student_id))
    session.flush()
    session.add_all([
        CourseRecord(
            id=course_id, student_id=student_id,
            code="EST101", name="Effort", term="Fall 2026",
        ),
        StudyPlanRecord(id=plan_id, student_id=student_id),
    ])
    session.flush()
    session.add(
        StudyPlanRevisionRecord(
            id=revision_id, plan_id=plan_id, student_id=student_id,
            revision_number=1, result_snapshot=None,
            generated_at=NOW - timedelta(days=30),
            recorded_at=NOW - timedelta(days=30),
        )
    )
    session.flush()

    def task(due_at: datetime) -> UUID:
        task_id = uuid4()
        session.add(
            AcademicTaskRecord(
                id=task_id, student_id=student_id, course_id=course_id,
                source_assessment_id=None, title="Assignment",
                due_at=due_at, weight_percent=Decimal("20.00"),
                estimated_effort_minutes=120, remaining_effort_minutes=120,
                difficulty=3,
            )
        )
        session.flush()
        return task_id

    for number in range(past_tasks):
        due_at = NOW - timedelta(days=2 + number)
        task_id = task(due_at)
        block_id = uuid4()
        start = due_at - timedelta(days=1)

        session.add(
            StudyPlanRevisionBlockRecord(
                revision_id=revision_id, block_id=block_id,
                student_id=student_id, task_id=task_id,
                start_at=start, end_at=start + timedelta(minutes=60),
            )
        )
        session.flush()
        session.add(
            StudySessionReportRecord(
                revision_id=revision_id, block_id=block_id,
                outcome="partially_completed",
                planned_minutes=60, completed_minutes=30,
                reported_at=start + timedelta(minutes=60),
                recorded_at=start + timedelta(minutes=60),
            )
        )
        session.flush()

    return task(NOW + timedelta(days=5))


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", TOKEN)
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(STUDENT))

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    event.listen(
        engine, "connect",
        lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"),
    )
    Base.metadata.create_all(engine)

    application = FastAPI()
    application.include_router(effort_estimates.router)

    def test_session():
        with Session(engine) as session:
            yield session

    application.dependency_overrides[effort_estimates.get_db_session] = (
        test_session
    )
    application.dependency_overrides[effort_estimates.get_now] = lambda: NOW

    with TestClient(application) as client:
        yield client, engine

    engine.dispose()


def get_estimate(client, task_id):
    return client.get(
        f"/api/v1/effort-estimates/tasks/{task_id}",
        headers=HEADERS,
    )


def test_requires_authentication(api) -> None:
    client, _ = api

    response = client.get(f"/api/v1/effort-estimates/tasks/{uuid4()}")

    assert response.status_code == 401


def test_new_student_gets_their_own_estimate(api) -> None:
    client, engine = api

    with Session(engine) as session, session.begin():
        task_id = seed_student(session, STUDENT, past_tasks=0)

    response = get_estimate(client, task_id)

    assert response.status_code == 200
    assert response.json() == {
        "task_id": str(task_id),
        "student_estimate_minutes": 120,
        "suggested_minutes": 120,
        "has_enough_history": False,
        "source": "student_estimate",
        "history_size": 0,
        "reason": "Not enough study history yet, so this is your own estimate.",
    }


def test_history_lowers_the_suggestion(api) -> None:
    client, engine = api

    with Session(engine) as session, session.begin():
        task_id = seed_student(session, STUDENT, past_tasks=4)

    body = get_estimate(client, task_id).json()

    # Four tasks at 0.5 plus three imaginary tasks at 1.0 -> 5/7.
    assert body["source"] == "baseline"
    assert body["has_enough_history"] is True
    assert body["history_size"] == 4
    assert body["suggested_minutes"] == 85
    assert body["student_estimate_minutes"] == 120


def test_another_students_task_is_not_found(api) -> None:
    client, engine = api

    with Session(engine) as session, session.begin():
        seed_student(session, STUDENT, past_tasks=0)
        other_task = seed_student(session, OTHER, past_tasks=4)

    response = get_estimate(client, other_task)

    assert response.status_code == 404


def test_estimate_does_not_change_the_task(api) -> None:
    client, engine = api

    with Session(engine) as session, session.begin():
        task_id = seed_student(session, STUDENT, past_tasks=4)

    get_estimate(client, task_id)

    with Session(engine) as session:
        record = session.get(AcademicTaskRecord, task_id)

        assert record.estimated_effort_minutes == 120
        assert record.remaining_effort_minutes == 120
