"""Tests for the FA1 assessment endpoints (sqlite, no postgres)."""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

# needed so create_all knows about all the foreign keys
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
from app.api.v1 import assessments
from app.application.intake.assessment_service import (
    AssessmentService,
    planning_task_id_for,
)
from app.application.planning.assessment_inputs import PlanningInputService
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.assessment import AssessmentRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.orm_base import Base
from app.infrastructure.repositories.assessment_repository import (
    SqlAlchemyAssessmentRepository,
)


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
OTHER = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
COURSE = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
OTHER_COURSE = UUID("dddddddd-dddd-4ddd-8ddd-dddddddddddd")

TOKEN = "test-only-" + ("A" * 40)
HEADERS = {"Authorization": f"Bearer {TOKEN}"}

BODY = {
    "title": " Assignment 1 ",
    "due_at": "2026-11-20T23:59:00-05:00",
    "weight_percent": "15",
    "estimated_effort_minutes": 240,
    "difficulty": 3,
}


def _path(course_id=COURSE, assessment_id=None):
    base = f"/api/v1/courses/{course_id}/assessments"
    return base if assessment_id is None else f"{base}/{assessment_id}"


def _restore_utc(target, *_args):
    # sqlite loses the timezone, postgres doesnt
    value = getattr(target, "due_at", None)
    if value is not None and value.tzinfo is None:
        target.due_at = value.replace(tzinfo=timezone.utc)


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

    for model in (AssessmentRecord, AcademicTaskRecord):
        event.listen(model, "load", _restore_utc)
        event.listen(model, "refresh", _restore_utc)

    with Session(engine) as session, session.begin():
        session.add_all([StudentRecord(id=STUDENT), StudentRecord(id=OTHER)])
        session.flush()
        session.add_all([
            CourseRecord(id=COURSE, student_id=STUDENT, code="INFO49635",
                         name="Capstone", term="Fall 2026"),
            CourseRecord(id=OTHER_COURSE, student_id=OTHER, code="OTHER101",
                         name="Other Student Course", term="Fall 2026"),
        ])

    app = FastAPI()
    app.include_router(assessments.router)

    def test_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[assessments.get_db_session] = test_session

    try:
        with TestClient(app) as client:
            yield client, engine
    finally:
        for model in (AssessmentRecord, AcademicTaskRecord):
            event.remove(model, "load", _restore_utc)
            event.remove(model, "refresh", _restore_utc)
        engine.dispose()


@pytest.mark.parametrize("method,path", [
    ("GET", _path()),
    ("PUT", _path(assessment_id=uuid4())),
    ("POST", _path(assessment_id=uuid4()) + "/confirm"),
])
def test_routes_need_auth(api, method, path):
    client, _ = api
    response = client.request(method, path, json=BODY if method == "PUT" else None)
    assert response.status_code == 401


def test_create_and_list(api):
    client, _ = api
    assessment_id = uuid4()

    created = client.put(_path(assessment_id=assessment_id), headers=HEADERS, json=BODY)

    assert created.status_code == 200
    assert created.json()["title"] == "Assignment 1"
    assert created.json()["confirmed"] is False

    listed = client.get(_path(), headers=HEADERS)
    assert [a["id"] for a in listed.json()] == [str(assessment_id)]


def test_cant_set_confirmed_directly(api):
    client, _ = api
    response = client.put(_path(assessment_id=uuid4()), headers=HEADERS,
                          json={**BODY, "confirmed": True})
    assert response.status_code == 422


@pytest.mark.parametrize("change", [
    {"weight_percent": "150"},
    {"difficulty": 9},
    {"estimated_effort_minutes": 0},
    {"title": "   "},
    {"due_at": "2026-11-20T23:59:00"},
])
def test_bad_values_rejected(api, change):
    client, engine = api
    response = client.put(_path(assessment_id=uuid4()), headers=HEADERS,
                          json={**BODY, **change})

    assert response.status_code == 422
    with Session(engine) as session:
        assert session.scalars(select(AssessmentRecord)).all() == []


def test_other_students_course_is_404(api):
    client, _ = api
    assert client.get(_path(OTHER_COURSE), headers=HEADERS).status_code == 404
    assert client.put(_path(OTHER_COURSE, uuid4()), headers=HEADERS,
                      json=BODY).status_code == 404


def test_cant_overwrite_other_students_assessment(api):
    client, engine = api
    foreign_id = uuid4()

    with Session(engine) as session, session.begin():
        session.add(AssessmentRecord(
            id=foreign_id, course_id=OTHER_COURSE, title="Not yours",
            due_at=datetime(2026, 11, 20, tzinfo=timezone.utc),
            weight_percent=10, estimated_effort_minutes=60, difficulty=2,
        ))

    response = client.put(_path(assessment_id=foreign_id), headers=HEADERS, json=BODY)
    assert response.status_code == 404

    with Session(engine) as session:
        assert session.get(AssessmentRecord, foreign_id).title == "Not yours"


def test_draft_can_be_edited(api):
    client, _ = api
    assessment_id = uuid4()
    client.put(_path(assessment_id=assessment_id), headers=HEADERS, json=BODY)

    edited = client.put(_path(assessment_id=assessment_id), headers=HEADERS,
                        json={**BODY, "title": "Assignment 1 (fixed)"})

    assert edited.status_code == 200
    assert edited.json()["title"] == "Assignment 1 (fixed)"


def test_edited_assessment_persists_and_confirmed_task_uses_edits(api):
    """A successful edit must survive a new read and feed FA2's task."""
    client, engine = api
    assessment_id = uuid4()
    path = _path(assessment_id=assessment_id)
    created = client.put(path, headers=HEADERS, json=BODY)
    assert created.status_code == 200

    corrected = {
        **BODY,
        "title": "Updated Capstone Assignment",
        "weight_percent": "35",
        "due_at": "2026-11-25T23:59:00-05:00",
        "estimated_effort_minutes": 180,
        "difficulty": 4,
    }
    edited = client.put(path, headers=HEADERS, json=corrected)
    assert edited.status_code == 200
    assert edited.json()["title"] == corrected["title"]

    reloaded = client.get(_path(), headers=HEADERS)
    assert reloaded.status_code == 200
    assert len(reloaded.json()) == 1
    saved = reloaded.json()[0]
    assert saved["title"] == corrected["title"]
    assert Decimal(saved["weight_percent"]) == Decimal("35")
    assert datetime.fromisoformat(saved["due_at"]).date().isoformat() == "2026-11-25"
    assert saved["estimated_effort_minutes"] == 180
    assert saved["difficulty"] == 4
    assert saved["confirmed"] is False

    confirmed = client.post(path + "/confirm", headers=HEADERS)
    assert confirmed.status_code == 200
    assert confirmed.json()["planning_task_id"] == str(
        planning_task_id_for(assessment_id)
    )
    with Session(engine) as session:
        task = session.get(AcademicTaskRecord, planning_task_id_for(assessment_id))
        assert task is not None
        assert task.title == corrected["title"]
        assert Decimal(str(task.weight_percent)) == Decimal("35")
        assert task.estimated_effort_minutes == 180
        assert task.remaining_effort_minutes == 180
        assert task.difficulty == 4
        assert task.source_assessment_id == assessment_id


def test_confirm_makes_one_task(api):
    client, engine = api
    assessment_id = uuid4()
    client.put(_path(assessment_id=assessment_id), headers=HEADERS, json=BODY)

    first = client.post(_path(assessment_id=assessment_id) + "/confirm", headers=HEADERS)
    again = client.post(_path(assessment_id=assessment_id) + "/confirm", headers=HEADERS)

    assert first.status_code == 200
    assert again.status_code == 200
    assert first.json()["confirmed"] is True
    assert first.json()["planning_task_id"] == str(planning_task_id_for(assessment_id))

    with Session(engine) as session:
        tasks = session.scalars(select(AcademicTaskRecord)).all()
        assert len(tasks) == 1
        assert tasks[0].source_assessment_id == assessment_id
        assert tasks[0].student_id == STUDENT


def test_confirmed_cant_be_edited(api):
    client, _ = api
    assessment_id = uuid4()
    client.put(_path(assessment_id=assessment_id), headers=HEADERS, json=BODY)
    client.post(_path(assessment_id=assessment_id) + "/confirm", headers=HEADERS)

    response = client.put(_path(assessment_id=assessment_id), headers=HEADERS,
                          json={**BODY, "weight_percent": "50"})
    assert response.status_code == 409


def test_drafts_not_sent_to_planning(api):
    client, engine = api
    draft_id, confirmed_id = uuid4(), uuid4()
    client.put(_path(assessment_id=draft_id), headers=HEADERS, json=BODY)
    client.put(_path(assessment_id=confirmed_id), headers=HEADERS,
               json={**BODY, "title": "Midterm"})
    client.post(_path(assessment_id=confirmed_id) + "/confirm", headers=HEADERS)

    with Session(engine) as session:
        service = AssessmentService(SqlAlchemyAssessmentRepository(session))
        planning = PlanningInputService(service).for_student(STUDENT)

    assert [a.id for a in planning] == [confirmed_id]


def test_confirm_unknown_is_404(api):
    client, _ = api
    response = client.post(_path(assessment_id=uuid4()) + "/confirm", headers=HEADERS)
    assert response.status_code == 404


def test_delete_draft(api):
    client, engine = api
    assessment_id = uuid4()
    client.put(_path(assessment_id=assessment_id), headers=HEADERS, json=BODY)

    response = client.delete(_path(assessment_id=assessment_id), headers=HEADERS)

    assert response.status_code == 204
    assert client.get(_path(), headers=HEADERS).json() == []


def test_cant_delete_confirmed(api):
    client, _ = api
    assessment_id = uuid4()
    client.put(_path(assessment_id=assessment_id), headers=HEADERS, json=BODY)
    client.post(_path(assessment_id=assessment_id) + "/confirm", headers=HEADERS)

    response = client.delete(_path(assessment_id=assessment_id), headers=HEADERS)
    assert response.status_code == 409


def test_cant_delete_other_students_assessment(api):
    client, _ = api
    response = client.delete(_path(OTHER_COURSE, uuid4()), headers=HEADERS)
    assert response.status_code == 404


@contextmanager
def capture_assessment_selects(engine):
    """Observe executed SELECTs and their PostgreSQL lock clauses."""

    queries = []

    def capture(
        connection,
        cursor,
        statement,
        parameters,
        context,
        executemany,
    ):
        compiled = context.compiled

        if compiled is None:
            return

        expression = compiled.statement

        if not getattr(expression, "is_select", False):
            return

        pg_statement = expression.compile(
            dialect=postgresql.dialect()
        )

        sql = " ".join(str(pg_statement).split())

        executed_params = tuple(
            context.compiled_parameters[0].values()
        )

        queries.append((sql, executed_params))

    event.listen(
        engine,
        "before_cursor_execute",
        capture,
    )

    try:
        yield queries
    finally:
        event.remove(
            engine,
            "before_cursor_execute",
            capture,
        )


@pytest.mark.parametrize(
    "method,expected_status",
    [
        ("PUT", 200),
        ("POST", 200),
        ("DELETE", 204),
    ],
)
def test_assessment_mutation_locks_student_before_course_access(
    api, method, expected_status
):
    client, engine = api

    assessment_id = uuid4()
    path = _path(assessment_id=assessment_id)

    if method != "PUT":
        seeded = client.put(
            path,
            headers=HEADERS,
            json=BODY,
        )

        assert seeded.status_code == 200, seeded.text

    request_path = (
        path + "/confirm"
        if method == "POST"
        else path
    )

    with capture_assessment_selects(engine) as queries:

        response = client.request(
            method,
            request_path,
            headers=HEADERS,
            json=BODY if method == "PUT" else None,
        )

    assert response.status_code == expected_status, response.text

    assert len(queries) >= 2

    student_sql, student_params = queries[0]
    course_sql, _ = queries[1]

    assert student_sql.startswith("SELECT students.id")
    assert "FROM students" in student_sql
    assert "WHERE students.id =" in student_sql
    assert student_sql.endswith("FOR UPDATE")

    assert student_params == (STUDENT,)

    assert "FROM courses" in course_sql

    student_locks = [
        sql
        for sql, _ in queries
        if "FROM students" in sql
        and "FOR UPDATE" in sql
    ]

    assert student_locks == [student_sql]

    if method == "POST":

        expected_task_id = planning_task_id_for(
            assessment_id
        )

        assert response.json()["confirmed"] is True

        assert response.json()["planning_task_id"] == str(
            expected_task_id
        )

        with Session(engine) as session:

            task = session.get(
                AcademicTaskRecord,
                expected_task_id,
            )

            assert task is not None
            assert task.student_id == STUDENT
            assert task.source_assessment_id == assessment_id


@pytest.mark.parametrize(
    "method",
    ["PUT", "POST", "DELETE"],
)
def test_assessment_mutation_missing_student_stops_before_course_access(
    api, monkeypatch, method
):
    client, engine = api

    missing_student = uuid4()

    monkeypatch.setenv(
        "TIMEWISE_DEMO_STUDENT_ID",
        str(missing_student),
    )

    path = _path(assessment_id=uuid4())

    if method == "POST":
        path += "/confirm"

    with capture_assessment_selects(engine) as queries:

        response = client.request(
            method,
            path,
            headers=HEADERS,
            json=BODY if method == "PUT" else None,
        )

    assert response.status_code == 404

    assert response.json()["detail"] == (
        "Student record not found."
    )

    assert len(queries) == 1

    sql, parameters = queries[0]

    assert sql.startswith("SELECT students.id")
    assert sql.endswith("FOR UPDATE")
    assert parameters == (missing_student,)

    with Session(engine) as session:

        assert session.scalars(
            select(AssessmentRecord)
        ).all() == []

        assert session.scalars(
            select(AcademicTaskRecord)
        ).all() == []


def test_assessment_listing_does_not_acquire_write_lock(api):
    client, engine = api

    assessment_id = uuid4()

    created = client.put(
        _path(assessment_id=assessment_id),
        headers=HEADERS,
        json=BODY,
    )

    assert created.status_code == 200, created.text

    with capture_assessment_selects(engine) as queries:

        response = client.get(
            _path(),
            headers=HEADERS,
        )

    assert response.status_code == 200, response.text

    assert [
        assessment["id"]
        for assessment in response.json()
    ] == [str(assessment_id)]

    assert queries

    assert all(
        "FOR UPDATE" not in sql
        for sql, _ in queries
    )
