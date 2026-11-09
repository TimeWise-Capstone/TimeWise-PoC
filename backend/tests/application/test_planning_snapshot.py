"""Regression tests for FA2 planning-result snapshots."""

import json
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.api.v1.planning_schemas import (
    RankedTaskResponse,
    TaskAllocationResponse,
)
from app.application.planning.planning_snapshot import (
    build_planning_snapshot,
)
from app.application.planning.planning_workflow import (
    run_planning_workflow,
)
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.time_interval import TimeInterval


@pytest.fixture
def planning_result():
    student_id = uuid4()
    task_id = uuid4()

    evaluated_at = datetime(
        2026, 11, 20, 8, tzinfo=timezone.utc
    )

    task = AcademicTask(
        id=task_id,
        course_id=uuid4(),
        title="Prepare for Assessment",
        due_at=datetime(
            2026, 11, 22, 17, tzinfo=timezone.utc
        ),
        weight_percent=Decimal("25"),
        estimated_effort_minutes=120,
        remaining_effort_minutes=90,
        difficulty=3,
    )

    availability = AvailabilityWindow(
        id=uuid4(),
        student_id=student_id,
        interval=TimeInterval(
            start_at=datetime(
                2026, 11, 20, 9, tzinfo=timezone.utc
            ),
            end_at=datetime(
                2026, 11, 20, 12, tzinfo=timezone.utc
            ),
        ),
    )

    result = run_planning_workflow(
        student_id=student_id,
        plan_id=uuid4(),
        evaluated_at=evaluated_at,
        tasks=(task,),
        availability=(availability,),
        commitments=(),
    )

    return result, evaluated_at, task_id


def test_snapshot_preserves_explanations_and_allocations(planning_result):
    result, evaluated_at, task_id = planning_result

    snapshot = build_planning_snapshot(
        result,
        evaluated_at=evaluated_at,
    )

    assert snapshot["schema_version"] == 1
    assert snapshot["evaluated_at"] == evaluated_at.isoformat()

    assert len(snapshot["priorities"]) == 1
    assert snapshot["priorities"][0]["task_id"] == str(task_id)
    assert snapshot["priorities"][0]["contributions"]

    assert len(snapshot["allocations"]) == 1
    assert snapshot["allocations"][0]["task_id"] == str(task_id)

    for priority in snapshot["priorities"]:
        RankedTaskResponse.model_validate(priority)

    for allocation in snapshot["allocations"]:
        TaskAllocationResponse.model_validate(allocation)


def test_snapshot_is_json_serializable(planning_result):
    result, evaluated_at, _ = planning_result

    snapshot = build_planning_snapshot(
        result,
        evaluated_at=evaluated_at,
    )

    encoded = json.dumps(snapshot, allow_nan=False)
    restored = json.loads(encoded)

    assert restored == snapshot


def test_snapshot_rejects_naive_evaluation_time(planning_result):
    result, _, _ = planning_result

    with pytest.raises(ValueError, match="timezone-aware"):
        build_planning_snapshot(
            result,
            evaluated_at=datetime(2026, 11, 20, 8),
        )
