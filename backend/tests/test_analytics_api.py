"""Tests for the FA3 analytics endpoints (sqlite, no postgres)."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

# needed so create_all knows about every foreign key target
from app.infrastructure.models import (  # noqa: F401
    academic_task,
    assessment,
    availability,
    commitment,
    course,
    reminder_preference,
    student,
    study_block,
    study_plan,
)
from app.api.v1 import analytics
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_block import StudyBlockRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.orm_base import Base


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
OTHER = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
COURSE = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
OTHER_COURSE = UUID("eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee")

TOKEN = "test-only-" + ("A" * 40)
HEADERS = {"Authorization": f"Bearer {TOKEN}"}


ANALYTICS_PATHS = [
    "/api/v1/analytics/availability",
    "/api/v1/analytics/study-time-summary",
    "/api/v1/analytics/plan-adherence",
    "/api/v1/analytics/study-streak",
    "/api/v1/analytics/activity-heatmap",
    "/api/v1/analytics/recovery-notice",
]


# sqlite drops tzinfo on round-trip; postgres does not.
def _restore_utc_task(target, *_args):
    value = getattr(target, "due_at", None)
    if value is not None and value.tzinfo is None:
        target.due_at = value.replace(tzinfo=timezone.utc)


def _restore_utc_block(target, *_args):
    for attr in ("start_at", "end_at"):
        value = getattr(target, attr, None)
        if value is not None and value.tzinfo is None:
            setattr(target, attr, value.replace(tzinfo=timezone.utc))


def _restore_utc_plan(target, *_args):
    value = getattr(target, "last_generated_at", None)
    if value is not None and value.tzinfo is None:
        target.last_generated_at = value.replace(tzinfo=timezone.utc)


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", TOKEN)
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(STUDENT))

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    event.listen(AcademicTaskRecord, "load", _restore_utc_task)
    event.listen(AcademicTaskRecord, "refresh", _restore_utc_task)
    event.listen(StudyBlockRecord, "load", _restore_utc_block)
    event.listen(StudyBlockRecord, "refresh", _restore_utc_block)
    event.listen(StudyPlanRecord, "load", _restore_utc_plan)
    event.listen(StudyPlanRecord, "refresh", _restore_utc_plan)

    with Session(engine) as session, session.begin():
        session.add_all([
            StudentRecord(id=STUDENT),
            StudentRecord(id=OTHER),
        ])
        session.flush()
        session.add_all([
            CourseRecord(
                id=COURSE, student_id=STUDENT,
                code="INFO49635", name="Capstone", term="Fall 2026",
            ),
            CourseRecord(
                id=OTHER_COURSE, student_id=OTHER,
                code="OTR101", name="Other Course", term="Fall 2026",
            ),
        ])

    app = FastAPI()
    app.include_router(analytics.router)

    def test_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[analytics.get_db_session] = test_session

    try:
        with TestClient(app) as client:
            yield client, engine
    finally:
        event.remove(AcademicTaskRecord, "load", _restore_utc_task)
        event.remove(AcademicTaskRecord, "refresh", _restore_utc_task)
        event.remove(StudyBlockRecord, "load", _restore_utc_block)
        event.remove(StudyBlockRecord, "refresh", _restore_utc_block)
        event.remove(StudyPlanRecord, "load", _restore_utc_plan)
        event.remove(StudyPlanRecord, "refresh", _restore_utc_plan)
        engine.dispose()


def _make_task(
    session, *, remaining=0, estimated=120,
    due_delta_days=5, student_id=STUDENT, course_id=COURSE,
):
    task = AcademicTaskRecord(
        id=uuid4(),
        student_id=student_id,
        course_id=course_id,
        title="Task",
        due_at=datetime.now(timezone.utc) + timedelta(days=due_delta_days),
        weight_percent=Decimal("10"),
        estimated_effort_minutes=estimated,
        remaining_effort_minutes=remaining,
        difficulty=3,
    )
    session.add(task)
    return task


def _make_plan(session, *, student_id=STUDENT, generated_at=None):
    plan = StudyPlanRecord(
        id=uuid4(),
        student_id=student_id,
        last_generated_at=generated_at,
    )
    session.add(plan)
    return plan


def _make_block(session, plan, task, *, start, end, student_id=STUDENT):
    block = StudyBlockRecord(
        id=uuid4(),
        plan_id=plan.id,
        student_id=student_id,
        task_id=task.id,
        start_at=start,
        end_at=end,
    )
    session.add(block)
    return block


@pytest.mark.parametrize("path", ANALYTICS_PATHS)
def test_endpoints_require_auth(api, path):
    client, _ = api
    assert client.get(path).status_code == 401


def test_availability_reports_what_is_stored(api):
    client, engine = api

    empty = client.get(
        "/api/v1/analytics/availability", headers=HEADERS,
    ).json()
    assert empty == {"has_persistent_tasks": False, "has_latest_plan": False}

    with Session(engine) as session, session.begin():
        _make_task(session, remaining=60, estimated=120)
        _make_plan(session, generated_at=datetime.now(timezone.utc))

    full = client.get(
        "/api/v1/analytics/availability", headers=HEADERS,
    ).json()
    assert full == {"has_persistent_tasks": True, "has_latest_plan": True}


def test_study_time_summary_sums_estimated_and_actual(api):
    client, engine = api

    with Session(engine) as session, session.begin():
        _make_task(session, estimated=120, remaining=30)   # consumed 90
        _make_task(session, estimated=60, remaining=0)     # consumed 60
        _make_task(session, estimated=90, remaining=90)    # consumed 0

    data = client.get(
        "/api/v1/analytics/study-time-summary", headers=HEADERS,
    ).json()
    assert data["planned_total_minutes"] == 270
    assert data["actual_total_minutes"] == 150
    assert data["remaining_total_minutes"] == 120
    assert data["on_track"] is True


def test_study_time_summary_flags_behind_when_remaining_exceeds_estimate(api):
    client, engine = api

    with Session(engine) as session, session.begin():
        task = _make_task(session, estimated=60, remaining=60,
                          due_delta_days=10)
        # simulate FA2 reconciliation that bumped remaining past estimate
        task.remaining_effort_minutes = 120

    data = client.get(
        "/api/v1/analytics/study-time-summary", headers=HEADERS,
    ).json()
    assert data["on_track"] is False


def test_plan_adherence_counts_scheduled_vs_consumed(api):
    client, engine = api
    now = datetime.now(timezone.utc)

    with Session(engine) as session, session.begin():
        plan = _make_plan(session, generated_at=now)
        t1 = _make_task(session, estimated=120, remaining=60)  # consumed 60
        t2 = _make_task(session, estimated=60, remaining=0)    # consumed 60
        _make_block(session, plan, t1,
                    start=now - timedelta(hours=3),
                    end=now - timedelta(hours=1))              # 120 min
        _make_block(session, plan, t2,
                    start=now, end=now + timedelta(hours=1))   # 60 min

    data = client.get(
        "/api/v1/analytics/plan-adherence", headers=HEADERS,
    ).json()
    assert data["scheduled_minutes"] == 180
    assert data["consumed_minutes"] == 120
    # consumed 120 / scheduled 180 ~= 0.6667
    assert abs(data["adherence_ratio"] - 0.6667) < 0.001
    assert data["completed_tasks"] == 1
    assert data["total_tasks"] == 2


def test_plan_adherence_returns_zero_ratio_when_nothing_scheduled(api):
    client, _ = api
    data = client.get(
        "/api/v1/analytics/plan-adherence", headers=HEADERS,
    ).json()
    assert data == {
        "scheduled_minutes": 0,
        "consumed_minutes": 0,
        "adherence_ratio": 0.0,
        "completed_tasks": 0,
        "total_tasks": 0,
    }


def test_study_streak_counts_consecutive_days_with_blocks(api):
    client, engine = api
    now = datetime.now(timezone.utc)
    # noon UTC so the test is stable regardless of wall-clock time of day
    noon_today = datetime.combine(
        now.date(), datetime.min.time().replace(hour=12),
        tzinfo=timezone.utc,
    )

    with Session(engine) as session, session.begin():
        plan = _make_plan(session, generated_at=now)
        task = _make_task(session, estimated=60, remaining=60)
        for days_ago in (0, 1, 2):
            start = noon_today - timedelta(days=days_ago)
            _make_block(session, plan, task,
                        start=start, end=start + timedelta(hours=1))
        # one isolated older day inside the 30-day window
        start = noon_today - timedelta(days=10)
        _make_block(session, plan, task,
                    start=start, end=start + timedelta(hours=1))

    data = client.get(
        "/api/v1/analytics/study-streak", headers=HEADERS,
    ).json()
    assert data["current_day_streak"] == 3
    assert data["longest_day_streak"] == 3
    assert data["streak_window_days"] == 30


def test_activity_heatmap_spans_fourteen_days(api):
    client, engine = api
    now = datetime.now(timezone.utc)

    with Session(engine) as session, session.begin():
        plan = _make_plan(session, generated_at=now)
        task = _make_task(session, estimated=60, remaining=60)
        start = now - timedelta(days=1, hours=2)
        _make_block(session, plan, task,
                    start=start, end=start + timedelta(minutes=90))

    data = client.get(
        "/api/v1/analytics/activity-heatmap", headers=HEADERS,
    ).json()
    assert data["window_days"] == 14
    assert len(data["days"]) == 14
    assert sum(d["scheduled_minutes"] for d in data["days"]) == 90
    # block ended before now, so actual equals scheduled
    assert sum(d["actual_minutes"] for d in data["days"]) == 90


def test_recovery_notice_flags_stale_plan_when_effort_reconciled(api):
    client, engine = api
    now = datetime.now(timezone.utc)

    with Session(engine) as session, session.begin():
        _make_plan(session, generated_at=now - timedelta(days=2))
        _make_task(session, estimated=120, remaining=60)  # consumed 60

    data = client.get(
        "/api/v1/analytics/recovery-notice", headers=HEADERS,
    ).json()
    assert data["has_reconciled_effort"] is True
    assert data["plan_is_stale"] is True
    assert data["plan_generated_at"] is not None


def test_recovery_notice_quiet_when_no_plan(api):
    client, _ = api
    data = client.get(
        "/api/v1/analytics/recovery-notice", headers=HEADERS,
    ).json()
    assert data == {
        "plan_generated_at": None,
        "has_reconciled_effort": False,
        "plan_is_stale": False,
    }


def test_recovery_notice_quiet_when_no_effort_reconciled(api):
    client, engine = api
    now = datetime.now(timezone.utc)

    with Session(engine) as session, session.begin():
        _make_plan(session, generated_at=now)
        _make_task(session, estimated=120, remaining=120)  # no progress yet

    data = client.get(
        "/api/v1/analytics/recovery-notice", headers=HEADERS,
    ).json()
    assert data["has_reconciled_effort"] is False
    assert data["plan_is_stale"] is False


def test_other_students_data_is_not_reported(api):
    client, engine = api
    now = datetime.now(timezone.utc)

    with Session(engine) as session, session.begin():
        other_plan = _make_plan(session, student_id=OTHER, generated_at=now)
        other_task = _make_task(
            session, student_id=OTHER, course_id=OTHER_COURSE,
            estimated=120, remaining=30,
        )
        _make_block(
            session, other_plan, other_task,
            student_id=OTHER,
            start=now - timedelta(hours=2),
            end=now - timedelta(hours=1),
        )

    summary = client.get(
        "/api/v1/analytics/study-time-summary", headers=HEADERS,
    ).json()
    assert summary["planned_total_minutes"] == 0

    adherence = client.get(
        "/api/v1/analytics/plan-adherence", headers=HEADERS,
    ).json()
    assert adherence == {
        "scheduled_minutes": 0, "consumed_minutes": 0,
        "adherence_ratio": 0.0,
        "completed_tasks": 0, "total_tasks": 0,
    }

    availability = client.get(
        "/api/v1/analytics/availability", headers=HEADERS,
    ).json()
    assert availability == {
        "has_persistent_tasks": False,
        "has_latest_plan": False,
    }
