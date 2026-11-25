"""Registered recovery-preview API tests through the real create_app().

These tests use real FastAPI authentication and HTTP routing,
but replace the database session and recovery service.

The development PostgreSQL database is never accessed.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import SessionTransactionOrigin

from app.api.v1 import recovery_preview
from app.application.planning.recovery_orchestration import (
    RecoveryPreview,
)
from app.application.planning.recovery_workflow import (
    RecoveryProposalStatus,
)
from app.main import create_app


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
TOKEN = "test-only-registered-m94b-" + ("A" * 40)
HEADERS = {"Authorization": f"Bearer {TOKEN}"}


def endpoint(revision_id):
    return (
        f"/api/v1/planning/revisions/{revision_id}"
        "/recovery/preview"
    )


def request_body():
    return {
        "evaluated_at": "2026-11-24T12:00:00Z",
        "max_block_minutes": 60,
    }


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv(
        "TIMEWISE_ENVIRONMENT", "development"
    )
    monkeypatch.setenv(
        "TIMEWISE_AUTH_MODE", "local-demo"
    )
    monkeypatch.setenv(
        "TIMEWISE_DEMO_STUDENT_ID", str(STUDENT)
    )
    monkeypatch.setenv(
        "TIMEWISE_DEMO_TOKEN", TOKEN
    )

    state = {
        "calls": [],
        "result": None,
        "constructors": 0,
    }

    class StubService:
        def __init__(self, *repositories):
            assert len(repositories) == 3
            state["constructors"] += 1

        def preview_for_student(self, **kwargs):
            state["calls"].append(kwargs)
            return state["result"]

    monkeypatch.setattr(
        recovery_preview,
        "ReadOnlyRecoveryOrchestrationService",
        StubService,
    )

    application = create_app()
    session = MagicMock()
    session.get_transaction.return_value = SimpleNamespace(
        is_active=True,
        origin=SessionTransactionOrigin.BEGIN,
    )
    session.is_active = True
    session.in_nested_transaction.return_value = False
    session.scalar.return_value = STUDENT

    def isolated_session():
        yield session

    application.dependency_overrides[
        recovery_preview.get_db_session
    ] = isolated_session

    try:
        with TestClient(application) as client:
            yield client, state, session
    finally:
        application.dependency_overrides.clear()


def review_preview(revision_id):
    return RecoveryPreview(
        source_revision_id=revision_id,
        source_plan_id=uuid4(),
        source_revision_number=2,
        status=RecoveryProposalStatus.NEEDS_REVIEW,
        proposal=None,
        review_reasons=(
            "historical_generation_evidence_invalid",
        ),
    )


def test_registered_endpoint_rejects_unauthenticated_request(api):
    client, state, _ = api

    response = client.post(
        endpoint(uuid4()),
        json=request_body(),
    )

    assert response.status_code == 401
    assert state["calls"] == []
    assert state["constructors"] == 0


def test_registered_endpoint_returns_authenticated_review(api):
    client, state, session = api

    revision_id = uuid4()
    state["result"] = review_preview(revision_id)

    response = client.post(
        endpoint(revision_id),
        headers=HEADERS,
        json=request_body(),
    )

    assert response.status_code == 200, response.text

    payload = response.json()

    assert payload["source_revision_id"] == str(revision_id)
    assert payload["source_revision_number"] == 2
    assert payload["status"] == "needs_review"
    assert payload["can_propose_blocks"] is False
    assert payload["proposal_id"] is None
    assert payload["proposed_blocks"] == []
    assert payload["priorities"] == []
    assert payload["allocations"] == []
    assert payload["review_reasons"] == [
        "historical_generation_evidence_invalid"
    ]
    assert "student_id" not in payload

    assert len(state["calls"]) == 1
    assert state["calls"][0]["student_id"] == STUDENT
    assert state["calls"][0]["revision_id"] == revision_id
    assert isinstance(
        state["calls"][0]["proposal_id"], UUID
    )

    session.add.assert_not_called()
    session.flush.assert_not_called()
    session.commit.assert_not_called()
    session.begin.assert_called_once_with()
    session.scalar.assert_called_once()
    session.begin.return_value.__enter__.assert_called_once_with()
    session.begin.return_value.__exit__.assert_called_once_with(
        None, None, None
    )


def test_registered_endpoint_rejects_invalid_token(api):
    client, state, _ = api

    response = client.post(
        endpoint(uuid4()),
        headers={
            "Authorization": "Bearer invalid-token"
        },
        json=request_body(),
    )

    assert response.status_code == 401
    assert state["calls"] == []


def test_registered_endpoint_rejects_numeric_datetime(api):
    client, state, _ = api

    response = client.post(
        endpoint(uuid4()),
        headers=HEADERS,
        json={
            **request_body(),
            "evaluated_at": 123,
        },
    )

    assert response.status_code == 422
    assert state["calls"] == []


def test_registered_endpoint_rejects_identity_override(api):
    client, state, _ = api

    response = client.post(
        endpoint(uuid4()),
        headers=HEADERS,
        json={
            **request_body(),
            "student_id": str(uuid4()),
        },
    )

    assert response.status_code == 422
    assert state["calls"] == []


def test_registered_endpoint_returns_404_for_missing_revision(api):
    client, state, _ = api

    response = client.post(
        endpoint(uuid4()),
        headers=HEADERS,
        json=request_body(),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Study plan revision not found."
    )
    assert len(state["calls"]) == 1


def test_registered_endpoint_rejects_get_method(api):
    client, state, _ = api

    response = client.get(
        endpoint(uuid4()),
        headers=HEADERS,
    )

    assert response.status_code == 405
    assert state["calls"] == []


def test_existing_reporting_router_remains_accessible(api):
    client, state, _ = api

    response = client.get(
        f"/api/v1/planning/revisions/{uuid4()}/reports"
    )

    # The existing session-reporting endpoint must still
    # dispatch and enforce authentication.
    assert response.status_code == 401
    assert state["calls"] == []


def test_repeated_registered_previews_do_not_write(api):
    client, state, session = api

    revision_id = uuid4()
    state["result"] = review_preview(revision_id)

    first = client.post(
        endpoint(revision_id),
        headers=HEADERS,
        json=request_body(),
    )

    second = client.post(
        endpoint(revision_id),
        headers=HEADERS,
        json=request_body(),
    )

    assert first.status_code == 200
    assert second.status_code == 200

    assert len(state["calls"]) == 2

    assert (
        state["calls"][0]["proposal_id"]
        != state["calls"][1]["proposal_id"]
    )

    session.add.assert_not_called()
    session.add_all.assert_not_called()
    session.flush.assert_not_called()
    session.commit.assert_not_called()
    assert session.begin.call_count == 2
    assert session.scalar.call_count == 2

    transaction = session.begin.return_value

    assert transaction.__enter__.call_count == 2
    assert transaction.__exit__.call_count == 2

    for invocation in transaction.__exit__.call_args_list:
        assert invocation.args == (None, None, None)
        assert invocation.kwargs == {}
    session.execute.assert_not_called()
