"""Authenticated, read-only FA2 recovery-preview HTTP endpoint."""

from datetime import datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_student_id
from app.api.v1.persistent_planning import get_db_session
from app.api.v1.planning_schemas import (
    IntervalSchema,
    PriorityContributionResponse,
    RankedTaskResponse,
    StudyBlockResponse,
    TaskAllocationResponse,
)
from app.api.v1.recovery_preview_schemas import (
    RecoveryPreviewRequest,
    RecoveryPreviewResponse,
    RecoveryTaskBalanceResponse,
)
from app.application.planning.recovery_orchestration import (
    ReadOnlyRecoveryOrchestrationService,
    RecoveryPreview,
)
from app.application.planning.recovery_workflow import (
    RecoveryProposalStatus,
)
from app.infrastructure.repositories.scheduling_inputs_repository import (
    SqlAlchemySchedulingInputsRepository,
)
from app.infrastructure.repositories.study_plan_revision_reader import (
    SqlAlchemyStudyPlanRevisionReader,
)
from app.infrastructure.repositories.study_session_report_repository import (
    SqlAlchemyStudySessionReportRepository,
)


MINUTE = timedelta(minutes=1)

router = APIRouter(
    prefix="/api/v1/planning/revisions",
    tags=["Recovery Preview"],
)


def _block_response(block) -> StudyBlockResponse:
    return StudyBlockResponse(
        id=block.id,
        task_id=block.task_id,
        interval=IntervalSchema(
            start_at=block.interval.start_at,
            end_at=block.interval.end_at,
        ),
        duration_minutes=block.duration // MINUTE,
    )


def _balance_response(item) -> RecoveryTaskBalanceResponse:
    return RecoveryTaskBalanceResponse(
        task_id=item.task_id,
        generated_remaining_minutes=item.generated_remaining_minutes,
        stored_remaining_minutes=item.stored_remaining_minutes,
        reported_completed_minutes=item.reported_completed_minutes,
        reserved_minutes=item.reserved_minutes,
        effective_remaining_minutes=item.effective_remaining_minutes,
        unreserved_minutes=item.unreserved_minutes,
        progress_write_required=item.progress_write_required,
        review_reason=item.review_reason,
    )


def _priority_response(item) -> RankedTaskResponse:
    return RankedTaskResponse(
        rank=item.rank,
        task_id=item.task.id,
        total_score=item.explanation.total_score,
        available_minutes_before_deadline=(
            item.explanation.context.available_minutes_before_deadline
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


def _preview_response(
    preview: RecoveryPreview,
    *,
    evaluated_at: datetime,
) -> RecoveryPreviewResponse:
    """Serialize evidence without making review-required work actionable."""

    proposal = preview.proposal

    if proposal is not None:
        if (
            proposal.source_plan_id != preview.source_plan_id
            or proposal.status != preview.status
        ):
            raise ValueError(
                "Recovery proposal does not match its source preview."
            )

    balances = (
        ()
        if proposal is None
        else tuple(
            _balance_response(item)
            for item in proposal.reconciliation.tasks
        )
    )

    protected = (
        ()
        if proposal is None
        else tuple(
            _block_response(block)
            for block in proposal.protected_blocks
        )
    )

    if preview.status is RecoveryProposalStatus.NEEDS_REVIEW:
        return RecoveryPreviewResponse(
            source_revision_id=preview.source_revision_id,
            source_plan_id=preview.source_plan_id,
            source_revision_number=preview.source_revision_number,
            evaluated_at=evaluated_at,
            status=preview.status,
            can_propose_blocks=False,
            proposal_id=None,
            review_reasons=preview.review_reasons,
            protected_blocks=protected,
            proposed_blocks=(),
            task_balances=balances,
            priorities=(),
            allocations=(),
            unallocated_minutes=None,
        )

    if (
        proposal is None
        or proposal.allocation is None
        or not preview.can_propose_blocks
    ):
        raise ValueError(
            "Actionable recovery preview has no allocation."
        )

    return RecoveryPreviewResponse(
        source_revision_id=preview.source_revision_id,
        source_plan_id=preview.source_plan_id,
        source_revision_number=preview.source_revision_number,
        evaluated_at=evaluated_at,
        status=preview.status,
        can_propose_blocks=True,
        proposal_id=proposal.proposal_id,
        review_reasons=(),
        protected_blocks=protected,
        proposed_blocks=tuple(
            _block_response(block)
            for block in proposal.proposed_blocks
        ),
        task_balances=balances,
        priorities=tuple(
            _priority_response(item)
            for item in proposal.ranked_tasks
        ),
        allocations=tuple(
            TaskAllocationResponse(
                task_id=item.task_id,
                allocated_minutes=item.allocated_minutes,
                unallocated_minutes=item.unallocated_minutes,
            )
            for item in proposal.allocation.task_allocations
        ),
        unallocated_minutes=proposal.unallocated_minutes,
    )


@router.post(
    "/{revision_id}/recovery/preview",
    response_model=RecoveryPreviewResponse,
)
def preview_historical_recovery(
    revision_id: UUID,
    request: RecoveryPreviewRequest,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> RecoveryPreviewResponse:
    """Calculate a recovery proposal; never persist or accept it.

    Student identity is authenticated, not supplied in the request.
    The caller must independently verify freshness on future acceptance.
    """

    service = ReadOnlyRecoveryOrchestrationService(
        SqlAlchemyStudyPlanRevisionReader(session),
        SqlAlchemyStudySessionReportRepository(session),
        SqlAlchemySchedulingInputsRepository(session),
    )

    # No repository save, flush, commit or plan replacement.
    preview = service.preview_for_student(
        student_id=student_id,
        revision_id=revision_id,
        proposal_id=uuid4(),
        evaluated_at=request.evaluated_at,
        max_block_minutes=request.max_block_minutes,
    )

    if preview is None:
        raise HTTPException(
            status_code=404,
            detail="Study plan revision not found.",
        )

    return _preview_response(
        preview,
        evaluated_at=request.evaluated_at,
    )