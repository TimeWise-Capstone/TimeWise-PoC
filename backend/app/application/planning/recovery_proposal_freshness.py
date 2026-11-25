"""Reconstruct and revalidate authenticated FA2 recovery proposals.

This application service performs no persistence.

The caller must acquire the shared student lock before verification
and retain the same transaction through any future acceptance writes.

A successful result is not durable acceptance, a receipt, or permission
to reuse the result after releasing that consistency boundary.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from hmac import compare_digest
from uuid import UUID

from app.application.planning.recovery_fingerprint import (
    fingerprint_recovery_evidence,
)
from app.application.planning.recovery_orchestration import (
    CollectedRecoveryEvidence,
    ReadOnlyRecoveryOrchestrationService,
    RecoveryPreview,
)
from app.application.planning.recovery_proposal_fingerprint import (
    fingerprint_recovery_proposal,
)
from app.application.planning.recovery_proposal_token import (
    RecoveryProposalTokenClaims,
    RecoveryProposalTokenCodec,
)
from app.application.planning.recovery_workflow import (
    RecoveryProposal,
    RecoveryProposalStatus,
)
from app.domain.planning.recovery_triage import (
    triage_study_plan,
)


class RecoveryProposalFreshnessError(ValueError):
    """An authenticated proposal can no longer be safely reused."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(
            "Recovery proposal is stale or no longer eligible."
        )


@dataclass(frozen=True, slots=True)
class VerifiedRecoveryProposal:
    """Non-persisted result valid within the caller's transaction."""

    claims: RecoveryProposalTokenClaims
    evidence: CollectedRecoveryEvidence
    proposal: RecoveryProposal
    verified_at: datetime


def _server_time(clock: Callable[[], datetime]) -> datetime:
    value = clock()

    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        raise ValueError(
            "Timezone-aware trusted server time is required."
        )

    return value.astimezone(timezone.utc)


def _validate_temporal_freshness(
    *,
    evidence: CollectedRecoveryEvidence,
    proposal: RecoveryProposal,
    now: datetime,
) -> None:
    """Revalidate time independently of the signed evaluation instant."""

    if now < evidence.evaluated_at:
        raise RecoveryProposalFreshnessError(
            "evaluation_time_is_in_future"
        )

    # The original classification must still be applicable.
    # An unreported session that has now ended cannot be silently
    # treated as a future or active protected session.
    current_triage = triage_study_plan(
        plan=evidence.source_plan,
        reports=evidence.reports,
        evaluated_at=now,
    )

    if current_triage != proposal.reconciliation.triage:
        raise RecoveryProposalFreshnessError(
            "session_classification_changed"
        )

    if evidence.scheduling_not_before is not None and any(
        block.interval.start_at < evidence.scheduling_not_before
        for block in proposal.proposed_blocks
    ):
        raise RecoveryProposalFreshnessError(
            "proposed_session_precedes_confirmation_floor"
        )

    if any(
        block.interval.start_at <= now
        for block in proposal.proposed_blocks
    ):
        raise RecoveryProposalFreshnessError(
            "proposed_session_has_started"
        )

    # Conservatively reject crossed deadlines for outstanding
    # academic tasks, including tasks with unallocated work.
    if any(
        task.remaining_effort_minutes > 0
        and evidence.evaluated_at < task.due_at <= now
        for task in evidence.current_inputs.tasks
    ):
        raise RecoveryProposalFreshnessError(
            "academic_deadline_crossed"
        )


def reconstruct_verified_recovery_proposal(
    token: str,
    *,
    codec: RecoveryProposalTokenCodec,
    service: ReadOnlyRecoveryOrchestrationService,
    student_id: UUID,
    source_revision_id: UUID,
    clock: Callable[[], datetime],
    require_confirmation_window: bool = False,
) -> VerifiedRecoveryProposal:
    """Authenticate, reconstruct, and compare a proposal without writing.

    The clock must be server-controlled, never supplied by a client.
    Reconstruct from signed settings, not replacement client inputs.

    Token authentication occurs before repository reads. The token
    validity interval is checked again after reconstruction.

    This operation does not implement expired-receipt retries,
    progress lineage, no-op acceptance rules, or persistence.
    """

    started_at = _server_time(clock)

    claims = codec.verify(
        token,
        student_id=student_id,
        source_revision_id=source_revision_id,
        now=started_at,
    )

    binding = claims.binding

    if (
        require_confirmation_window
        and binding.scheduling_not_before is None
    ):
        raise RecoveryProposalFreshnessError(
            "confirmation_window_required"
        )

    # The existing orchestration service independently reloads
    # student-owned, current, revision-scoped recovery evidence.
    try:
        preview = service.preview_for_student(
            student_id=student_id,
            revision_id=source_revision_id,
            proposal_id=binding.proposal_id,
            evaluated_at=binding.evaluated_at,
            max_block_minutes=binding.max_block_minutes,
            scheduling_not_before=binding.scheduling_not_before,
        )
    except ValueError:
        # Changed or inconsistent domain evidence must not be
        # treated as an authorized reconstruction.
        raise RecoveryProposalFreshnessError(
            "reconstruction_evidence_invalid"
        ) from None

    if preview is None:
        raise RecoveryProposalFreshnessError(
            "source_revision_unavailable"
        )

    if (
        type(preview) is not RecoveryPreview
        or not preview.can_propose_blocks
        or preview.status not in (
            RecoveryProposalStatus.READY,
            RecoveryProposalStatus.PARTIAL,
        )
        or preview.review_reasons
    ):
        raise RecoveryProposalFreshnessError(
            "source_revision_no_longer_eligible"
        )

    evidence = preview.evidence
    proposal = preview.proposal

    if (
        type(evidence) is not CollectedRecoveryEvidence
        or type(proposal) is not RecoveryProposal
        or proposal.allocation is None
        or proposal.review_reasons
    ):
        raise RecoveryProposalFreshnessError(
            "reconstructed_evidence_incomplete"
        )

    if (
        preview.source_plan_id != binding.plan_id
        or preview.source_revision_id != binding.source_revision_id
        or preview.source_revision_number != binding.source_revision_number
        or evidence.student_id != student_id
        or evidence.current_plan_id != binding.plan_id
        or evidence.source_plan.id != binding.plan_id
        or evidence.source_plan.student_id != student_id
        or evidence.source_revision_id != binding.source_revision_id
        or evidence.source_revision_number != binding.source_revision_number
        or evidence.evaluated_at != binding.evaluated_at
        or evidence.max_block_minutes != binding.max_block_minutes
        or evidence.scheduling_not_before != binding.scheduling_not_before
        or proposal.proposal_id != binding.proposal_id
        or proposal.source_plan_id != binding.plan_id
        or proposal.evaluated_at != binding.evaluated_at
        or proposal.status is not preview.status
        or proposal.allocation.plan.id != binding.proposal_id
        or proposal.allocation.plan.student_id != student_id
    ):
        raise RecoveryProposalFreshnessError(
            "reconstructed_binding_mismatch"
        )

    if not compare_digest(
        fingerprint_recovery_evidence(evidence),
        binding.evidence_fingerprint,
    ):
        raise RecoveryProposalFreshnessError(
            "evidence_fingerprint_changed"
        )

    if (
        proposal.status.value != binding.status
        or not compare_digest(
            fingerprint_recovery_proposal(proposal),
            binding.proposal_fingerprint,
        )
    ):
        raise RecoveryProposalFreshnessError(
            "proposal_fingerprint_changed"
        )

    # Recheck the clock after repository access and computation.
    verified_at = _server_time(clock)

    if verified_at < started_at:
        raise RecoveryProposalFreshnessError(
            "server_clock_moved_backwards"
        )

    codec.verify(
        token,
        student_id=student_id,
        source_revision_id=source_revision_id,
        now=verified_at,
    )

    _validate_temporal_freshness(
        evidence=evidence,
        proposal=proposal,
        now=verified_at,
    )

    return VerifiedRecoveryProposal(
        claims=claims,
        evidence=evidence,
        proposal=proposal,
        verified_at=verified_at,
    )


def recheck_verified_recovery_time(
    verified: VerifiedRecoveryProposal,
    *,
    token: str,
    codec: RecoveryProposalTokenCodec,
    clock: Callable[[], datetime],
) -> datetime:
    """Revalidate a reconstructed proposal just before persistence.

    The caller must still hold the original student lock.
    No database evidence may be replaced between verification
    and this check.
    """

    now = _server_time(clock)

    if now < verified.verified_at:
        raise RecoveryProposalFreshnessError(
            "server_clock_moved_backwards"
        )

    claims = codec.verify(
        token,
        student_id=verified.evidence.student_id,
        source_revision_id=(
            verified.evidence.source_revision_id
        ),
        now=now,
    )

    if claims != verified.claims:
        raise RecoveryProposalFreshnessError(
            "verified_claims_changed"
        )

    _validate_temporal_freshness(
        evidence=verified.evidence,
        proposal=verified.proposal,
        now=now,
    )

    return now
