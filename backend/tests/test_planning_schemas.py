
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.api.v1.planning_schemas import (
    PlanningRequest,
    PlanningResponse,
    PriorityContributionResponse,
)


NOW = datetime(2026, 11, 4, 9, tzinfo=timezone.utc)
STUDENT = UUID(int=1)
PLAN = UUID(int=2)
TASK = UUID(int=3)
COURSE = UUID(int=4)


def task_data(**changes):
    data = {
        "id": TASK,
        "course_id": COURSE,
        "title": "Prepare for exam",
        "due_at": NOW + timedelta(days=2),
        "weight_percent": Decimal("25"),
        "estimated_effort_minutes": 180,
        "remaining_effort_minutes": 120,
        "difficulty": 3,
    }
    data.update(changes)
    return data


def request_data(**changes):
    data = {
        "student_id": STUDENT,
        "plan_id": PLAN,
        "evaluated_at": NOW,
        "tasks": [task_data()],
        "availability": [
            {
                "id": UUID(int=10),
                "interval": {
                    "start_at": NOW,
                    "end_at": NOW + timedelta(hours=3),
                },
            }
        ],
        "commitments": [
            {
                "id": UUID(int=11),
                "title": "Class",
                "confirmed": True,
                "interval": {
                    "start_at": NOW + timedelta(hours=1),
                    "end_at": NOW + timedelta(hours=2),
                },
            }
        ],
    }
    data.update(changes)
    return data


def test_valid_request_round_trips_as_json():
    request = PlanningRequest.model_validate(
        request_data()
    )
    restored = PlanningRequest.model_validate_json(
        request.model_dump_json()
    )

    assert restored == request
    assert request.max_block_minutes == 60
    assert request.tasks[0].weight_percent == Decimal("25")


def test_empty_collections_are_allowed():
    request = PlanningRequest(
        student_id=STUDENT,
        plan_id=PLAN,
        evaluated_at=NOW,
    )

    assert request.tasks == ()
    assert request.availability == ()
    assert request.commitments == ()


@pytest.mark.parametrize(
    "field", ["evaluated_at", "due_at"]
)
def test_naive_datetimes_are_rejected(field):
    naive = NOW.replace(tzinfo=None)
    payload = request_data()

    if field == "due_at":
        payload["tasks"] = [task_data(due_at=naive)]
    else:
        payload["evaluated_at"] = naive

    with pytest.raises(ValidationError):
        PlanningRequest.model_validate(payload)


@pytest.mark.parametrize("end_offset", [0, -1])
def test_invalid_time_intervals_are_rejected(end_offset):
    payload = request_data(
        availability=[
            {
                "id": UUID(int=10),
                "interval": {
                    "start_at": NOW,
                    "end_at": NOW + timedelta(
                        minutes=end_offset
                    ),
                },
            }
        ]
    )

    with pytest.raises(
        ValidationError, match="Interval end"
    ):
        PlanningRequest.model_validate(payload)


@pytest.mark.parametrize(
    "weight", ["-1", "101", "NaN"]
)
def test_invalid_assessment_weight_is_rejected(weight):
    with pytest.raises(ValidationError):
        PlanningRequest.model_validate(
            request_data(
                tasks=[
                    task_data(weight_percent=weight)
                ]
            )
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("estimated_effort_minutes", 0),
        ("remaining_effort_minutes", -1),
        ("difficulty", 0),
        ("difficulty", 6),
    ],
)
def test_invalid_task_numbers_are_rejected(
    field, value
):
    with pytest.raises(ValidationError):
        PlanningRequest.model_validate(
            request_data(
                tasks=[
                    task_data(**{field: value})
                ]
            )
        )


@pytest.mark.parametrize("limit", [0, -1, True])
def test_invalid_block_limit_is_rejected(limit):
    with pytest.raises(ValidationError):
        PlanningRequest.model_validate(
            request_data(max_block_minutes=limit)
        )


def test_blank_task_title_is_rejected():
    with pytest.raises(
        ValidationError, match="Task title"
    ):
        PlanningRequest.model_validate(
            request_data(
                tasks=[task_data(title="  ")]
            )
        )


def test_unexpected_fields_are_rejected():
    with pytest.raises(
        ValidationError, match="extra_forbidden"
    ):
        PlanningRequest.model_validate(
            request_data(unknown=True)
        )


@pytest.mark.parametrize(
    "collection,record",
    [
        ("tasks", lambda: task_data()),
        (
            "availability",
            lambda: request_data()["availability"][0],
        ),
        (
            "commitments",
            lambda: request_data()["commitments"][0],
        ),
    ],
)
def test_duplicate_ids_are_rejected(collection, record):
    duplicate = record()

    with pytest.raises(
        ValidationError, match="Duplicate"
    ):
        PlanningRequest.model_validate(
            request_data(
                **{collection: [duplicate, duplicate]}
            )
        )


def test_unconfirmed_commitment_defaults_to_false():
    commitment = request_data()[
        "commitments"
    ][0].copy()
    commitment.pop("confirmed")

    request = PlanningRequest.model_validate(
        request_data(commitments=[commitment])
    )

    assert request.commitments[0].confirmed is False


def test_response_serializes_explanations_blocks_and_shortfalls():
    data = {
        "student_id": STUDENT,
        "plan_id": PLAN,
        "evaluated_at": NOW,
        "priorities": [
            {
                "rank": 1,
                "task_id": TASK,
                "total_score": Decimal("43.50"),
                "available_minutes_before_deadline": 120,
                "capacity_shortfall_minutes": 0,
                "contributions": [
                    {
                        "factor": "deadline",
                        "points": Decimal("28"),
                        "reason": "Due in two days",
                    }
                ],
            }
        ],
        "blocks": [
            {
                "id": UUID(int=20),
                "task_id": TASK,
                "interval": {
                    "start_at": NOW,
                    "end_at": NOW + timedelta(hours=1),
                },
                "duration_minutes": 60,
            }
        ],
        "allocations": [
            {
                "task_id": TASK,
                "allocated_minutes": 60,
                "unallocated_minutes": 60,
            }
        ],
        "total_scheduled_minutes": 60,
    }

    response = PlanningResponse.model_validate(data)
    restored = PlanningResponse.model_validate_json(
        response.model_dump_json()
    )

    assert restored == response
    assert (
        restored.priorities[0].total_score
        == Decimal("43.50")
    )
    assert restored.blocks[0].duration_minutes == 60
    assert (
        restored.allocations[0].unallocated_minutes
        == 60
    )


def test_negative_response_minutes_are_rejected():
    with pytest.raises(ValidationError):
        PlanningResponse.model_validate(
            {
                "student_id": STUDENT,
                "plan_id": PLAN,
                "evaluated_at": NOW,
                "priorities": [],
                "blocks": [],
                "allocations": [],
                "total_scheduled_minutes": -1,
            }
        )


def test_unknown_priority_factor_is_rejected():
    with pytest.raises(ValidationError):
        PriorityContributionResponse(
            factor="unknown",
            points=Decimal("3"),
            reason="Unknown factor",
        )
