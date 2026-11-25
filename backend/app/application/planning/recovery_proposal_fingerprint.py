"""Versioned canonical fingerprints of computed FA2 recovery proposals.

Proposal identity and output ordering are significant. Reconstruction
must reuse the original proposal UUID.

Fingerprinting is not authentication, authorization, or persistence.
"""

from __future__ import annotations

from dataclasses import fields
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
from uuid import UUID

from app.application.planning import recovery_fingerprint
from app.application.planning.recovery_workflow import (
    RecoveryProposal,
    RecoveryProposalStatus,
)
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.priority import (
    FactorContribution,
    PriorityContext,
    PriorityExplanation,
    PriorityFactor,
)
from app.domain.planning.recovery_effort import (
    RecoveryEffortResult,
    TaskRecoveryBalance,
)
from app.domain.planning.recovery_triage import RecoveryTriage
from app.domain.planning.study_allocator import (
    AllocationResult,
    TaskAllocation,
)
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.study_session_report import (
    StudySessionOutcome,
    StudySessionReport,
)
from app.domain.planning.task_ranking import RankedTask
from app.domain.planning.time_interval import TimeInterval


PROPOSAL_FINGERPRINT_SCHEMA_VERSION = 1
PROPOSAL_FINGERPRINT_PURPOSE = "timewise.fa2.recovery.proposal"


_RECORD_FIELDS = {
    RecoveryProposal: (
        "proposal_id",
        "source_plan_id",
        "evaluated_at",
        "status",
        "reconciliation",
        "protected_blocks",
        "ranked_tasks",
        "allocation",
        "review_reasons",
    ),
    RecoveryEffortResult: (
        "triage",
        "tasks",
    ),
    TaskRecoveryBalance: (
        "task_id",
        "generated_remaining_minutes",
        "stored_remaining_minutes",
        "reported_completed_minutes",
        "reserved_minutes",
        "effective_remaining_minutes",
        "unreserved_minutes",
        "progress_write_required",
        "review_reason",
    ),
    RecoveryTriage: (
        "completed_reports",
        "partial_reports",
        "missed_reports",
        "unreported_past_blocks",
        "active_blocks",
        "future_blocks",
    ),
    AllocationResult: (
        "plan",
        "task_allocations",
    ),
    RankedTask: (
        "rank",
        "task",
        "explanation",
        "capacity_shortfall_minutes",
    ),
    PriorityExplanation: (
        "task_id",
        "context",
        "contributions",
    ),
    PriorityContext: (
        "evaluated_at",
        "available_minutes_before_deadline",
    ),
    FactorContribution: (
        "factor",
        "points",
        "reason",
    ),
}


# total_score is intentionally not serialized as a stored field.
# Its value is derived from the exact factor contribution points,
# which are included in the canonical representation.

for record_type in (
    AcademicTask,
    StudyPlan,
    StudyBlock,
    TimeInterval,
    TaskAllocation,
    StudySessionReport,
):
    _RECORD_FIELDS[record_type] = (
        recovery_fingerprint._RECORD_FIELDS[record_type]
    )


_SUPPORTED_ENUMS = (
    RecoveryProposalStatus,
    StudySessionOutcome,
    PriorityFactor,
)


def _canonical_record(value):
    record_type = type(value)
    expected = _RECORD_FIELDS[record_type]

    actual = {
        field.name
        for field in fields(value)
    }

    if actual != set(expected):
        raise ValueError(
            f"Unversioned proposal fingerprint schema change: "
            f"{record_type.__name__}"
        )

    return {
        name: _canonical_value(getattr(value, name))
        for name in expected
    }


def _canonical_value(value):
    if value is None:
        return None

    if type(value) in _SUPPORTED_ENUMS:
        return value.value

    if type(value) in (bool, int, str):
        return value

    if isinstance(value, UUID):
        return str(value)

    if isinstance(value, datetime):
        return recovery_fingerprint._canonical_datetime(value)

    if isinstance(value, Decimal):
        return recovery_fingerprint._canonical_decimal(value)

    if type(value) is tuple:
        # Proposal output collections are ordered.
        # Preserve ranks, explanations and allocation ordering.
        return [
            _canonical_value(item)
            for item in value
        ]

    if type(value) in _RECORD_FIELDS:
        return _canonical_record(value)

    raise TypeError(
        f"Unsupported recovery proposal type: "
        f"{type(value).__name__}"
    )


def canonical_recovery_proposal_bytes(
    proposal: RecoveryProposal,
) -> bytes:
    """Return the complete versioned proposal representation.

    This representation contains student-specific information.
    It must not be logged or exposed directly to clients.

    Serialization does not independently validate acceptance
    eligibility, database freshness, or trusted server time.
    """

    if type(proposal) is not RecoveryProposal:
        raise TypeError("Expected RecoveryProposal.")

    document = {
        "purpose": PROPOSAL_FINGERPRINT_PURPOSE,
        "schema_version": PROPOSAL_FINGERPRINT_SCHEMA_VERSION,
        "recovery_policy_version": (
            recovery_fingerprint.RECOVERY_POLICY_VERSION
        ),
        "proposal": _canonical_record(proposal),
    }

    return json.dumps(
        document,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def fingerprint_recovery_proposal(
    proposal: RecoveryProposal,
) -> str:
    """Return the SHA-256 digest of the computed proposal."""

    return sha256(
        canonical_recovery_proposal_bytes(proposal)
    ).hexdigest()
