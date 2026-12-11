"""Authentication and student-scope boundaries across every API (TIM-221).

Two checks run against the real application, its real routers and
repositories, on an in-memory SQLite database:

1. Every operation in the OpenAPI schema, except the public health check,
   rejects requests without a valid bearer token. The list comes from the
   app itself, so a new endpoint is covered as soon as it is added.
2. Student B can't read, change or delete student A's records in any
   functional area by guessing their IDs, and B's lists never include
   A's data.
"""

import re
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.v1.persistent_planning import get_db_session
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.assessment import AssessmentRecord
from app.infrastructure.models.availability import AvailabilityWindowRecord
from app.infrastructure.models.commitment import CommitmentRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.orm_base import Base
from app.main import create_app


STUDENT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
STUDENT_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
TOKEN_A = "boundary-test-A-" + ("a" * 32)
TOKEN_B = "boundary-test-B-" + ("b" * 32)

PUBLIC_OPERATIONS = {
    ("GET", "/api/v1/health"),
    # Stateless planner demo, mounted only in local-demo development and
    # never in staging or production (S24.7, test_demo_route_security.py).
    ("POST", "/api/v1/demo/planning/generate"),
}

START = datetime(2026, 12, 14, 14, 0, tzinfo=timezone.utc)


def _operations() -> list[tuple[str, str]]:
    app = create_app()

    return sorted(
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
        if (method.upper(), path) not in PUBLIC_OPERATIONS
    )


@pytest.fixture
def environment(monkeypatch):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", TOKEN_A)
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(STUDENT_A))
    monkeypatch.setenv("TIMEWISE_RESOURCE_RANKING", "keyword")


@pytest.fixture
def api(environment, monkeypatch):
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

    with Session(engine) as session, session.begin():
        session.add_all([StudentRecord(id=STUDENT_A), StudentRecord(id=STUDENT_B)])

    application = create_app()

    def test_session():
        with Session(engine) as session:
            yield session

    application.dependency_overrides[get_db_session] = test_session

    def as_student(student: UUID, token: str) -> dict:
        monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", token)
        monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(student))
        return {"Authorization": f"Bearer {token}"}

    with TestClient(application) as client:
        yield client, engine, as_student

    engine.dispose()


def _fill(path: str) -> str:
    return re.sub(r"\{[^}]+\}", lambda _: str(uuid4()), path)


@pytest.mark.parametrize("method,path", _operations())
def test_every_operation_rejects_missing_token(environment, method, path):
    with TestClient(create_app()) as client:
        response = client.request(method, _fill(path), json={})

    assert response.status_code == 401, response.text


@pytest.mark.parametrize("method,path", _operations())
def test_every_operation_rejects_invalid_token(environment, method, path):
    headers = {"Authorization": "Bearer not-the-configured-token-" + ("x" * 24)}

    with TestClient(create_app()) as client:
        response = client.request(method, _fill(path), json={}, headers=headers)

    assert response.status_code == 401, response.text


def test_operation_list_covers_every_functional_area():
    paths = {path for _, path in _operations()}

    for prefix in (
        "/api/v1/courses",
        "/api/v1/syllabus",
        "/api/v1/scheduling-inputs",
        "/api/v1/planning",
        "/api/v1/analytics",
        "/api/v1/resources",
        "/api/v1/effort-estimates",
    ):
        assert any(path.startswith(prefix) for path in paths), prefix


def _seed_student_a(client, headers) -> dict:
    ids = {name: uuid4() for name in (
        "course", "assessment", "task", "window", "commitment",
    )}

    responses = [
        client.put(
            f"/api/v1/courses/{ids['course']}",
            headers=headers,
            json={"code": "SEC101", "name": "Boundaries", "term": "Fall 2026"},
        ),
        client.put(
            f"/api/v1/courses/{ids['course']}/assessments/{ids['assessment']}",
            headers=headers,
            json={
                "title": "Midterm",
                "due_at": (START + timedelta(days=7)).isoformat(),
                "weight_percent": "25",
                "estimated_effort_minutes": 120,
                "difficulty": 3,
            },
        ),
        client.put(
            f"/api/v1/scheduling-inputs/tasks/{ids['task']}",
            headers=headers,
            json={
                "course_id": str(ids["course"]),
                "title": "Lab report",
                "due_at": (START + timedelta(days=5)).isoformat(),
                "weight_percent": "10",
                "estimated_effort_minutes": 90,
                "remaining_effort_minutes": 90,
                "difficulty": 2,
            },
        ),
        client.put(
            f"/api/v1/scheduling-inputs/availability/{ids['window']}",
            headers=headers,
            json={"interval": {
                "start_at": START.isoformat(),
                "end_at": (START + timedelta(hours=3)).isoformat(),
            }},
        ),
        client.put(
            f"/api/v1/scheduling-inputs/commitments/{ids['commitment']}",
            headers=headers,
            json={
                "title": "Shift",
                "interval": {
                    "start_at": (START + timedelta(days=1)).isoformat(),
                    "end_at": (START + timedelta(days=1, hours=4)).isoformat(),
                },
            },
        ),
    ]

    for response in responses:
        assert response.status_code == 200, response.text

    return ids


def _snapshot(engine) -> dict:
    with Session(engine) as session:
        return {
            model.__tablename__: sorted(
                (str(row.id), str(row.student_id))
                for row in session.scalars(select(model))
            )
            for model in (
                CourseRecord,
                AcademicTaskRecord,
                AvailabilityWindowRecord,
                CommitmentRecord,
            )
        } | {
            "assessments": session.scalar(
                select(func.count()).select_from(AssessmentRecord)
            ),
        }


def test_other_student_cannot_reach_records_by_id(api):
    client, engine, as_student = api
    ids = _seed_student_a(client, as_student(STUDENT_A, TOKEN_A))
    before = _snapshot(engine)

    b = as_student(STUDENT_B, TOKEN_B)
    course = ids["course"]
    attempts = {
        "read course": client.get(f"/api/v1/courses/{course}", headers=b),
        "overwrite course": client.put(
            f"/api/v1/courses/{course}", headers=b,
            json={"code": "HACK1", "name": "Taken", "term": "Fall 2026"},
        ),
        "delete course": client.delete(f"/api/v1/courses/{course}", headers=b),
        "list assessments": client.get(
            f"/api/v1/courses/{course}/assessments", headers=b,
        ),
        "overwrite assessment": client.put(
            f"/api/v1/courses/{course}/assessments/{ids['assessment']}",
            headers=b,
            json={
                "title": "Changed", "due_at": START.isoformat(),
                "weight_percent": "1", "estimated_effort_minutes": 5,
                "difficulty": 1,
            },
        ),
        "delete assessment": client.delete(
            f"/api/v1/courses/{course}/assessments/{ids['assessment']}",
            headers=b,
        ),
        "confirm assessment": client.post(
            f"/api/v1/courses/{course}/assessments/{ids['assessment']}/confirm",
            headers=b,
        ),
        "overwrite task": client.put(
            f"/api/v1/scheduling-inputs/tasks/{ids['task']}", headers=b,
            json={
                "course_id": str(course), "title": "Changed",
                "due_at": START.isoformat(), "weight_percent": "1",
                "estimated_effort_minutes": 5, "remaining_effort_minutes": 5,
                "difficulty": 1,
            },
        ),
        "overwrite availability": client.put(
            f"/api/v1/scheduling-inputs/availability/{ids['window']}",
            headers=b,
            json={"interval": {
                "start_at": START.isoformat(),
                "end_at": (START + timedelta(hours=1)).isoformat(),
            }},
        ),
        "overwrite commitment": client.put(
            f"/api/v1/scheduling-inputs/commitments/{ids['commitment']}",
            headers=b,
            json={"title": "Changed", "interval": {
                "start_at": START.isoformat(),
                "end_at": (START + timedelta(hours=1)).isoformat(),
            }},
        ),
        "recommend with course": client.post(
            "/api/v1/resources/recommendations", headers=b,
            json={"topic": "boundaries", "course_id": str(course)},
        ),
        "recommend with task": client.post(
            "/api/v1/resources/recommendations", headers=b,
            json={"topic": "boundaries", "task_id": str(ids["task"])},
        ),
        "effort estimate": client.get(
            f"/api/v1/effort-estimates/tasks/{ids['task']}", headers=b,
        ),
    }

    # 404, not 403, so B can't even learn that the ID exists.
    unexpected = {
        name: (response.status_code, response.text)
        for name, response in attempts.items()
        if response.status_code != 404
    }

    assert unexpected == {}
    assert _snapshot(engine) == before


def test_other_students_lists_never_include_a_records(api):
    client, _, as_student = api
    _seed_student_a(client, as_student(STUDENT_A, TOKEN_A))

    b = as_student(STUDENT_B, TOKEN_B)

    for path in (
        "/api/v1/courses",
        "/api/v1/scheduling-inputs/tasks",
        "/api/v1/scheduling-inputs/availability",
        "/api/v1/scheduling-inputs/commitments",
        "/api/v1/resources/feedback",
    ):
        response = client.get(path, headers=b)

        assert response.status_code == 200, (path, response.text)
        assert response.json() == [], path


def test_student_identity_comes_only_from_the_token(api):
    client, engine, as_student = api
    a = as_student(STUDENT_A, TOKEN_A)
    course = uuid4()

    # A client-supplied student_id is rejected outright, never trusted.
    response = client.put(
        f"/api/v1/courses/{course}", headers=a,
        json={
            "code": "SEC102", "name": "Spoof", "term": "Fall 2026",
            "student_id": str(STUDENT_B),
        },
    )

    assert response.status_code == 422

    with Session(engine) as session:
        assert session.get(CourseRecord, course) is None
