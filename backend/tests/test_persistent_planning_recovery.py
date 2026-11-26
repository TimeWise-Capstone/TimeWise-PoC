"""No-PostgreSQL HTTP tests for persistent planning recovery."""

from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import SessionTransactionOrigin

from app.api.v1 import persistent_planning
from app.api.v1.persistent_planning_adapter import study_plan_to_response
from app.application.planning.planning_snapshot import build_planning_snapshot
from app.application.planning.planning_workflow import run_planning_workflow
from app.application.ports.study_plan_repository import SavedStudyPlan
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.time_interval import TimeInterval
from app.infrastructure.models.student import StudentRecord

STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
OTHER = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
PLAN = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
TOKEN = "test-only-" + "A" * 40
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
PLAN_PATH = f"/api/v1/planning/plans/{PLAN}"
LATEST_PATH = "/api/v1/planning/plans/latest"
EVALUATED_AT = datetime(2026, 11, 20, 8, tzinfo=timezone.utc)


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", TOKEN)
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(STUDENT))

    app = FastAPI()
    app.include_router(persistent_planning.router)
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

    app.dependency_overrides[
        persistent_planning.get_db_session
    ] = test_session
    with TestClient(app) as client:
        yield client, session


def test_put_and_get_return_identical_explainability_without_postgres(
    api, monkeypatch
):
    client, session = api
    task = AcademicTask(
        id=uuid4(),
        course_id=uuid4(),
        title="Historical Priority Task",
        due_at=datetime(2026, 11, 22, 17, tzinfo=timezone.utc),
        weight_percent=Decimal("25"),
        estimated_effort_minutes=120,
        remaining_effort_minutes=90,
        difficulty=3,
    )
    availability = AvailabilityWindow(
        id=uuid4(),
        student_id=STUDENT,
        interval=TimeInterval(
            datetime(2026, 11, 20, 9, tzinfo=timezone.utc),
            datetime(2026, 11, 20, 12, tzinfo=timezone.utc),
        ),
    )
    workflow = run_planning_workflow(
        student_id=STUDENT,
        plan_id=PLAN,
        evaluated_at=EVALUATED_AT,
        tasks=(task,),
        availability=(availability,),
        commitments=(),
    )
    snapshot = build_planning_snapshot(
        workflow,
        evaluated_at=EVALUATED_AT,
    )
    saved = SavedStudyPlan(
        plan=workflow.allocation.plan,
        result_snapshot=snapshot,
        last_generated_at=EVALUATED_AT,
    )

    class FakeService:
        def __init__(self, inputs_repository, plan_repository):
            pass

        def generate_for_student(self, **kwargs):
            assert kwargs["student_id"] == STUDENT
            assert kwargs["plan_id"] == PLAN
            return workflow

    class FakeRepository:
        def __init__(self, session):
            pass

        def get_saved_for_student(self, student_id, plan_id):
            assert (student_id, plan_id) == (STUDENT, PLAN)
            return saved

    monkeypatch.setattr(persistent_planning, "PersistentPlanningService", FakeService)
    monkeypatch.setattr(
        persistent_planning, "SqlAlchemyStudyPlanRepository", FakeRepository
    )
    session.get.side_effect = (
        lambda model, identifier: SimpleNamespace(id=STUDENT)
        if model is StudentRecord else None
    )

    generated = client.put(
        PLAN_PATH,
        headers=HEADERS,
        json={"evaluated_at": EVALUATED_AT.isoformat()},
    )
    retrieved = client.get(PLAN_PATH, headers=HEADERS)

    assert generated.status_code == 200, generated.text
    assert retrieved.status_code == 200, retrieved.text
    assert retrieved.json() == generated.json()
    body = retrieved.json()
    assert body["explanation_available"] is True
    assert body["priorities"][0]["task_id"] == str(task.id)
    assert body["priorities"][0]["contributions"]
    assert body["allocations"][0]["task_id"] == str(task.id)
    assert body["total_scheduled_minutes"] == 90


def test_get_preserves_saved_reason_and_score_without_recomputation(
    api, monkeypatch
):
    client, _ = api
    task_id = uuid4()
    snapshot = {
        "schema_version": 1,
        "evaluated_at": "2026-11-19T08:00:00+00:00",
        "priorities": [{
            "rank": 1,
            "task_id": str(task_id),
            "total_score": "42.25",
            "available_minutes_before_deadline": 15,
            "capacity_shortfall_minutes": 75,
            "contributions": [{
                "factor": "capacity",
                "points": "42.25",
                "reason": "Historical capacity calculation; do not recalculate.",
            }],
        }],
        "allocations": [{
            "task_id": str(task_id),
            "allocated_minutes": 15,
            "unallocated_minutes": 75,
        }],
    }
    saved = SavedStudyPlan(
        plan=StudyPlan(id=PLAN, student_id=STUDENT),
        result_snapshot=snapshot,
        last_generated_at=EVALUATED_AT,
    )

    class FakeRepository:
        def __init__(self, session):
            pass

        def get_saved_for_student(self, student_id, plan_id):
            assert (student_id, plan_id) == (STUDENT, PLAN)
            return saved

    monkeypatch.setattr(
        persistent_planning, "SqlAlchemyStudyPlanRepository", FakeRepository
    )
    response = client.get(PLAN_PATH, headers=HEADERS)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["priorities"][0]["total_score"] == "42.25"
    assert body["priorities"][0]["contributions"][0]["reason"] == (
        "Historical capacity calculation; do not recalculate."
    )
    assert body["allocations"][0]["unallocated_minutes"] == 75
    assert datetime.fromisoformat(body["evaluated_at"]) == datetime(
        2026, 11, 19, 8, tzinfo=timezone.utc
    )


def test_legacy_plan_is_retrievable_without_false_explanations(
    api, monkeypatch
):
    client, _ = api
    legacy = SavedStudyPlan(
        plan=StudyPlan(id=PLAN, student_id=STUDENT),
        result_snapshot=None,
        last_generated_at=None,
    )

    class FakeRepository:
        def __init__(self, session):
            pass

        def get_saved_for_student(self, student_id, plan_id):
            assert (student_id, plan_id) == (STUDENT, PLAN)
            return legacy

    monkeypatch.setattr(
        persistent_planning, "SqlAlchemyStudyPlanRepository", FakeRepository
    )
    response = client.get(PLAN_PATH, headers=HEADERS)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["explanation_available"] is False
    assert body["evaluated_at"] is None
    assert body["priorities"] == []
    assert body["allocations"] == []


def test_latest_plan_is_student_scoped_and_route_is_reachable(
    api, monkeypatch
):
    client, _ = api
    saved = SavedStudyPlan(
        plan=StudyPlan(id=PLAN, student_id=STUDENT),
        result_snapshot={
            "schema_version": 1,
            "evaluated_at": EVALUATED_AT.isoformat(),
            "priorities": [],
            "allocations": [],
        },
        last_generated_at=EVALUATED_AT,
    )
    seen = []

    class FakeRepository:
        def __init__(self, session):
            pass

        def get_latest_saved_for_student(self, student_id):
            seen.append(student_id)
            return saved

    monkeypatch.setattr(
        persistent_planning, "SqlAlchemyStudyPlanRepository", FakeRepository
    )
    assert client.get(LATEST_PATH).status_code == 401
    response = client.get(LATEST_PATH, headers=HEADERS)
    assert response.status_code == 200, response.text
    assert response.json()["plan_id"] == str(PLAN)
    assert response.json()["explanation_available"] is True
    assert seen == [STUDENT]


def test_latest_plan_not_found_returns_404(api, monkeypatch):
    client, _ = api

    class FakeRepository:
        def __init__(self, session):
            pass

        def get_latest_saved_for_student(self, student_id):
            assert student_id == STUDENT
            return None

    monkeypatch.setattr(
        persistent_planning, "SqlAlchemyStudyPlanRepository", FakeRepository
    )
    response = client.get(LATEST_PATH, headers=HEADERS)
    assert response.status_code == 404
    assert response.json()["detail"] == "Study plan not found."


def test_adapter_rejects_unsupported_historical_snapshot_version():
    with pytest.raises(ValueError, match="Unsupported study-plan snapshot"):
        study_plan_to_response(
            StudyPlan(id=PLAN, student_id=STUDENT),
            result_snapshot={
                "schema_version": 999,
                "evaluated_at": EVALUATED_AT.isoformat(),
                "priorities": [],
                "allocations": [],
            },
        )
