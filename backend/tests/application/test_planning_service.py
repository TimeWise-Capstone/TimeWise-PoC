
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest

from app.api.v1.planning_schemas import (
    PlanningRequest,
    PlanningResponse,
)
from app.application.planning.planning_service import (
    generate_planning_response,
)


NOW = datetime(2026, 11, 4, 9, tzinfo=timezone.utc)
STUDENT = UUID(int=1)
PLAN = UUID(int=2)
COURSE = UUID(int=3)


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(
        2026, 11, 4, hour, minute, tzinfo=timezone.utc
    )


def task(
    identifier: int,
    *,
    weight: str = "25",
    remaining: int = 90,
) -> dict:
    return {
        "id": UUID(int=identifier),
        "course_id": COURSE,
        "title": f"Task {identifier}",
        "due_at": at(15),
        "weight_percent": weight,
        "estimated_effort_minutes": 180,
        "remaining_effort_minutes": remaining,
        "difficulty": 3,
    }


def interval(start: int, end: int) -> dict:
    return {
        "start_at": at(start),
        "end_at": at(end),
    }


def planning_request(
    tasks,
    *,
    availability=None,
    commitments=None,
    evaluated_at=NOW,
) -> PlanningRequest:
    return PlanningRequest.model_validate(
        {
            "student_id": STUDENT,
            "plan_id": PLAN,
            "evaluated_at": evaluated_at,
            "tasks": tasks,
            "availability": (
                availability if availability is not None else []
            ),
            "commitments": (
                commitments if commitments is not None else []
            ),
        }
    )


def test_full_pipeline_schedules_ranked_tasks_without_overlap():
    high = task(10, weight="90")
    low = task(11, weight="25")

    request = planning_request(
        [low, high],
        availability=[
            {
                "id": UUID(int=20),
                "interval": interval(9, 12),
            }
        ],
        commitments=[
            {
                "id": UUID(int=21),
                "title": "Lecture",
                "confirmed": True,
                "interval": interval(10, 11),
            }
        ],
    )

    result = generate_planning_response(request)

    assert isinstance(result, PlanningResponse)
    assert result.student_id == STUDENT
    assert result.plan_id == PLAN

    assert [item.task_id for item in result.priorities] == [
        UUID(int=10),
        UUID(int=11),
    ]

    assert result.total_scheduled_minutes == 120

    assert [
        (block.interval.start_at, block.interval.end_at)
        for block in result.blocks
    ] == [
        (at(9), at(10)),
        (at(11), at(11, 30)),
        (at(11, 30), at(12)),
    ]

    by_id = {
        item.task_id: item for item in result.allocations
    }

    assert by_id[UUID(int=10)].allocated_minutes == 90
    assert by_id[UUID(int=10)].unallocated_minutes == 0
    assert by_id[UUID(int=11)].allocated_minutes == 30
    assert by_id[UUID(int=11)].unallocated_minutes == 60


def test_priority_shortfall_differs_from_shared_allocation():
    request = planning_request(
        [task(10, weight="90"), task(11)],
        availability=[
            {
                "id": UUID(int=20),
                "interval": interval(9, 11),
            }
        ],
    )

    result = generate_planning_response(request)

    assert all(
        item.capacity_shortfall_minutes == 0
        for item in result.priorities
    )

    assert (
        sum(item.unallocated_minutes for item in result.allocations)
        == 60
    )


def test_unconfirmed_commitment_does_not_block_time():
    request = planning_request(
        [task(10)],
        availability=[
            {
                "id": UUID(int=20),
                "interval": interval(9, 11),
            }
        ],
        commitments=[
            {
                "id": UUID(int=21),
                "title": "Tentative event",
                "confirmed": False,
                "interval": interval(9, 11),
            }
        ],
    )

    result = generate_planning_response(request)

    assert result.total_scheduled_minutes == 90
    assert result.allocations[0].unallocated_minutes == 0


def test_no_available_time_reports_unallocated_work():
    request = planning_request([task(10)])

    result = generate_planning_response(request)

    assert result.blocks == ()
    assert result.total_scheduled_minutes == 0
    assert result.allocations[0].unallocated_minutes == 90
    assert result.priorities[0].capacity_shortfall_minutes == 90


def test_completed_tasks_are_excluded():
    request = planning_request(
        [task(10, remaining=0)]
    )

    result = generate_planning_response(request)

    assert result.priorities == ()
    assert result.blocks == ()
    assert result.allocations == ()


def test_empty_request_returns_empty_plan():
    request = planning_request([])

    result = generate_planning_response(request)

    assert result.priorities == ()
    assert result.blocks == ()
    assert result.allocations == ()
    assert result.total_scheduled_minutes == 0


def test_invalid_service_input_is_rejected():
    with pytest.raises(TypeError, match="PlanningRequest"):
        generate_planning_response({"invalid": True})
