"""Authenticated, read-only FA2 recovery-preview HTTP endpoint."""

from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_student_id
from app.api.v1.persistent_planning import get_db_session
from app.api.v1.persistent_planning_adapter import (
    study_plan_to_response,
)
from app.api.v1.planning_schemas import (
    IntervalSchema,
    PriorityContributionResponse,
    RankedTaskResponse,
    StudyBlockResponse,
    TaskAllocationResponse,
)
from app.api.v1.recovery_preview_schemas import (
    RecoveryAcceptanceRequest,
    RecoveryAcceptanceResponse,
    RecoveryPreviewRequest,
    RecoveryPreviewResponse,
    RecoveryTaskBalanceResponse,
)
from app.application.planning.recovery_orchestration import (
    ReadOnlyRecoveryOrchestrationService,
    RecoveryPreview,
)
from app.application.planning.recovery_proposal_token import (
    confirmation_scheduling_floor,
)
from app.application.planning.recovery_token_issuance import (
    RecoveryTokenIssuanceError,
    issue_recovery_preview_token,
)
from app.application.planning.recovery_workflow import (
    RecoveryProposalStatus,
)
from app.security.recovery_token_config import (
    RecoveryTokenConfigurationError,
    load_recovery_token_codec,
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
from app.infrastructure.recovery_acceptance import (
    RecoveryAcceptanceNotFound,
    accept_recovery_for_student,
)
from app.infrastructure.student_transaction_lock import (
    lock_student_for_update,
)


MINUTE = timedelta(minutes=1)


def recovery_server_now() -> datetime:
    """Trusted UTC clock, sampled inside the preview transaction."""

    return datetime.now(timezone.utc)

router = APIRouter(
    prefix="/api/v1/planning/revisions",
    tags=["Recovery Preview", "Recovery Acceptance"],
)


class RecoveryAcceptanceRoute(APIRoute):
    """Prevent sensitive request data from entering validation responses."""

    def get_route_handler(self):
        original_handler = super().get_route_handler()

        async def protected_handler(request: Request) -> Response:
            try:
                return await original_handler(request)
            except RequestValidationError as exc:
                # Map known validation failures to fixed safe messages.
                # Never serialize request values, arbitrary field names,
                # raw exception messages or validation context.
                messages = []

                for error in exc.errors():
                    location = tuple(error.get("loc", ()))
                    kind = error.get("type")

                    if location == ("body", "confirmed"):
                        message = (
                            "confirmed is required."
                            if kind == "missing"
                            else "confirmed must be a boolean."
                        )
                    elif location == ("body", "proposal_token"):
                        message = (
                            "proposal_token is required."
                            if kind == "missing"
                            else (
                                "proposal_token must be a non-empty "
                                "string of permitted length."
                            )
                        )
                    elif location == ("path", "revision_id"):
                        message = "Invalid revision identifier."
                    elif kind == "extra_forbidden":
                        message = (
                            "Unexpected request fields are not allowed."
                        )
                    else:
                        message = "Invalid recovery confirmation request."

                    if message not in messages:
                        messages.append(message)

                return JSONResponse(
                    status_code=422,
                    content={
                        "detail": (
                            " ".join(messages)
                            or "Invalid recovery confirmation request."
                        )
                    },
                    headers={"Cache-Control": "no-store"},
                )

        return protected_handler


acceptance_router = APIRouter(
    route_class=RecoveryAcceptanceRoute,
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
    response: Response,
) -> RecoveryPreviewResponse:
    """Calculate a recovery proposal; never persist or accept it.

    Student identity is authenticated, not supplied in the request.
    Recovery evidence is collected under the shared student lock.
    Future acceptance must independently revalidate freshness.
    """

    with session.begin():
        # Acquire the same student row lock used by all cooperating
        # FA1 and FA2 writers before collecting recovery evidence.
        if not lock_student_for_update(session, student_id):
            raise HTTPException(
                status_code=404,
                detail="Study plan revision not found.",
            )

        service = ReadOnlyRecoveryOrchestrationService(
            SqlAlchemyStudyPlanRevisionReader(session),
            SqlAlchemyStudySessionReportRepository(session),
            SqlAlchemySchedulingInputsRepository(session),
        )

        # No academic-data writes, report writes or plan replacement.
        # Transaction completion releases the shared student lock.
        proposal_id = uuid4()

        evaluation = request.evaluated_at
        timing_settings = {}

        if request.for_acceptance:
            evaluation = recovery_server_now()
            timing_settings["scheduling_not_before"] = (
                confirmation_scheduling_floor(evaluation)
            )

        preview = service.preview_for_student(
            student_id=student_id,
            revision_id=revision_id,
            proposal_id=proposal_id,
            evaluated_at=evaluation,
            max_block_minutes=request.max_block_minutes,
            **timing_settings,
        )

        if preview is None:
            raise HTTPException(
                status_code=404,
                detail="Study plan revision not found.",
            )

        serialized = _preview_response(
            preview,
            evaluated_at=evaluation,
        )

        response.headers["Cache-Control"] = "no-store"

        # Load operator configuration only after authentication,
        # ownership checks, and successful preview computation.
        try:
            codec = load_recovery_token_codec()
        except RecoveryTokenConfigurationError:
            raise HTTPException(
                status_code=503,
                detail="Recovery token signing is unavailable.",
                headers={"Cache-Control": "no-store"},
            ) from None

        if codec is None:
            return serialized

        # The signed evidence must match the exact server request
        # and the proposal identity used during computation.
        if preview.can_propose_blocks:
            evidence = preview.evidence
            proposal = preview.proposal

            if (
                evidence is None
                or proposal is None
                or evidence.evaluated_at != evaluation
                or evidence.scheduling_not_before
                    != timing_settings.get("scheduling_not_before")
                or evidence.max_block_minutes != request.max_block_minutes
                or proposal.proposal_id != proposal_id
            ):
                raise HTTPException(
                    status_code=500,
                    detail="Recovery proposal binding is inconsistent.",
                    headers={"Cache-Control": "no-store"},
                )

        try:
            token = issue_recovery_preview_token(
                preview,
                codec=codec,
                student_id=student_id,
                source_revision_id=revision_id,
                now=recovery_server_now(),
            )
        except RecoveryTokenIssuanceError:
            raise HTTPException(
                status_code=500,
                detail="Recovery proposal binding is inconsistent.",
                headers={"Cache-Control": "no-store"},
            ) from None

        if token is None:
            return serialized

        # Revalidate the complete response instead of using
        # model_copy(update=...), which bypasses model validation.
        return RecoveryPreviewResponse.model_validate(
            {
                **serialized.model_dump(),
                "proposal_token": token,
            }
        )


@acceptance_router.post(
    "/{revision_id}/recovery/accept",
    response_model=RecoveryAcceptanceResponse,
    responses={
        401: {"description": "Authentication required"},
        404: {"description": "Source revision not found"},
        409: {"description": "Recovery proposal no longer eligible"},
        422: {"description": "Invalid recovery confirmation"},
        503: {"description": "Recovery acceptance unavailable"},
    },
)
def accept_historical_recovery(
    revision_id: UUID,
    request: RecoveryAcceptanceRequest,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
    response: Response,
) -> RecoveryAcceptanceResponse:
    """Persist an explicitly confirmed, authenticated recovery proposal."""

    no_store = {"Cache-Control": "no-store"}

    if request.confirmed is not True:
        raise HTTPException(
            status_code=422,
            detail="Explicit recovery confirmation is required.",
            headers=no_store,
        )

    try:
        codec = load_recovery_token_codec()
    except RecoveryTokenConfigurationError:
        raise HTTPException(
            status_code=503,
            detail="Recovery acceptance is unavailable.",
            headers=no_store,
        ) from None

    if codec is None:
        raise HTTPException(
            status_code=503,
            detail="Recovery acceptance is unavailable.",
            headers=no_store,
        )

    try:
        # The existing coordinator owns the transaction.
        # Do not open a second transaction around it.
        accepted = accept_recovery_for_student(
            session,
            student_id=student_id,
            source_revision_id=revision_id,
            token=request.proposal_token,
            confirmed=request.confirmed,
            codec=codec,
            clock=recovery_server_now,
        )

    except RecoveryAcceptanceNotFound:
        raise HTTPException(
            status_code=404,
            detail="Study plan revision not found.",
            headers=no_store,
        ) from None

    except ValueError:
        # Never disclose token contents or another student's
        # evidence through an acceptance error.
        raise HTTPException(
            status_code=409,
            detail=(
                "Recovery proposal is no longer eligible. "
                "Refresh your recovery preview."
            ),
            headers=no_store,
        ) from None

    response.headers["Cache-Control"] = "no-store"

    # The transaction has committed. Serialize the accepted
    # revision rather than recomputing scheduling decisions.
    return RecoveryAcceptanceResponse(
        source_revision_id=revision_id,
        revision_id=accepted.revision_id,
        revision_number=accepted.revision_number,
        plan=study_plan_to_response(
            accepted.plan,
            result_snapshot=accepted.result_snapshot,
        ),
    )


router.include_router(acceptance_router)
