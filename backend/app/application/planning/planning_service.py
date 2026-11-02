
"""Application orchestration for the TimeWise planning demo."""

from datetime import timedelta

from app.api.v1.planning_schemas import (
    IntervalSchema,
    PlanningRequest,
    PlanningResponse,
    PriorityContributionResponse,
    RankedTaskResponse,
    StudyBlockResponse,
    TaskAllocationResponse,
)
from app.application.planning.prioritize_tasks import prioritize_tasks
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.capacity import calculate_study_capacity
from app.domain.planning.commitment import Commitment
from app.domain.planning.study_allocator import allocate_study_blocks
from app.domain.planning.time_interval import TimeInterval


MINUTE = timedelta(minutes=1)


def _domain_interval(interval: IntervalSchema) -> TimeInterval:
    return TimeInterval(
        start_at=interval.start_at,
        end_at=interval.end_at,
    )


def generate_planning_response(
    request: PlanningRequest,
) -> PlanningResponse:
    """Run the existing M2-M4 pipeline on validated demo inputs."""

    if not isinstance(request, PlanningRequest):
        raise TypeError("Expected a validated PlanningRequest")

    tasks = tuple(
        AcademicTask(
            id=item.id,
            course_id=item.course_id,
            title=item.title,
            due_at=item.due_at,
            weight_percent=item.weight_percent,
            estimated_effort_minutes=item.estimated_effort_minutes,
            remaining_effort_minutes=item.remaining_effort_minutes,
            difficulty=item.difficulty,
            source_assessment_id=item.source_assessment_id,
        )
        for item in request.tasks
    )

    availability = tuple(
        AvailabilityWindow(
            id=item.id,
            student_id=request.student_id,
            interval=_domain_interval(item.interval),
        )
        for item in request.availability
    )

    commitments = tuple(
        Commitment(
            id=item.id,
            student_id=request.student_id,
            title=item.title,
            interval=_domain_interval(item.interval),
            confirmed=item.confirmed,
        )
        for item in request.commitments
    )

    capacity = calculate_study_capacity(
        student_id=request.student_id,
        availability=availability,
        commitments=commitments,
    )

    ranked_tasks = prioritize_tasks(
        tasks,
        capacity=capacity,
        evaluated_at=request.evaluated_at,
    )

    result = allocate_study_blocks(
        ranked_tasks,
        student_id=request.student_id,
        plan_id=request.plan_id,
        capacity=capacity,
        evaluated_at=request.evaluated_at,
        max_block_minutes=request.max_block_minutes,
    )

    priorities = tuple(
        RankedTaskResponse(
            rank=item.rank,
            task_id=item.task.id,
            total_score=item.explanation.total_score,
            available_minutes_before_deadline=(
                item.explanation.context
                .available_minutes_before_deadline
            ),
            capacity_shortfall_minutes=(
                item.capacity_shortfall_minutes
            ),
            contributions=tuple(
                PriorityContributionResponse(
                    factor=contribution.factor.value,
                    points=contribution.points,
                    reason=contribution.reason,
                )
                for contribution in item.explanation.contributions
            ),
        )
        for item in ranked_tasks
    )

    blocks = tuple(
        StudyBlockResponse(
            id=block.id,
            task_id=block.task_id,
            interval=IntervalSchema(
                start_at=block.interval.start_at,
                end_at=block.interval.end_at,
            ),
            duration_minutes=block.duration // MINUTE,
        )
        for block in result.plan.blocks
    )

    allocations = tuple(
        TaskAllocationResponse(
            task_id=item.task_id,
            allocated_minutes=item.allocated_minutes,
            unallocated_minutes=item.unallocated_minutes,
        )
        for item in result.task_allocations
    )

    return PlanningResponse(
        student_id=result.plan.student_id,
        plan_id=result.plan.id,
        evaluated_at=request.evaluated_at,
        priorities=priorities,
        blocks=blocks,
        allocations=allocations,
        total_scheduled_minutes=sum(
            block.duration_minutes for block in blocks
        ),
    )
