
from uuid import UUID

from app.application.planning.assessment_inputs import PlanningAssessment
from app.domain.planning.academic_task import AcademicTask


def create_task_from_assessment(
    assessment: PlanningAssessment,
    *,
    task_id: UUID,
) -> AcademicTask:
    """Create initial FA2 work from an approved FA1 planning input."""

    if not isinstance(assessment, PlanningAssessment):
        raise TypeError("Expected a PlanningAssessment")

    return AcademicTask(
        id=task_id,
        course_id=assessment.course_id,
        title=assessment.title,
        due_at=assessment.due_at,
        weight_percent=assessment.weight_percent,
        estimated_effort_minutes=assessment.estimated_effort_minutes,
        remaining_effort_minutes=assessment.estimated_effort_minutes,
        difficulty=assessment.difficulty,
        source_assessment_id=assessment.id,
    )
