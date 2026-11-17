
"""Application service for generating and persisting FA2 study plans."""

from datetime import datetime
from uuid import UUID

from app.application.planning.planning_snapshot import build_planning_snapshot
from app.application.planning.planning_workflow import (
    PlanningWorkflowResult,
    run_planning_workflow,
)
from app.application.ports.scheduling_inputs_repository import (
    SchedulingInputsRepository,
)
from app.application.ports.study_plan_repository import (
    StudyPlanRepository,
)


class PersistentPlanningService:
    """Generate study plans using saved student scheduling inputs."""

    def __init__(
        self,
        inputs_repository: SchedulingInputsRepository,
        plan_repository: StudyPlanRepository,
    ) -> None:
        self._inputs_repository = inputs_repository
        self._plan_repository = plan_repository

    def generate_for_student(
        self,
        *,
        student_id: UUID,
        plan_id: UUID,
        evaluated_at: datetime,
        max_block_minutes: int = 60,
    ) -> PlanningWorkflowResult:
        """Generate and save a student-owned plan.

        Repositories must participate in the caller's transaction.
        This service does not commit the database transaction.
        """

        # 1. Load student-owned scheduling inputs.
        snapshot = self._inputs_repository.load_for_student(
            student_id
        )

        # 2. Run the existing deterministic FA2 scheduler.
        result = run_planning_workflow(
            student_id=student_id,
            plan_id=plan_id,
            evaluated_at=evaluated_at,
            tasks=snapshot.tasks,
            availability=snapshot.availability,
            commitments=snapshot.commitments,
            max_block_minutes=max_block_minutes,
        )

        # 3. Persist the resulting study plan.
        self._plan_repository.save_for_student(
            student_id,
            result.allocation.plan,
            result_snapshot=build_planning_snapshot(
                result,
                evaluated_at=evaluated_at,
            ),
        )

        # 4. Return priorities, allocations, and the saved plan.
        return result
