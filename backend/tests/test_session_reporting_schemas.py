"""Focused Pydantic contract tests for FA2 session reporting."""

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.api.v1.session_reporting_schemas import (
    SubmitStudySessionReportRequest,
    StudySessionReportResponse,
    StudySessionReportsResponse,
)
from app.domain.planning.study_session_report import (
    StudySessionOutcome,
)


def at(hour: int) -> datetime:
    return datetime(2026, 11, 24, hour, tzinfo=timezone.utc)


def request_body(**overrides):
    body = {
        "outcome": "partially_completed",
        "completed_minutes": 25,
        "reported_at": "2026-11-24T15:00:00Z",
    }
    body.update(overrides)
    return body


def test_valid_partial_request():
    request = SubmitStudySessionReportRequest.model_validate(
        request_body()
    )

    assert request.outcome is StudySessionOutcome.PARTIALLY_COMPLETED
    assert request.completed_minutes == 25
    assert request.reported_at == at(15)


@pytest.mark.parametrize(
    ("outcome", "minutes"),
    [
        ("completed", 60),
        ("partially_completed", 25),
        ("missed", 0),
    ],
)
def test_all_supported_outcomes(outcome, minutes):
    request = SubmitStudySessionReportRequest.model_validate(
        request_body(
            outcome=outcome,
            completed_minutes=minutes,
        )
    )

    assert request.outcome.value == outcome
    assert request.completed_minutes == minutes


@pytest.mark.parametrize(
    "field",
    [
        "student_id",
        "plan_id",
        "revision_id",
        "block_id",
        "planned_minutes",
        "unfinished_minutes",
        "recorded_at",
    ],
)
def test_rejects_client_controlled_identity_or_server_fields(field):
    with pytest.raises(ValidationError):
        SubmitStudySessionReportRequest.model_validate(
            request_body(**{field: str(uuid4())})
        )


def test_rejects_unknown_outcome():
    with pytest.raises(ValidationError):
        SubmitStudySessionReportRequest.model_validate(
            request_body(outcome="skipped")
        )


@pytest.mark.parametrize(
    "minutes",
    [-1, 2.5, "25", True, None],
)
def test_rejects_invalid_completed_minutes(minutes):
    with pytest.raises(ValidationError):
        SubmitStudySessionReportRequest.model_validate(
            request_body(completed_minutes=minutes)
        )


def test_rejects_naive_reported_at():
    with pytest.raises(ValidationError):
        SubmitStudySessionReportRequest.model_validate(
            request_body(reported_at="2026-11-24T15:00:00")
        )


def test_requires_reported_at():
    body = request_body()
    del body["reported_at"]

    with pytest.raises(ValidationError):
        SubmitStudySessionReportRequest.model_validate(body)


def test_requires_outcome():
    body = request_body()
    del body["outcome"]

    with pytest.raises(ValidationError):
        SubmitStudySessionReportRequest.model_validate(body)


def test_valid_response_serializes_report_and_derived_duration():
    revision_id = uuid4()
    plan_id = uuid4()
    block_id = uuid4()

    response = StudySessionReportResponse(
        revision_id=revision_id,
        plan_id=plan_id,
        block_id=block_id,
        outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
        planned_minutes=60,
        completed_minutes=25,
        unfinished_minutes=35,
        reported_at=at(15),
    )

    payload = response.model_dump(mode="json")

    assert payload["revision_id"] == str(revision_id)
    assert payload["plan_id"] == str(plan_id)
    assert payload["block_id"] == str(block_id)
    assert payload["outcome"] == "partially_completed"
    assert payload["planned_minutes"] == 60
    assert payload["completed_minutes"] == 25
    assert payload["unfinished_minutes"] == 35
    assert datetime.fromisoformat(
        payload["reported_at"].replace("Z", "+00:00")
    ) == at(15)

    assert "student_id" not in payload


def test_response_rejects_invalid_derived_values():
    values = {
        "revision_id": uuid4(),
        "plan_id": uuid4(),
        "block_id": uuid4(),
        "outcome": StudySessionOutcome.COMPLETED,
        "planned_minutes": 0,
        "completed_minutes": 0,
        "unfinished_minutes": 0,
        "reported_at": at(15),
    }

    with pytest.raises(ValidationError):
        StudySessionReportResponse(**values)


def test_list_response_preserves_revision_context():
    revision_id = uuid4()
    plan_id = uuid4()
    block_id = uuid4()

    report = StudySessionReportResponse(
        revision_id=revision_id,
        plan_id=plan_id,
        block_id=block_id,
        outcome=StudySessionOutcome.MISSED,
        planned_minutes=60,
        completed_minutes=0,
        unfinished_minutes=60,
        reported_at=at(15),
    )

    response = StudySessionReportsResponse(
        revision_id=revision_id,
        reports=(report,),
    )

    assert len(response.reports) == 1
    assert response.reports[0].revision_id == revision_id
    assert response.reports[0].unfinished_minutes == 60


def test_empty_report_list_is_not_a_missed_session():
    revision_id = uuid4()

    response = StudySessionReportsResponse(
        revision_id=revision_id
    )

    assert response.reports == ()

    payload = response.model_dump(mode="json")

    assert payload == {
        "revision_id": str(revision_id),
        "reports": [],
    }