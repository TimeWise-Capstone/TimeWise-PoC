"""HTTP verification of shared FA2 scheduling-input locking.

These tests exercise the real router and shared lock helper.
Repository writes use test doubles to verify operation ordering.

Actual PostgreSQL concurrency is covered separately.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import SessionTransactionOrigin

from app.api.v1 import scheduling_inputs


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
OTHER = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
ITEM = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
COURSE = UUID("dddddddd-dddd-4ddd-8ddd-dddddddddddd")

TOKEN = "test-only-" + "A" * 40
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
PREFIX = "/api/v1/scheduling-inputs"

INTERVAL = {
    "start_at": "2026-11-25T10:00:00Z",
    "end_at": "2026-11-25T11:00:00Z",
}

CASES = (
    pytest.param(
        "tasks",
        "save_task_for_student",
        {
            "course_id": str(COURSE),
            "title": "Recovery locking test",
            "due_at": "2026-11-30T17:00:00Z",
            "weight_percent": "25",
            "estimated_effort_minutes": 120,
            "remaining_effort_minutes": 90,
            "difficulty": 3,
        },
        "Task, course, or assessment not found.",
        id="task",
    ),
    pytest.param(
        "availability",
        "save_availability_for_student",
        {"interval": INTERVAL},
        "Availability window not found.",
        id="availability",
    ),
    pytest.param(
        "commitments",
        "save_commitment_for_student",
        {
            "title": "Lecture",
            "interval": INTERVAL,
            "confirmed": True,
        },
        "Commitment not found.",
        id="commitment",
    ),
)


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", TOKEN)
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(STUDENT))

    application = FastAPI()
    application.include_router(scheduling_inputs.router)

    session = MagicMock()

    session.get_transaction.return_value = SimpleNamespace(
        is_active=True,
        origin=SessionTransactionOrigin.BEGIN,
    )

    session.is_active = True
    session.in_nested_transaction.return_value = False

    writer = MagicMock()
    writer_factory = MagicMock(return_value=writer)

    reader = MagicMock()
    reader.load_for_student.return_value = SimpleNamespace(
        tasks=(),
        availability=(),
        commitments=(),
    )

    reader_factory = MagicMock(return_value=reader)

    monkeypatch.setattr(
        scheduling_inputs,
        "SqlAlchemySchedulingInputsWriter",
        writer_factory,
    )

    monkeypatch.setattr(
        scheduling_inputs,
        "SqlAlchemySchedulingInputsRepository",
        reader_factory,
    )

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

    session.scalar.side_effect = capture_lock

    def test_session():
        yield session

    application.dependency_overrides[
        scheduling_inputs.get_db_session
    ] = test_session

    with TestClient(application) as client:
        yield SimpleNamespace(
            client=client,
            session=session,
            writer=writer,
            writer_factory=writer_factory,
            reader=reader,
            reader_factory=reader_factory,
            order=order,
        )


@pytest.mark.parametrize("kind,method,body,not_found", CASES)
def test_write_locks_student_before_repository_access(
    api, kind, method, body, not_found
):
    def capture_write(student_id, item):
        assert api.order == ["student_lock"]
        assert student_id == STUDENT
        assert item.id == ITEM

        if kind != "tasks":
            assert item.student_id == STUDENT

        api.order.append("repository_write")

    getattr(api.writer, method).side_effect = capture_write

    response = api.client.put(
        f"{PREFIX}/{kind}/{ITEM}",
        headers=HEADERS,
        json=body,
    )

    assert response.status_code == 200, response.text
    assert response.json()["id"] == str(ITEM)

    assert api.order == [
        "student_lock",
        "repository_write",
    ]

    api.writer_factory.assert_called_once_with(api.session)

    getattr(api.writer, method).assert_called_once()

    api.session.begin.assert_called_once()
    api.session.scalar.assert_called_once()

    api.session.begin.return_value.__exit__.assert_called_once_with(
        None, None, None
    )


@pytest.mark.parametrize("kind,method,body,not_found", CASES)
def test_missing_student_cannot_reach_writer(
    api, kind, method, body, not_found
):
    api.session.scalar.side_effect = None
    api.session.scalar.return_value = None

    response = api.client.put(
        f"{PREFIX}/{kind}/{ITEM}",
        headers=HEADERS,
        json=body,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Student record not found."

    api.session.scalar.assert_called_once()
    api.writer_factory.assert_not_called()


@pytest.mark.parametrize("kind,method,body,not_found", CASES)
def test_repository_rejection_preserves_http_error_and_transaction(
    api, kind, method, body, not_found
):
    def rejected_write(student_id, item):
        assert api.order == ["student_lock"]
        assert student_id == STUDENT

        api.order.append("repository_rejected")

        raise ValueError("Inaccessible scheduling record.")

    getattr(api.writer, method).side_effect = rejected_write

    response = api.client.put(
        f"{PREFIX}/{kind}/{ITEM}",
        headers=HEADERS,
        json=body,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == not_found

    assert api.order == [
        "student_lock",
        "repository_rejected",
    ]

    exit_method = api.session.begin.return_value.__exit__

    exit_method.assert_called_once()

    exception_type, exception, traceback = (
        exit_method.call_args.args
    )

    assert exception_type is HTTPException
    assert exception.status_code == 404


@pytest.mark.parametrize("kind,method,body,not_found", CASES)
def test_unauthenticated_write_never_locks_or_writes(
    api, kind, method, body, not_found
):
    response = api.client.put(
        f"{PREFIX}/{kind}/{ITEM}",
        json=body,
    )

    assert response.status_code == 401

    api.session.begin.assert_not_called()
    api.session.scalar.assert_not_called()
    api.writer_factory.assert_not_called()


@pytest.mark.parametrize("kind,method,body,not_found", CASES)
def test_client_supplied_student_identity_is_rejected(
    api, kind, method, body, not_found
):
    response = api.client.put(
        f"{PREFIX}/{kind}/{ITEM}",
        headers=HEADERS,
        json={
            **body,
            "student_id": str(OTHER),
        },
    )

    assert response.status_code == 422

    api.session.begin.assert_not_called()
    api.session.scalar.assert_not_called()
    api.writer_factory.assert_not_called()


@pytest.mark.parametrize("kind,method,body,not_found", CASES)
def test_read_endpoints_remain_read_only(
    api, kind, method, body, not_found
):
    response = api.client.get(
        f"{PREFIX}/{kind}",
        headers=HEADERS,
    )

    assert response.status_code == 200
    assert response.json() == []

    api.reader_factory.assert_called_once_with(api.session)
    api.reader.load_for_student.assert_called_once_with(STUDENT)

    api.session.begin.assert_not_called()
    api.session.scalar.assert_not_called()
    api.writer_factory.assert_not_called()
