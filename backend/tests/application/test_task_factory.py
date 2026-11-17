
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.planning.assessment_inputs import PlanningAssessment
from app.application.planning.task_factory import create_task_from_assessment


ASSESSMENT_ID = UUID("11111111-1111-4111-8111-111111111111")
COURSE_ID = UUID("22222222-2222-4222-8222-222222222222")


def make_planning_assessment() -> PlanningAssessment:
    return PlanningAssessment(
        id=ASSESSMENT_ID,
        course_id=COURSE_ID,
        title="Midterm Exam",
        due_at=datetime(2026, 11, 15, 17, tzinfo=timezone.utc),
        weight_percent=Decimal("25"),
        estimated_effort_minutes=180,
        difficulty=3,
    )


def test_creates_task_from_planning_assessment() -> None:
    assessment = make_planning_assessment()
    task_id = uuid4()

    task = create_task_from_assessment(
        assessment,
        task_id=task_id,
    )

    assert task.id == task_id
    assert task.source_assessment_id == ASSESSMENT_ID
    assert task.course_id == COURSE_ID
    assert task.title == "Midterm Exam"
    assert task.due_at == assessment.due_at
    assert task.weight_percent == Decimal("25")
    assert task.remaining_effort_minutes == 180


def test_initial_effort_matches_confirmed_estimate() -> None:
    assessment = make_planning_assessment()

    task = create_task_from_assessment(
        assessment,
        task_id=uuid4(),
    )

    assert task.estimated_effort_minutes == 180
    assert task.remaining_effort_minutes == 180
    assert task.is_complete is False


def test_progress_does_not_change_assessment_information() -> None:
    assessment = make_planning_assessment()

    task = create_task_from_assessment(
        assessment,
        task_id=uuid4(),
    )

    updated = task.with_remaining_effort(60)

    assert updated.remaining_effort_minutes == 60
    assert updated.due_at == assessment.due_at
    assert updated.weight_percent == assessment.weight_percent
    assert updated.source_assessment_id == assessment.id
    assert assessment.estimated_effort_minutes == 180


def test_rejects_unexpected_input_type() -> None:
    with pytest.raises(TypeError, match="PlanningAssessment"):
        create_task_from_assessment(
            "invalid",
            task_id=uuid4(),
        )


def test_rejects_invalid_task_id() -> None:
    with pytest.raises(ValueError, match="UUID"):
        create_task_from_assessment(
            make_planning_assessment(),
            task_id="invalid",
        )
