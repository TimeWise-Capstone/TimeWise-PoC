
"""HTTP security and contract tests for TimeWise courses."""

from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import SessionTransactionOrigin

from app.api.v1 import courses
from app.application.intake.assessment_service import CourseNotFound
from app.application.intake.course_service import CourseHasPlanningData
from app.domain.academic.course import Course
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
OTHER = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
COURSE_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")

TOKEN = "test-only-" + ("A" * 40)
HEADERS = {"Authorization": f"Bearer {TOKEN}"}

PATH = f"/api/v1/courses/{COURSE_ID}"
BODY = {
    "code": " INFO49635 ",
    "name": " Capstone Project ",
    "term": " Fall 2026 ",
}


@pytest.fixture
def api(monkeypatch):
    """Create an isolated API using local test authentication."""

    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", TOKEN)
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(STUDENT))

    application = FastAPI()
    application.include_router(courses.router)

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
        courses.get_db_session
    ] = test_session

    with TestClient(application) as client:
        yield client, session


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/v1/courses"),
        ("GET", PATH),
        ("PUT", PATH),
        ("DELETE", PATH),
    ],
)
@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer invalid"}],
)
def test_courses_require_valid_authentication(
    api, method, path, headers
):
    client, session = api

    response = client.request(
        method,
        path,
        headers=headers,
        json=BODY if method == "PUT" else None,
    )

    assert response.status_code == 401
    session.get.assert_not_called()


def test_put_rejects_client_student_id(api):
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
    session.scalar.assert_called_once()
    session.get.assert_not_called()


def test_put_cannot_overwrite_another_students_course(api):
    client, session = api

    def fake_get(model, identifier):
        if model is StudentRecord:
            return SimpleNamespace(id=STUDENT)

        if model is CourseRecord:
            return SimpleNamespace(
                id=COURSE_ID,
                student_id=OTHER,
            )

        raise AssertionError("Unexpected database lookup")

    session.get.side_effect = fake_get

    response = client.put(
        PATH,
        headers=HEADERS,
        json=BODY,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Course not found."


def test_put_saves_course_for_authenticated_student(
    api, monkeypatch
):
    client, session = api

    session.get.side_effect = (
        lambda model, identifier:
        SimpleNamespace(id=STUDENT)
        if model is StudentRecord else None
    )

    saved = {}

    class FakeRepository:
        def __init__(self, db_session):
            assert db_session is session

        def save_for_student(self, student_id, course):
            saved["student_id"] = student_id
            saved["course"] = course

    monkeypatch.setattr(
        courses,
        "SqlAlchemyCourseRepository",
        FakeRepository,
    )

    response = client.put(
        PATH,
        headers=HEADERS,
        json=BODY,
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": str(COURSE_ID),
        "code": "INFO49635",
        "name": "Capstone Project",
        "term": "Fall 2026",
    }

    assert saved["student_id"] == STUDENT
    assert saved["course"].id == COURSE_ID
    session.begin.assert_called_once()


def test_list_courses_uses_authenticated_student(
    api, monkeypatch
):
    client, _ = api

    expected = Course(
        id=COURSE_ID,
        code="INFO49635",
        name="Capstone Project",
        term="Fall 2026",
    )

    class FakeRepository:
        def __init__(self, session):
            pass

        def list_for_student(self, student_id):
            assert student_id == STUDENT
            return (expected,)

    monkeypatch.setattr(
        courses,
        "SqlAlchemyCourseRepository",
        FakeRepository,
    )

    response = client.get(
        "/api/v1/courses",
        headers={
            **HEADERS,
            "X-Student-ID": str(OTHER),
        },
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == str(COURSE_ID)


def test_get_course_returns_owned_course(
    api, monkeypatch
):
    client, _ = api

    expected = Course(
        id=COURSE_ID,
        code="INFO49635",
        name="Capstone Project",
        term="Fall 2026",
    )

    class FakeRepository:
        def __init__(self, session):
            pass

        def get_for_student(self, student_id, course_id):
            assert student_id == STUDENT
            assert course_id == COURSE_ID
            return expected

    monkeypatch.setattr(
        courses,
        "SqlAlchemyCourseRepository",
        FakeRepository,
    )

    response = client.get(PATH, headers=HEADERS)

    assert response.status_code == 200
    assert response.json()["id"] == str(COURSE_ID)
    assert response.json()["name"] == "Capstone Project"


def test_get_course_hides_inaccessible_records(
    api, monkeypatch
):
    client, _ = api

    class FakeRepository:
        def __init__(self, session):
            pass

        def get_for_student(self, student_id, course_id):
            assert student_id == STUDENT
            return None

    monkeypatch.setattr(
        courses,
        "SqlAlchemyCourseRepository",
        FakeRepository,
    )

    response = client.get(PATH, headers=HEADERS)

    assert response.status_code == 404
    assert response.json()["detail"] == "Course not found."


def test_course_save_locks_student_before_course_lookup(
    api, monkeypatch
):
    client, session = api

    order = []

    def capture_lock(statement):

        session.begin.return_value.__enter__.assert_called_once_with()

        compiled = statement.compile(
            dialect=postgresql.dialect()
        )

        sql = " ".join(str(compiled).split())

        assert sql.startswith("SELECT students.id")
        assert "FROM students" in sql
        assert "WHERE students.id =" in sql
        assert sql.endswith("FOR UPDATE")

        assert list(compiled.params.values()) == [STUDENT]

        order.append("student_lock")

        return STUDENT

    def capture_course_lookup(model, identifier):

        assert model is CourseRecord
        assert identifier == COURSE_ID

        assert order == ["student_lock"]

        order.append("course_lookup")

        return None

    def capture_course_save(student_id, course):

        assert student_id == STUDENT
        assert course.id == COURSE_ID

        assert order == [
            "student_lock",
            "course_lookup",
        ]

        order.append("course_save")

    session.scalar.side_effect = capture_lock
    session.get.side_effect = capture_course_lookup

    repository = MagicMock()

    repository.save_for_student.side_effect = (
        capture_course_save
    )

    repository_factory = MagicMock(
        return_value=repository
    )

    monkeypatch.setattr(
        courses,
        "SqlAlchemyCourseRepository",
        repository_factory,
    )

    response = client.put(
        PATH,
        headers=HEADERS,
        json=BODY,
    )

    assert response.status_code == 200, response.text

    assert response.json()["id"] == str(COURSE_ID)

    assert order == [
        "student_lock",
        "course_lookup",
        "course_save",
    ]

    repository_factory.assert_called_once_with(session)
    repository.save_for_student.assert_called_once()

    session.begin.assert_called_once()
    session.scalar.assert_called_once()

    session.begin.return_value.__exit__.assert_called_once_with(
        None, None, None
    )


@pytest.mark.parametrize(
    "path,expected_status",
    [
        ("/api/v1/courses", 200),
        (PATH, 404),
    ],
)
def test_course_reads_do_not_acquire_write_lock(
    api, monkeypatch, path, expected_status
):
    client, session = api

    repository = MagicMock()

    repository.list_for_student.return_value = ()
    repository.get_for_student.return_value = None

    monkeypatch.setattr(
        courses,
        "SqlAlchemyCourseRepository",
        MagicMock(return_value=repository),
    )

    response = client.get(
        path,
        headers=HEADERS,
    )

    assert response.status_code == expected_status

    session.begin.assert_not_called()
    session.scalar.assert_not_called()

    if path == "/api/v1/courses":

        assert response.json() == []

        repository.list_for_student.assert_called_once_with(
            STUDENT
        )

    else:

        repository.get_for_student.assert_called_once_with(
            STUDENT,
            COURSE_ID,
        )



def _fake_course_service(monkeypatch, error=None):
    """Replace CourseService so the router can be tested on its own."""

    calls = {}

    class FakeCourseService:
        def __init__(self, courses_repository, assessments_repository):
            calls["created"] = True

        def remove_course(self, student_id, course_id):
            calls["args"] = (student_id, course_id)
            if error is not None:
                raise error
            return 0

    monkeypatch.setattr(courses, "CourseService", FakeCourseService)
    return calls


def test_delete_removes_course_for_authenticated_student(
    api, monkeypatch
):
    client, session = api
    calls = _fake_course_service(monkeypatch)

    response = client.delete(PATH, headers=HEADERS)

    assert response.status_code == 204
    assert response.content == b""
    assert calls["args"] == (STUDENT, COURSE_ID)
    session.begin.assert_called_once()


def test_delete_hides_other_students_course(api, monkeypatch):
    client, _ = api
    _fake_course_service(monkeypatch, CourseNotFound("Course not found"))

    response = client.delete(PATH, headers=HEADERS)

    assert response.status_code == 404
    assert response.json()["detail"] == "Course not found."


def test_delete_rejects_course_used_by_study_plan(api, monkeypatch):
    client, _ = api
    _fake_course_service(
        monkeypatch, CourseHasPlanningData("in plan")
    )

    response = client.delete(PATH, headers=HEADERS)

    assert response.status_code == 409
    assert "cannot be removed" in response.json()["detail"]


def test_delete_requires_existing_student(api, monkeypatch):
    client, session = api
    session.scalar.return_value = None
    calls = _fake_course_service(monkeypatch)

    response = client.delete(PATH, headers=HEADERS)

    assert response.status_code == 404
    assert response.json()["detail"] == "Student record not found."
    assert "args" not in calls
