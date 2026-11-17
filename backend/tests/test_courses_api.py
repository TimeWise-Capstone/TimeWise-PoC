
"""HTTP security and contract tests for TimeWise courses."""

from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import courses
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
    session.get.return_value = None

    response = client.put(
        PATH,
        headers=HEADERS,
        json=BODY,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Student record not found."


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
