"""Validation and serialization tests for FA2 recovery-preview APIs."""

from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.api.v1.recovery_preview_schemas import (
    RecoveryPreviewRequest,
    RecoveryPreviewResponse,
    RecoveryTaskBalanceResponse,
)
from app.application.planning.recovery_workflow import (
    RecoveryProposalStatus,
)


def at(hour):
    return datetime(2026, 11, 24, hour, tzinfo=timezone.utc)


def request_body(**overrides):
    body = {
        "evaluated_at": "2026-11-24T12:00:00Z",
        "max_block_minutes": 60,
    }
    body.update(overrides)
    return body


def example_response(status="ready"):
    task_id = uuid4()

    data = {
        "source_revision_id": uuid4(),
        "source_plan_id": uuid4(),
        "source_revision_number": 2,
        "evaluated_at": at(12),
        "status": status,
        "can_propose_blocks": True,
        "proposal_id": uuid4(),
        "review_reasons": (),
        "protected_blocks": (),
        "proposed_blocks": (
            {
                "id": uuid4(),
                "task_id": task_id,
                "interval": {
                    "start_at": at(13),
                    "end_at": at(14),
                },
                "duration_minutes": 60,
            },
        ),
        "task_balances": (
            {
                "task_id": task_id,
                "generated_remaining_minutes": 120,
                "stored_remaining_minutes": 120,
                "reported_completed_minutes": 60,
                "reserved_minutes": 0,
                "effective_remaining_minutes": 60,
                "unreserved_minutes": 60,
                "progress_write_required": True,
                "review_reason": None,
            },
        ),
        "priorities": (
            {
                "rank": 1,
                "task_id": task_id,
                "total_score": Decimal("12.5"),
                "available_minutes_before_deadline": 240,
                "capacity_shortfall_minutes": 0,
                "contributions": (
                    {
                        "factor": "deadline",
                        "points": Decimal("12.5"),
                        "reason": "Deadline affects priority.",
                    },
                ),
            },
        ),
        "allocations": (
            {
                "task_id": task_id,
                "allocated_minutes": 60,
                "unallocated_minutes": 0,
            },
        ),
        "unallocated_minutes": 0,
    }

    return data


def review_response():
    return {
        "source_revision_id": uuid4(),
        "source_plan_id": uuid4(),
        "source_revision_number": 2,
        "evaluated_at": at(12),
        "status": "needs_review",
        "can_propose_blocks": False,
        "proposal_id": None,
        "review_reasons": (
            "historical_generation_evidence_invalid",
        ),
    }


def test_valid_preview_request():
    request = RecoveryPreviewRequest.model_validate(
        request_body()
    )

    assert request.evaluated_at == at(12)
    assert request.max_block_minutes == 60


def test_preview_request_defaults_to_60_minute_blocks():
    request = RecoveryPreviewRequest.model_validate(
        {"evaluated_at": at(12)}
    )

    assert request.max_block_minutes == 60


@pytest.mark.parametrize(
    "value",
    [0, -1, 1.5, "60", True, None],
)
def test_invalid_block_duration_is_rejected(value):
    with pytest.raises(ValidationError):
        RecoveryPreviewRequest.model_validate(
            request_body(max_block_minutes=value)
        )


@pytest.mark.parametrize(
    "timestamp",
    [
        None,
        123,
        123.0,
        True,
        "123",
        "not-a-date",
        "2026-11-24T12:00:00",
    ],
)
def test_invalid_evaluation_time_is_rejected(timestamp):
    with pytest.raises(ValidationError):
        RecoveryPreviewRequest.model_validate(
            request_body(evaluated_at=timestamp)
        )


def test_evaluation_time_is_required():
    with pytest.raises(ValidationError):
        RecoveryPreviewRequest.model_validate({})


@pytest.mark.parametrize(
    "field",
    [
        "student_id",
        "plan_id",
        "revision_id",
        "proposal_id",
        "tasks",
        "availability",
        "commitments",
        "reports",
        "completed_minutes",
    ],
)
def test_client_cannot_supply_server_owned_fields(field):
    with pytest.raises(ValidationError):
        RecoveryPreviewRequest.model_validate(
            request_body(**{field: "not-allowed"})
        )


def test_ready_preview_serializes_nested_explanations():
    values = example_response()

    response = RecoveryPreviewResponse.model_validate(values)
    payload = response.model_dump(mode="json")

    assert response.status is RecoveryProposalStatus.READY
    assert payload["status"] == "ready"
    assert payload["source_revision_number"] == 2
    assert payload["can_propose_blocks"] is True

    assert payload["proposal_id"] == str(values["proposal_id"])
    assert payload["source_revision_id"] == str(
        values["source_revision_id"]
    )

    assert len(payload["proposed_blocks"]) == 1
    assert payload["proposed_blocks"][0]["duration_minutes"] == 60

    assert payload["task_balances"][0][
        "reported_completed_minutes"
    ] == 60

    assert payload["task_balances"][0][
        "effective_remaining_minutes"
    ] == 60

    assert payload["priorities"][0]["rank"] == 1
    assert payload["priorities"][0]["task_id"] == str(
        values["priorities"][0]["task_id"]
    )

    assert len(payload["priorities"][0]["contributions"]) == 1
    assert payload["allocations"][0]["allocated_minutes"] == 60

    # No student identity appears in the public response contract.
    assert "student_id" not in payload


def test_review_preview_can_omit_unavailable_proposal():
    response = RecoveryPreviewResponse.model_validate(
        review_response()
    )

    payload = response.model_dump(mode="json")

    assert payload["status"] == "needs_review"
    assert payload["can_propose_blocks"] is False
    assert payload["proposal_id"] is None
    assert payload["proposed_blocks"] == []
    assert payload["priorities"] == []
    assert payload["allocations"] == []
    assert payload["task_balances"] == []
    assert payload["unallocated_minutes"] is None

    assert payload["review_reasons"] == [
        "historical_generation_evidence_invalid"
    ]


def test_workflow_review_may_include_diagnostic_balances():
    values = example_response()

    values.update(
        status="needs_review",
        can_propose_blocks=False,
        review_reasons=("stored_task_effort_requires_review",),
        proposed_blocks=(),
        priorities=(),
        allocations=(),
        unallocated_minutes=None,
    )

    response = RecoveryPreviewResponse.model_validate(values)

    assert response.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert len(response.task_balances) == 1
    assert response.proposed_blocks == ()


def test_partial_preview_requires_positive_shortage():
    values = example_response(status="partial")

    values["unallocated_minutes"] = 20

    response = RecoveryPreviewResponse.model_validate(values)

    assert response.status is RecoveryProposalStatus.PARTIAL
    assert response.unallocated_minutes == 20


def test_ready_preview_cannot_have_shortage():
    values = example_response()
    values["unallocated_minutes"] = 10

    with pytest.raises(ValidationError):
        RecoveryPreviewResponse.model_validate(values)


def test_partial_preview_cannot_have_zero_shortage():
    values = example_response(status="partial")

    with pytest.raises(ValidationError):
        RecoveryPreviewResponse.model_validate(values)


def test_review_preview_requires_reason():
    values = review_response()
    values["review_reasons"] = ()

    with pytest.raises(ValidationError):
        RecoveryPreviewResponse.model_validate(values)


@pytest.mark.parametrize("reason", ["", "   "])
def test_blank_review_reason_rejected(reason):
    values = review_response()
    values["review_reasons"] = (reason,)

    with pytest.raises(ValidationError):
        RecoveryPreviewResponse.model_validate(values)


def test_review_cannot_claim_actionable_blocks():
    values = review_response()
    values["can_propose_blocks"] = True

    with pytest.raises(ValidationError):
        RecoveryPreviewResponse.model_validate(values)


@pytest.mark.parametrize(
    "field",
    ["proposed_blocks", "priorities", "allocations"],
)
def test_review_cannot_contain_a_replacement_schedule(field):
    values = review_response()
    ready = example_response()

    values[field] = ready[field]

    with pytest.raises(ValidationError):
        RecoveryPreviewResponse.model_validate(values)


def test_review_cannot_claim_an_allocation_shortage():
    values = review_response()
    values["unallocated_minutes"] = 30

    with pytest.raises(ValidationError):
        RecoveryPreviewResponse.model_validate(values)


def test_actionable_preview_requires_proposal_id():
    values = example_response()
    values["proposal_id"] = None

    with pytest.raises(ValidationError):
        RecoveryPreviewResponse.model_validate(values)


def test_actionable_preview_requires_can_propose_blocks():
    values = example_response()
    values["can_propose_blocks"] = False

    with pytest.raises(ValidationError):
        RecoveryPreviewResponse.model_validate(values)


def test_actionable_preview_rejects_review_reasons():
    values = example_response()
    values["review_reasons"] = ("unexpected_review",)

    with pytest.raises(ValidationError):
        RecoveryPreviewResponse.model_validate(values)


def test_invalid_task_balance_minutes_are_rejected():
    values = example_response()
    values["task_balances"][0]["reported_completed_minutes"] = -1

    with pytest.raises(ValidationError):
        RecoveryPreviewResponse.model_validate(values)


def test_nullable_review_balance_fields_are_supported():
    balance = RecoveryTaskBalanceResponse.model_validate(
        {
            "task_id": uuid4(),
            "generated_remaining_minutes": 120,
            "stored_remaining_minutes": 90,
            "reported_completed_minutes": 25,
            "reserved_minutes": 30,
            "effective_remaining_minutes": None,
            "unreserved_minutes": None,
            "progress_write_required": None,
            "review_reason": "stored_task_effort_requires_review",
        }
    )

    assert balance.effective_remaining_minutes is None
    assert balance.unreserved_minutes is None
    assert balance.progress_write_required is None


def test_response_rejects_client_identity_field():
    values = example_response()
    values["student_id"] = uuid4()

    with pytest.raises(ValidationError):
        RecoveryPreviewResponse.model_validate(values)


def test_response_contract_does_not_mutate_input():
    values = example_response()
    before = deepcopy(values)

    RecoveryPreviewResponse.model_validate(values)

    assert values == before