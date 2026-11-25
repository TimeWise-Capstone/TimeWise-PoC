"""Bind a server-computed recovery preview to an authenticated token.

This service performs no persistence and has no database access.
The caller must obtain the preview under the shared student lock.

The caller supplies trusted server time, authenticated student
identity, and the requested historical revision identity.

Token issuance is not recovery acceptance.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from app.application.planning.recovery_fingerprint import (
    fingerprint_recovery_evidence,
)
from app.application.planning.recovery_orchestration import (
    CollectedRecoveryEvidence,
    RecoveryPreview,
)
from app.application.planning.recovery_proposal_fingerprint import (
    fingerprint_recovery_proposal,
)
from app.application.planning.recovery_proposal_token import (
    RecoveryProposalBinding,
    RecoveryProposalTokenCodec,
)
from app.application.planning.recovery_workflow import (
    RecoveryProposal,
    RecoveryProposalStatus,
)


class RecoveryTokenIssuanceError(ValueError):
    """An internally inconsistent preview cannot be signed."""


def issue_recovery_preview_token(
    preview: RecoveryPreview,
    *,
    codec: RecoveryProposalTokenCodec | None,
    student_id: UUID,
    source_revision_id: UUID,
    now: datetime,
) -> str | None:
    """Sign a coherent, eligible recovery preview.

    A disabled codec, review-required preview, future evaluation,
    or elapsed proposed block produces no acceptance token.

    Internal identity inconsistencies fail closed rather than
    allowing an unrelated proposal or evidence object to be signed.

    Acceptance must independently revalidate the evidence, proposal,
    current revision, time constraints, and progress lineage.
    """

    if type(preview) is not RecoveryPreview:
        raise RecoveryTokenIssuanceError(
            "Expected a server-computed recovery preview."
        )

    if codec is None:
        return None

    if preview.status is RecoveryProposalStatus.NEEDS_REVIEW:
        return None

    if (
        not isinstance(now, datetime)
        or now.tzinfo is None
        or now.utcoffset() is None
    ):
        raise RecoveryTokenIssuanceError(
            "Timezone-aware server time is required."
        )

    trusted_now = now.astimezone(timezone.utc)

    evidence = preview.evidence
    proposal = preview.proposal

    if (
        type(evidence) is not CollectedRecoveryEvidence
        or type(proposal) is not RecoveryProposal
        or proposal.allocation is None
    ):
        raise RecoveryTokenIssuanceError(
            "Complete recovery evidence and allocation are required."
        )

    if (
        not isinstance(student_id, UUID)
        or not isinstance(source_revision_id, UUID)
        or preview.status not in (
            RecoveryProposalStatus.READY,
            RecoveryProposalStatus.PARTIAL,
        )
        or not preview.can_propose_blocks
        or preview.review_reasons
        or proposal.review_reasons
        or preview.source_revision_id != source_revision_id
        or evidence.source_revision_id != source_revision_id
        or evidence.student_id != student_id
        or evidence.source_plan.student_id != student_id
        or evidence.source_revision_number
            != preview.source_revision_number
        or evidence.current_plan_id != preview.source_plan_id
        or evidence.source_plan.id != preview.source_plan_id
        or proposal.source_plan_id != preview.source_plan_id
        or proposal.status is not preview.status
        or proposal.evaluated_at != evidence.evaluated_at
        or proposal.allocation.plan.id != proposal.proposal_id
        or proposal.allocation.plan.student_id != student_id
    ):
        raise RecoveryTokenIssuanceError(
            "Recovery preview binding is inconsistent."
        )

    # A client-selected future evaluation may remain useful for
    # exploration, but must not authorize an acceptance token.
    if evidence.evaluated_at > trusted_now:
        return None

    # Do not sign a proposal containing a new session whose start
    # time has already arrived. Future acceptance must check again.
    if any(
        block.interval.start_at <= trusted_now
        for block in proposal.proposed_blocks
    ):
        return None

    binding = RecoveryProposalBinding(
        student_id=student_id,
        plan_id=preview.source_plan_id,
        source_revision_id=source_revision_id,
        source_revision_number=preview.source_revision_number,
        proposal_id=proposal.proposal_id,
        evidence_fingerprint=fingerprint_recovery_evidence(
            evidence
        ),
        proposal_fingerprint=fingerprint_recovery_proposal(
            proposal
        ),
        evaluated_at=evidence.evaluated_at,
        max_block_minutes=evidence.max_block_minutes,
        status=proposal.status.value,
    )

    return codec.issue(
        binding,
        now=trusted_now,
    )
