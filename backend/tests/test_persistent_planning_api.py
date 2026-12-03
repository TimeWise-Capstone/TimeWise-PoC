
"""HTTP security and contract tests for the persistent planning router."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import SessionTransactionOrigin
from sqlalchemy.dialects import postgresql

from app.api.v1 import persistent_planning
from app.application.planning.planning_workflow import PlanningWorkflowResult
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.time_interval import TimeInterval
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_plan import StudyPlanRecord


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
OTHER = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
PLAN = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")

TOKEN = "test-only-" + "A" * 40
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
PATH = f"/api/v1/planning/plans/{PLAN}"
BODY = {"evaluated_at": "2026-11-20T08:00:00Z"}


@pytest.fixture
def api(monkeypatch):
    """Exercise the real router without connecting to PostgreSQL."""

    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", TOKEN)
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(STUDENT))

    application = FastAPI()
    application.include_router(persistent_planning.router)

    session = MagicMock()
    session.get_transaction.return_value = SimpleNamespace(
        is_active=True,
        origin=SessionTransactionOrigin.BEGIN,
    )
    session.is_active = True
    session.in_nested_transaction.return_value = False
    session.scalar.return_value = STUDENT

    def test_session():
        yield session

    application.dependency_overrides[
        persistent_planning.get_db_session
    ] = test_session

    with TestClient(application) as client:
        yield client, session


@pytest.mark.parametrize("method", ["GET", "PUT"])
@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer wrong"}],
)
def test_routes_reject_missing_or_invalid_credentials(
    api, method, headers
):
    client, session = api

    response = client.request(
        method,
        PATH,
        headers=headers,
        json=BODY if method == "PUT" else None,
    )

    assert response.status_code == 401
    session.get.assert_not_called()


def test_put_rejects_client_supplied_student_id(api):
    client, session = api

    response = client.put(
        PATH,
        headers=HEADERS,
        json={**BODY, "student_id": str(OTHER)},
    )

    assert response.status_code == 422
    session.get.assert_not_called()


def test_put_requires_existing_student(api):
    client, session = api
    session.scalar.return_value = None

    response = client.put(
        PATH,
        headers=HEADERS,
        json=BODY,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Student record not found."
    session.get.assert_not_called()


def test_put_locks_student_before_reading_plan(api):
    client, session = api
    order = []

    def capture_lock(statement):
        session.begin.return_value.__enter__.assert_called_once_with()
        compiled = str(statement.compile(dialect=postgresql.dialect()))
        assert "FOR UPDATE" in compiled
        assert "FROM students" in compiled
        assert "students.id" in compiled
        assert list(statement.compile().params.values()) == [STUDENT]
        order.append("student_lock")
        return STUDENT

    def read_plan(model, identifier):
        assert model is StudyPlanRecord
        assert identifier == PLAN
        order.append("plan_read")
        return SimpleNamespace(student_id=OTHER)

    session.scalar.side_effect = capture_lock
    session.get.side_effect = read_plan

    response = client.put(PATH, headers=HEADERS, json=BODY)
    assert response.status_code == 404
    assert response.json()["detail"] == "Study plan not found."
    assert order == ["student_lock", "plan_read"]


def test_put_rejects_foreign_plan_id(api):
    client, session = api

    def fake_get(model, identifier):
        if model is StudentRecord:
            return SimpleNamespace(id=STUDENT)

        if model is StudyPlanRecord:
            return SimpleNamespace(student_id=OTHER)

        raise AssertionError("Unexpected database query")

    session.get.side_effect = fake_get

    response = client.put(
        PATH,
        headers=HEADERS,
        json=BODY,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Study plan not found."


def test_put_uses_authenticated_student_and_serializes_blocks(
    api, monkeypatch
):
    client, session = api

    session.get.side_effect = (
        lambda model, identifier: SimpleNamespace(id=STUDENT)
        if model is StudentRecord else None
    )

    start = datetime(
        2026, 11, 20, 9,
        tzinfo=timezone.utc,
    )

    plan = StudyPlan(
        id=PLAN,
        student_id=STUDENT,
        blocks=(
            StudyBlock(
                id=UUID(int=5),
                student_id=STUDENT,
                task_id=UUID(int=6),
                interval=TimeInterval(
                    start,
                    start + timedelta(hours=1),
                ),
            ),
        ),
    )

    called = {}

    class FakePlanningService:
        def __init__(self, inputs_repository, plan_repository):
            pass

        def generate_for_student(self, **kwargs):
            called.update(kwargs)
            return PlanningWorkflowResult(
                ranked_tasks=(),
                allocation=SimpleNamespace(
                    plan=plan,
                    task_allocations=(),
                ),
            )

    monkeypatch.setattr(
        persistent_planning,
        "PersistentPlanningService",
        FakePlanningService,
    )

    response = client.put(
        PATH,
        headers=HEADERS,
        json=BODY,
    )

    assert response.status_code == 200
    assert response.json()["plan_id"] == str(PLAN)
    assert response.json()["total_scheduled_minutes"] == 60
    assert len(response.json()["blocks"]) == 1

    assert called["student_id"] == STUDENT
    assert called["plan_id"] == PLAN
    assert called["max_block_minutes"] == 60

    session.begin.assert_called_once()


def test_get_returns_student_owned_plan(api, monkeypatch):
    client, _ = api
    plan = StudyPlan(id=PLAN, student_id=STUDENT)

    class FakePlanRepository:
        def __init__(self, session):
            pass

        def get_saved_for_student(self, student_id, plan_id):
            assert student_id == STUDENT
            assert plan_id == PLAN
            return SimpleNamespace(plan=plan, result_snapshot=None)

    monkeypatch.setattr(
        persistent_planning,
        "SqlAlchemyStudyPlanRepository",
        FakePlanRepository,
    )

    response = client.get(PATH, headers=HEADERS)

    assert response.status_code == 200
    assert response.json()["plan_id"] == str(PLAN)
    assert response.json()["blocks"] == []


def test_get_hides_inaccessible_plan(api, monkeypatch):
    client, _ = api

    class FakePlanRepository:
        def __init__(self, session):
            pass

        def get_saved_for_student(self, student_id, plan_id):
            assert student_id == STUDENT
            return None

    monkeypatch.setattr(
        persistent_planning,
        "SqlAlchemyStudyPlanRepository",
        FakePlanRepository,
    )

    response = client.get(PATH, headers=HEADERS)

    assert response.status_code == 404
    assert response.json()["detail"] == "Study plan not found."
