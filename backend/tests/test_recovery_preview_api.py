"""Isolated FastAPI tests for authenticated FA2 recovery previews.

These tests do not access PostgreSQL or the development database.
The recovery workflow is real; database collaborators are test doubles.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import SessionTransactionOrigin

from app.api.v1 import recovery_preview
from app.application.planning.recovery_orchestration import (
    RecoveryPreview,
)
from app.application.planning.recovery_workflow import (
    RecoveryProposalStatus,
    generate_recovery_proposal,
)
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.study_allocator import TaskAllocation
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.study_session_report import (
    StudySessionOutcome,
    StudySessionReport,
)
from app.domain.planning.time_interval import TimeInterval


UTC = timezone.utc
STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
TOKEN = "test-only-recovery-preview-" + ("A" * 40)
HEADERS = {"Authorization": f"Bearer {TOKEN}"}


def at(hour, minute=0):
    return datetime(2026, 11, 24, hour, minute, tzinfo=UTC)


def url(revision_id):
    return (
        f"/api/v1/planning/revisions/{revision_id}"
        "/recovery/preview"
    )


def body(**overrides):
    result = {
        "evaluated_at": at(12).isoformat(),
        "max_block_minutes": 60,
    }
    result.update(overrides)
    return result


def make_preview(
    *,
    student_id=STUDENT,
    outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
    completed_minutes=25,
    available_minutes=300,
):
    """Create actual recovery-domain output for HTTP serialization."""

    plan_id = uuid4()
    revision_id = uuid4()
    proposal_id = uuid4()
    task_id = uuid4()
    block_id = uuid4()

    source = StudyPlan(
        id=plan_id,
        student_id=student_id,
        blocks=(
            StudyBlock(
                id=block_id,
                student_id=student_id,
                task_id=task_id,
                interval=TimeInterval(at(9), at(10)),
            ),
        ),
    )

    task = AcademicTask(
        id=task_id,
        course_id=uuid4(),
        title="Recover an academic task",
        due_at=datetime(
            2026, 11, 25, 18, tzinfo=UTC
        ),
        weight_percent=Decimal("30"),
        estimated_effort_minutes=120,
        remaining_effort_minutes=120,
        difficulty=3,
    )

    availability = AvailabilityWindow(
        id=uuid4(),
        student_id=student_id,
        interval=TimeInterval(
            at(12),
            at(12) + timedelta(minutes=available_minutes),
        ),
    )

    reports = ()

    if outcome is not None:
        reports = (
            StudySessionReport(
                student_id=student_id,
                plan_id=plan_id,
                block_id=block_id,
                outcome=outcome,
                planned_minutes=60,
                completed_minutes=completed_minutes,
                reported_at=at(11),
            ),
        )

    proposal = generate_recovery_proposal(
        student_id=student_id,
        source_plan=source,
        proposal_id=proposal_id,
        tasks=(task,),
        reports=reports,
        generation_allocations=(
            TaskAllocation(
                task_id=task_id,
                allocated_minutes=60,
                unallocated_minutes=60,
            ),
        ),
        availability=(availability,),
        commitments=(),
        evaluated_at=at(12),
    )

    preview = RecoveryPreview(
        source_revision_id=revision_id,
        source_plan_id=plan_id,
        source_revision_number=2,
        status=proposal.status,
        proposal=proposal,
        review_reasons=proposal.review_reasons,
    )

    return preview


def stale_preview():
    return RecoveryPreview(
        source_revision_id=uuid4(),
        source_plan_id=uuid4(),
        source_revision_number=1,
        status=RecoveryProposalStatus.NEEDS_REVIEW,
        proposal=None,
        review_reasons=("source_plan_revision_is_outdated",),
    )


@pytest.fixture
def api(monkeypatch):
    """Use real local-demo authentication with an isolated router."""

    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", TOKEN)
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(STUDENT))

    state = {
        "result": None,
        "calls": [],
        "constructor_calls": 0,
    }

    class FakeOrchestrationService:
        def __init__(self, *repositories):
            assert len(repositories) == 3
            state["constructor_calls"] += 1

        def preview_for_student(self, **kwargs):
            state["calls"].append(kwargs)
            return state["result"]

    monkeypatch.setattr(
        recovery_preview,
        "ReadOnlyRecoveryOrchestrationService",
        FakeOrchestrationService,
    )

    app = FastAPI()
    app.include_router(recovery_preview.router)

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
        recovery_preview.get_db_session
    ] = test_session

    with TestClient(app) as client:
        yield client, state, session


def test_ready_preview_returns_explainable_unsaved_blocks(api):
    client, state, session = api

    preview = make_preview()
    assert preview.status is RecoveryProposalStatus.READY

    state["result"] = preview

    response = client.post(
        url(preview.source_revision_id),
        headers=HEADERS,
        json=body(),
    )

    assert response.status_code == 200, response.text

    payload = response.json()

    assert payload["status"] == "ready"
    assert payload["can_propose_blocks"] is True
    assert payload["source_revision_number"] == 2
    assert payload["source_revision_id"] == str(
        preview.source_revision_id
    )
    assert payload["source_plan_id"] == str(
        preview.source_plan_id
    )

    assert payload["proposal_id"] == str(
        preview.proposal.proposal_id
    )

    assert sum(
        block["duration_minutes"]
        for block in payload["proposed_blocks"]
    ) == 95

    assert payload["task_balances"][0][
        "reported_completed_minutes"
    ] == 25

    assert payload["task_balances"][0][
        "effective_remaining_minutes"
    ] == 95

    assert payload["unallocated_minutes"] == 0
    assert payload["review_reasons"] == []
    assert payload["priorities"]
    assert payload["allocations"]

    assert "student_id" not in payload

    assert len(state["calls"]) == 1
    call = state["calls"][0]

    assert call["student_id"] == STUDENT
    assert call["revision_id"] == preview.source_revision_id
    assert isinstance(call["proposal_id"], UUID)
    assert call["proposal_id"] != preview.source_plan_id
    assert call["max_block_minutes"] == 60

    session.commit.assert_not_called()
    session.flush.assert_not_called()
    session.add.assert_not_called()


def test_partial_preview_reports_capacity_shortage(api):
    client, state, _ = api

    preview = make_preview(
        outcome=StudySessionOutcome.MISSED,
        completed_minutes=0,
        available_minutes=30,
    )

    assert preview.status is RecoveryProposalStatus.PARTIAL

    state["result"] = preview

    response = client.post(
        url(preview.source_revision_id),
        headers=HEADERS,
        json=body(max_block_minutes=30),
    )

    assert response.status_code == 200, response.text

    payload = response.json()

    assert payload["status"] == "partial"
    assert payload["can_propose_blocks"] is True
    assert payload["unallocated_minutes"] == 90
    assert sum(
        item["duration_minutes"]
        for item in payload["proposed_blocks"]
    ) == 30

    assert state["calls"][0]["max_block_minutes"] == 30


def test_unreported_past_session_returns_nonactionable_review(api):
    client, state, _ = api

    preview = make_preview(outcome=None)

    assert preview.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert preview.proposal is not None

    state["result"] = preview

    response = client.post(
        url(preview.source_revision_id),
        headers=HEADERS,
        json=body(),
    )

    assert response.status_code == 200, response.text

    payload = response.json()

    assert payload["status"] == "needs_review"
    assert payload["can_propose_blocks"] is False
    assert payload["proposal_id"] is None
    assert payload["proposed_blocks"] == []
    assert payload["priorities"] == []
    assert payload["allocations"] == []
    assert payload["unallocated_minutes"] is None
    assert len(payload["task_balances"]) == 1

    assert any(
        "past_session_needs_confirmation" in reason
        for reason in payload["review_reasons"]
    )


def test_outdated_revision_returns_review_without_proposal(api):
    client, state, _ = api

    preview = stale_preview()
    state["result"] = preview

    response = client.post(
        url(preview.source_revision_id),
        headers=HEADERS,
        json=body(),
    )

    assert response.status_code == 200, response.text

    payload = response.json()

    assert payload["status"] == "needs_review"
    assert payload["proposal_id"] is None
    assert payload["proposed_blocks"] == []
    assert payload["task_balances"] == []
    assert payload["review_reasons"] == [
        "source_plan_revision_is_outdated"
    ]


def test_inaccessible_revision_returns_404(api):
    client, state, _ = api

    response = client.post(
        url(uuid4()),
        headers=HEADERS,
        json=body(),
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Study plan revision not found."
    )
    assert len(state["calls"]) == 1


def test_authentication_is_required(api):
    client, state, _ = api

    response = client.post(
        url(uuid4()),
        json=body(),
    )

    assert response.status_code in (401, 403)
    assert state["calls"] == []
    assert state["constructor_calls"] == 0


def test_invalid_bearer_token_is_rejected(api):
    client, state, _ = api

    response = client.post(
        url(uuid4()),
        headers={
            "Authorization": "Bearer invalid-test-token"
        },
        json=body(),
    )

    assert response.status_code in (401, 403)
    assert state["calls"] == []


@pytest.mark.parametrize(
    "invalid_time",
    [
        123,
        123.0,
        True,
        "2026-11-24T12:00:00",
        "not-a-date",
    ],
)
def test_invalid_evaluation_time_returns_422(api, invalid_time):
    client, state, _ = api

    response = client.post(
        url(uuid4()),
        headers=HEADERS,
        json=body(evaluated_at=invalid_time),
    )

    assert response.status_code == 422
    assert state["calls"] == []


@pytest.mark.parametrize(
    "duration",
    [0, -1, True, 1.5, "60"],
)
def test_invalid_block_duration_returns_422(api, duration):
    client, state, _ = api

    response = client.post(
        url(uuid4()),
        headers=HEADERS,
        json=body(max_block_minutes=duration),
    )

    assert response.status_code == 422
    assert state["calls"] == []


def test_client_cannot_supply_student_identity(api):
    client, state, _ = api

    response = client.post(
        url(uuid4()),
        headers=HEADERS,
        json=body(student_id=str(uuid4())),
    )

    assert response.status_code == 422
    assert state["calls"] == []


def test_client_cannot_supply_a_proposal_id(api):
    client, state, _ = api

    response = client.post(
        url(uuid4()),
        headers=HEADERS,
        json=body(proposal_id=str(uuid4())),
    )

    assert response.status_code == 422
    assert state["calls"] == []


def test_malformed_revision_id_is_rejected(api):
    client, state, _ = api

    response = client.post(
        url("not-a-uuid"),
        headers=HEADERS,
        json=body(),
    )

    assert response.status_code == 422
    assert state["calls"] == []


def test_router_does_not_persist_preview(api):
    client, state, session = api

    state["result"] = make_preview()

    response = client.post(
        url(state["result"].source_revision_id),
        headers=HEADERS,
        json=body(),
    )

    assert response.status_code == 200, response.text

    session.add.assert_not_called()
    session.add_all.assert_not_called()
    session.flush.assert_not_called()
    session.commit.assert_not_called()
    session.begin.assert_called_once_with()
    session.scalar.assert_called_once()
    session.begin.return_value.__enter__.assert_called_once_with()
    session.begin.return_value.__exit__.assert_called_once_with(
        None, None, None
    )
    session.execute.assert_not_called()


def test_preview_locks_student_before_collecting_evidence(
    api, monkeypatch
):
    client, state, session = api

    preview = make_preview()
    state["result"] = preview

    observed = []

    def capture_student_lock(statement):
        session.begin.return_value.__enter__.assert_called_once_with()

        assert state["constructor_calls"] == 0
        assert state["calls"] == []

        compiled = statement.compile(
            dialect=postgresql.dialect()
        )

        sql = " ".join(str(compiled).split())

        assert sql.startswith("SELECT students.id")
        assert "FROM students" in sql
        assert "WHERE students.id =" in sql
        assert sql.endswith("FOR UPDATE")
        assert list(compiled.params.values()) == [STUDENT]

        observed.append("student_lock")

        return STUDENT

    original_serializer = recovery_preview._preview_response

    def capture_response(result, *, evaluated_at):
        assert observed == ["student_lock"]
        assert state["constructor_calls"] == 1
        assert len(state["calls"]) == 1

        session.begin.return_value.__exit__.assert_not_called()

        observed.append("response")

        return original_serializer(
            result,
            evaluated_at=evaluated_at,
        )

    session.scalar.side_effect = capture_student_lock

    monkeypatch.setattr(
        recovery_preview,
        "_preview_response",
        capture_response,
    )

    response = client.post(
        url(preview.source_revision_id),
        headers=HEADERS,
        json=body(),
    )

    assert response.status_code == 200, response.text

    assert observed == [
        "student_lock",
        "response",
    ]

    session.scalar.assert_called_once()
    session.begin.assert_called_once_with()

    session.begin.return_value.__exit__.assert_called_once_with(
        None, None, None
    )

    session.add.assert_not_called()
    session.add_all.assert_not_called()
    session.flush.assert_not_called()
    session.delete.assert_not_called()
    session.execute.assert_not_called()
    session.commit.assert_not_called()


def test_missing_student_stops_preview_before_evidence_access(api):
    client, state, session = api

    session.scalar.return_value = None

    response = client.post(
        url(uuid4()),
        headers=HEADERS,
        json=body(),
    )

    assert response.status_code == 404

    assert response.json()["detail"] == (
        "Study plan revision not found."
    )

    assert state["constructor_calls"] == 0
    assert state["calls"] == []

    session.scalar.assert_called_once()
    session.begin.assert_called_once_with()

    exit_method = session.begin.return_value.__exit__

    exit_method.assert_called_once()

    exception_type, exception, traceback = (
        exit_method.call_args.args
    )

    assert exception_type is HTTPException
    assert exception.status_code == 404

    session.add.assert_not_called()
    session.flush.assert_not_called()


@pytest.mark.parametrize(
    "headers,payload,expected_status",
    [
        ({}, body(), 401),
        (HEADERS, body(max_block_minutes=0), 422),
    ],
)
def test_rejected_preview_does_not_open_transaction(
    api, headers, payload, expected_status
):
    client, state, session = api

    response = client.post(
        url(uuid4()),
        headers=headers,
        json=payload,
    )

    assert response.status_code == expected_status

    assert state["constructor_calls"] == 0
    assert state["calls"] == []

    session.begin.assert_not_called()
    session.scalar.assert_not_called()
    session.add.assert_not_called()
    session.flush.assert_not_called()
