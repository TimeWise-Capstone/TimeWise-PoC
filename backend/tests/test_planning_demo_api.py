
from datetime import datetime, timezone
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.api.v1.planning_schemas import PlanningResponse
from app.main import create_app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    with TestClient(create_app()) as test_client:
        yield test_client

ENDPOINT = "/api/v1/demo/planning/generate"
NOW = datetime(2026, 11, 4, 9, tzinfo=timezone.utc)


def at(hour: int) -> str:
    return datetime(
        2026, 11, 4, hour, tzinfo=timezone.utc
    ).isoformat()


def task(identifier: int, weight: str = "25") -> dict:
    return {
        "id": str(UUID(int=identifier)),
        "course_id": str(UUID(int=3)),
        "title": f"Task {identifier}",
        "due_at": at(15),
        "weight_percent": weight,
        "estimated_effort_minutes": 180,
        "remaining_effort_minutes": 90,
        "difficulty": 3,
    }


def interval(start: int, end: int) -> dict:
    return {
        "start_at": at(start),
        "end_at": at(end),
    }


def payload(
    *,
    tasks=None,
    availability=None,
    commitments=None,
) -> dict:
    return {
        "student_id": str(UUID(int=1)),
        "plan_id": str(UUID(int=2)),
        "evaluated_at": NOW.isoformat(),
        "tasks": [task(10)] if tasks is None else tasks,
        "availability": [
            {
                "id": str(UUID(int=20)),
                "interval": interval(9, 12),
            }
        ] if availability is None else availability,
        "commitments": [] if commitments is None else commitments,
    }


def test_endpoint_generates_real_study_plan(client):
    request = payload(
        tasks=[
            task(11, weight="25"),
            task(10, weight="90"),
        ],
        commitments=[
            {
                "id": str(UUID(int=21)),
                "title": "Lecture",
                "confirmed": True,
                "interval": interval(10, 11),
            }
        ],
    )

    response = client.post(ENDPOINT, json=request)

    assert response.status_code == 200, response.text

    result = PlanningResponse.model_validate(
        response.json()
    )

    assert result.student_id == UUID(int=1)
    assert result.total_scheduled_minutes == 120
    assert len(result.blocks) == 3

    assert [
        item.task_id for item in result.priorities
    ] == [
        UUID(int=10),
        UUID(int=11),
    ]

    assert [
        item.unallocated_minutes
        for item in result.allocations
    ] == [0, 60]

    assert result.blocks[0].interval.start_at == (
        datetime.fromisoformat(at(9))
    )
    assert result.blocks[0].interval.end_at == (
        datetime.fromisoformat(at(10))
    )


def test_repeated_requests_are_deterministic(client):
    request = payload()

    first = client.post(ENDPOINT, json=request)
    second = client.post(ENDPOINT, json=request)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()


def test_empty_request_returns_empty_plan(client):
    response = client.post(
        ENDPOINT,
        json=payload(tasks=[], availability=[]),
    )

    assert response.status_code == 200
    assert response.json()["blocks"] == []
    assert response.json()["priorities"] == []
    assert response.json()["total_scheduled_minutes"] == 0


def test_no_availability_reports_remaining_work(client):
    response = client.post(
        ENDPOINT,
        json=payload(availability=[]),
    )

    assert response.status_code == 200
    assert response.json()["blocks"] == []
    assert (
        response.json()["allocations"][0]["unallocated_minutes"]
        == 90
    )


def test_unconfirmed_commitment_does_not_block_study_time(client):
    response = client.post(
        ENDPOINT,
        json=payload(
            availability=[
                {
                    "id": str(UUID(int=20)),
                    "interval": interval(9, 11),
                }
            ],
            commitments=[
                {
                    "id": str(UUID(int=21)),
                    "title": "Tentative event",
                    "confirmed": False,
                    "interval": interval(9, 11),
                }
            ],
        ),
    )

    assert response.status_code == 200
    assert response.json()["total_scheduled_minutes"] == 90


def test_confirmed_commitment_blocks_study_time(client):
    response = client.post(
        ENDPOINT,
        json=payload(
            availability=[
                {
                    "id": str(UUID(int=20)),
                    "interval": interval(9, 11),
                }
            ],
            commitments=[
                {
                    "id": str(UUID(int=21)),
                    "title": "Lecture",
                    "confirmed": True,
                    "interval": interval(9, 11),
                }
            ],
        ),
    )

    assert response.status_code == 200
    assert response.json()["total_scheduled_minutes"] == 0
    assert response.json()["allocations"][0]["unallocated_minutes"] == 90


def test_invalid_time_interval_returns_422(client):
    request = payload()
    request["availability"][0]["interval"]["end_at"] = at(9)

    response = client.post(ENDPOINT, json=request)

    assert response.status_code == 422


def test_naive_evaluation_time_returns_422(client):
    request = payload()
    request["evaluated_at"] = "2026-11-04T09:00:00"

    response = client.post(ENDPOINT, json=request)

    assert response.status_code == 422


def test_duplicate_task_ids_return_422(client):
    request = payload(tasks=[task(10), task(10)])

    response = client.post(ENDPOINT, json=request)

    assert response.status_code == 422


def test_invalid_assessment_weight_returns_422(client):
    response = client.post(
        ENDPOINT,
        json=payload(tasks=[task(10, weight="101")]),
    )

    assert response.status_code == 422


def test_unexpected_request_fields_return_422(client):
    request = payload()
    request["unknown_field"] = True

    response = client.post(ENDPOINT, json=request)

    assert response.status_code == 422


def test_endpoint_appears_in_openapi(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert ENDPOINT in response.json()["paths"]
    assert "post" in response.json()["paths"][ENDPOINT]
