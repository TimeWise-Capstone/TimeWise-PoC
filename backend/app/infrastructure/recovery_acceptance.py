"""Atomic FA2 recovery acceptance using existing repositories.

Internal transaction coordinator. Not an HTTP endpoint.
Historical report-alias resolution must be integrated before
student-facing acceptance is enabled.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from hmac import compare_digest
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.planning.recovery_acceptance_composition import (
    prepare_recovery_acceptance,
)
from app.application.planning.recovery_orchestration import (
    ReadOnlyRecoveryOrchestrationService,
)
from app.application.planning.recovery_proposal_freshness import (
    reconstruct_verified_recovery_proposal,
    recheck_verified_recovery_time,
)
from app.application.planning.recovery_proposal_token import (
    MAX_TOKEN_LENGTH,
    RecoveryProposalTokenCodec,
    RecoveryProposalTokenError,
)
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionRecord,
)
from app.infrastructure.repositories.scheduling_inputs_repository import (
    SqlAlchemySchedulingInputsRepository,
)
from app.infrastructure.repositories.study_plan_repository import (
    SqlAlchemyStudyPlanRepository,
)
from app.infrastructure.repositories.study_plan_revision_reader import (
    HistoricalStudyPlanRevision,
    SqlAlchemyStudyPlanRevisionReader,
)
from app.infrastructure.repositories.study_session_report_repository import (
    SqlAlchemyStudySessionReportRepository,
)
from app.infrastructure.student_transaction_lock import (
    lock_student_for_update,
)


class RecoveryAcceptanceNotFound(ValueError):
    """The requested recovery source is inaccessible."""


def _find_accepted_retry(
    session: Session,
    *,
    student_id: UUID,
    source: HistoricalStudyPlanRevision,
    token_digest: str,
    revisions: SqlAlchemyStudyPlanRevisionReader,
) -> HistoricalStudyPlanRevision | None:
    """Find the original result of an exact accepted request.

    Only the digest of a previously authenticated token is stored.
    The original token is not persisted.

    A receipt is scoped to the authenticated student, source plan,
    source revision and exact accepted token.
    """

    candidates = session.scalars(
        select(StudyPlanRevisionRecord).where(
            StudyPlanRevisionRecord.student_id == student_id,
            StudyPlanRevisionRecord.plan_id == source.plan.id,
            StudyPlanRevisionRecord.revision_number
                == source.revision_number + 1,
        )
    ).all()

    for candidate in candidates:
        snapshot = candidate.result_snapshot

        if not isinstance(snapshot, dict):
            continue

        lineage = snapshot.get("recovery_acceptance")

        if not isinstance(lineage, dict):
            continue

        if lineage.get("source_revision_id") != str(
            source.revision_id
        ):
            continue

        receipt = lineage.get("receipt")

        if not isinstance(receipt, dict):
            continue

        stored_digest = receipt.get("token_sha256")

        if (
            not isinstance(stored_digest, str)
            or not stored_digest.isascii()
            or not compare_digest(stored_digest, token_digest)
        ):
            continue

        accepted = revisions.get_for_student(
            student_id,
            candidate.id,
        )

        if accepted is None:
            raise RuntimeError(
                "Accepted recovery revision is unavailable."
            )

        return accepted

    return None


def accept_recovery_for_student(
    session: Session,
    *,
    student_id: UUID,
    source_revision_id: UUID,
    token: str,
    confirmed: bool,
    codec: RecoveryProposalTokenCodec,
    clock: Callable[[], datetime],
) -> HistoricalStudyPlanRevision:
    """Atomically accept an authenticated recovery proposal.

    The caller supplies authenticated student identity and
    trusted server time. This function owns the outer transaction.

    Repositories participate in that transaction without committing
    independently.

    Exact authenticated-owner retries return the original revision,
    including after expiry, by matching the previously stored
    accepted-token digest.
    """

    if confirmed is not True:
        raise ValueError(
            "Explicit recovery confirmation is required."
        )

    if (
        not isinstance(student_id, UUID)
        or not isinstance(source_revision_id, UUID)
    ):
        raise ValueError("Invalid recovery identity.")

    if (
        not isinstance(token, str)
        or not token
        or len(token) > MAX_TOKEN_LENGTH
    ):
        raise RecoveryProposalTokenError(
            "Invalid recovery proposal token."
        )

    token_digest = sha256(
        token.encode("utf-8")
    ).hexdigest()

    with session.begin():
        if not lock_student_for_update(session, student_id):
            raise RecoveryAcceptanceNotFound(
                "Study plan revision not found."
            )

        revisions = SqlAlchemyStudyPlanRevisionReader(session)

        source = revisions.get_for_student(
            student_id,
            source_revision_id,
        )

        if source is None:
            raise RecoveryAcceptanceNotFound(
                "Study plan revision not found."
            )

        # Successful exact retries are resolved before token
        # expiration or latest-revision checks.
        accepted_retry = _find_accepted_retry(
            session,
            student_id=student_id,
            source=source,
            token_digest=token_digest,
            revisions=revisions,
        )

        if accepted_retry is not None:
            return accepted_retry

        service = ReadOnlyRecoveryOrchestrationService(
            revisions,
            SqlAlchemyStudySessionReportRepository(session),
            SqlAlchemySchedulingInputsRepository(session),
        )

        verified = reconstruct_verified_recovery_proposal(
            token,
            codec=codec,
            service=service,
            student_id=student_id,
            source_revision_id=source_revision_id,
            clock=clock,
            require_confirmation_window=True,
        )

        prepared = prepare_recovery_acceptance(
            evidence=verified.evidence,
            proposal=verified.proposal,
        )

        # Final time validation before changing academic data.
        accepted_at = recheck_verified_recovery_time(
            verified,
            token=token,
            codec=codec,
            clock=clock,
        )

        # Apply absolute values, never repeat a subtraction.
        # All tasks were ownership-validated by reconstruction.
        for effort in prepared.effort_updates:
            record = session.get(
                AcademicTaskRecord,
                effort.task_id,
            )

            if (
                record is None
                or record.student_id != student_id
                or record.remaining_effort_minutes
                    != effort.expected_remaining_minutes
            ):
                raise ValueError(
                    "Academic effort changed before acceptance."
                )

            record.remaining_effort_minutes = (
                effort.remaining_minutes
            )

        session.flush()

        snapshot = prepared.result_snapshot

        # The immutable accepted revision acts as the durable
        # receipt. No separate receipt table is required.
        snapshot["recovery_acceptance"]["receipt"] = {
            "token_sha256": token_digest,
            "accepted_at": accepted_at.isoformat(),
        }

        plans = SqlAlchemyStudyPlanRepository(session)

        plans.save_for_student(
            student_id,
            prepared.result.allocation.plan,
            result_snapshot=snapshot,
        )

        accepted = revisions.get_latest_for_plan(
            student_id,
            source.plan.id,
        )

        if (
            accepted is None
            or accepted.revision_number
                != source.revision_number + 1
            or accepted.plan
                != prepared.result.allocation.plan
            or accepted.result_snapshot != snapshot
        ):
            raise RuntimeError(
                "Accepted revision verification failed."
            )

        # The outer transaction commits only when every step
        # succeeds, including accepted revision read-back.
        return accepted
