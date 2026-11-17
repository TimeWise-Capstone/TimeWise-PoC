"""Verify the persistent service passes its snapshot to storage."""

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from app.application.planning import persistent_planning
from app.application.planning.planning_workflow import (
    PlanningWorkflowResult,
)
from app.domain.planning.study_plan import StudyPlan


def test_service_passes_snapshot_from_same_workflow(monkeypatch):
    student_id = uuid4()
    plan_id = uuid4()
    evaluated_at = datetime(2026, 11, 20, 8, tzinfo=timezone.utc)

    plan = StudyPlan(
        id=plan_id,
        student_id=student_id,
    )

    workflow = PlanningWorkflowResult(
        ranked_tasks=(),
        allocation=SimpleNamespace(
            plan=plan,
            task_allocations=(),
        ),
    )

    def fake_workflow(**kwargs):
        assert kwargs["student_id"] == student_id
        assert kwargs["plan_id"] == plan_id
        assert kwargs["evaluated_at"] == evaluated_at
        return workflow

    monkeypatch.setattr(
        persistent_planning,
        "run_planning_workflow",
        fake_workflow,
    )

    inputs = MagicMock()
    inputs.load_for_student.return_value = SimpleNamespace(
        tasks=(),
        availability=(),
        commitments=(),
    )

    plans = MagicMock()

    service = persistent_planning.PersistentPlanningService(
        inputs,
        plans,
    )

    result = service.generate_for_student(
        student_id=student_id,
        plan_id=plan_id,
        evaluated_at=evaluated_at,
    )

    assert result is workflow

    plans.save_for_student.assert_called_once()

    args, kwargs = plans.save_for_student.call_args

    assert args == (student_id, plan)

    snapshot = kwargs["result_snapshot"]

    assert snapshot["schema_version"] == 1
    assert snapshot["evaluated_at"] == evaluated_at.isoformat()
    assert snapshot["priorities"] == []
    assert snapshot["allocations"] == []

    assert json.loads(json.dumps(snapshot)) == snapshot
