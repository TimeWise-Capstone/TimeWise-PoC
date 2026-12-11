"""Versioned canonical fingerprints for FA2 recovery evidence.

Fingerprinting is deterministic serialization followed by SHA-256.

A fingerprint is not authentication, authorization, or proof of
freshness. Future acceptance must independently reconstruct evidence
under the shared student lock and verify a server-authenticated token.

The canonical schema is explicit so domain-model changes cannot
silently introduce omitted or unversioned fingerprint fields.
"""

from __future__ import annotations

from dataclasses import fields
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from uuid import UUID

from app.application.planning.recovery_evidence import (
    RecoveryGenerationEvidence,
)
from app.application.planning.recovery_orchestration import (
    CollectedRecoveryEvidence,
)
from app.application.ports.scheduling_inputs_repository import (
    SchedulingSnapshot,
)
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.commitment import Commitment
from app.domain.planning.study_allocator import TaskAllocation
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.study_session_report import (
    StudySessionOutcome,
    StudySessionReport,
)
from app.domain.planning.time_interval import TimeInterval


EVIDENCE_FINGERPRINT_SCHEMA_VERSION = 2

# Bump the relevant version whenever canonicalization or material
# recovery-policy semantics change incompatibly.
RECOVERY_POLICY_VERSION = 2

EVIDENCE_FINGERPRINT_PURPOSE = "timewise.fa2.recovery.evidence"


# Explicit field coverage for every supported record.
#
# Future domain changes must deliberately update this schema rather
# than silently excluding newly introduced fields.

_RECORD_FIELDS = {
    CollectedRecoveryEvidence: (
        "student_id",
        "current_plan_id",
        "source_revision_id",
        "source_revision_number",
        "source_plan",
        "generation",
        "current_inputs",
        "reports",
        "evaluated_at",
        "max_block_minutes",
        "scheduling_not_before",
    ),
    RecoveryGenerationEvidence: (
        "evaluated_at",
        "allocations",
    ),
    SchedulingSnapshot: (
        "tasks",
        "availability",
        "commitments",
    ),
    AcademicTask: (
        "id",
        "course_id",
        "title",
        "due_at",
        "weight_percent",
        "estimated_effort_minutes",
        "remaining_effort_minutes",
        "difficulty",
        "source_assessment_id",
    ),
    AvailabilityWindow: (
        "id",
        "student_id",
        "interval",
    ),
    Commitment: (
        "id",
        "student_id",
        "title",
        "interval",
        "confirmed",
    ),
    StudyPlan: (
        "id",
        "student_id",
        "blocks",
    ),
    StudyBlock: (
        "id",
        "student_id",
        "task_id",
        "interval",
    ),
    TimeInterval: (
        "start_at",
        "end_at",
    ),
    TaskAllocation: (
        "task_id",
        "allocated_minutes",
        "unallocated_minutes",
    ),
    StudySessionReport: (
        "student_id",
        "plan_id",
        "block_id",
        "outcome",
        "planned_minutes",
        "completed_minutes",
        "reported_at",
    ),
}


# Only explicitly identified unordered evidence collections may
# be sorted. Their identities must be unique.
_COLLECTION_KEYS = {
    (CollectedRecoveryEvidence, "reports"): (
        StudySessionReport,
        "block_id",
    ),
    (RecoveryGenerationEvidence, "allocations"): (
        TaskAllocation,
        "task_id",
    ),
    (SchedulingSnapshot, "tasks"): (
        AcademicTask,
        "id",
    ),
    (SchedulingSnapshot, "availability"): (
        AvailabilityWindow,
        "id",
    ),
    (SchedulingSnapshot, "commitments"): (
        Commitment,
        "id",
    ),
    (StudyPlan, "blocks"): (
        StudyBlock,
        "id",
    ),
}


def _canonical_datetime(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(
            "Fingerprint timestamps must be timezone-aware."
        )

    return value.astimezone(timezone.utc).isoformat(
        timespec="microseconds"
    )


def _canonical_decimal(value: Decimal) -> str:
    if not value.is_finite():
        raise ValueError(
            "Fingerprint decimal values must be finite."
        )

    if value.is_zero():
        return "0"

    # Avoid Decimal.normalize(): it can round according to the
    # active decimal context. Formatting preserves exact digits.
    rendered = format(value, "f")

    if "." in rendered:
        rendered = rendered.rstrip("0").rstrip(".")

    return rendered


def _canonical_collection(
    value,
    expected_type,
    identity_field,
):
    if type(value) is not tuple:
        raise TypeError(
            "Collected recovery evidence must use tuples."
        )

    identities = []

    for item in value:
        if type(item) is not expected_type:
            raise TypeError(
                "Unexpected recovery evidence collection entry."
            )

        identity = getattr(item, identity_field)

        if not isinstance(identity, UUID):
            raise TypeError(
                "Recovery evidence collection identities must be UUIDs."
            )

        identities.append(identity)

    if len(identities) != len(set(identities)):
        raise ValueError(
            "Duplicate identity in recovery evidence collection."
        )

    ordered = sorted(
        value,
        key=lambda item: getattr(
            item, identity_field
        ).int,
    )

    return [
        _canonical_value(item)
        for item in ordered
    ]


def _canonical_record(value):
    record_type = type(value)
    expected_fields = _RECORD_FIELDS[record_type]

    actual_fields = {
        field.name for field in fields(value)
    }

    if actual_fields != set(expected_fields):
        raise ValueError(
            f"Unversioned fingerprint schema change: "
            f"{record_type.__name__}"
        )

    result = {}

    for name in expected_fields:
        field_value = getattr(value, name)

        collection = _COLLECTION_KEYS.get(
            (record_type, name)
        )

        if collection is None:
            result[name] = _canonical_value(
                field_value
            )
        else:
            expected_type, identity_field = collection

            result[name] = _canonical_collection(
                field_value,
                expected_type,
                identity_field,
            )

    return result


def _canonical_value(value):
    if value is None:
        return None

    if isinstance(value, StudySessionOutcome):
        return value.value

    if type(value) in (bool, int, str):
        return value

    if isinstance(value, UUID):
        return str(value)

    if isinstance(value, datetime):
        return _canonical_datetime(value)

    if isinstance(value, Decimal):
        return _canonical_decimal(value)

    if type(value) in _RECORD_FIELDS:
        return _canonical_record(value)

    # Unsupported types, including floats and arbitrary mappings,
    # must not be silently coerced into a fingerprint.
    raise TypeError(
        f"Unsupported recovery evidence type: "
        f"{type(value).__name__}"
    )


def canonical_recovery_evidence_bytes(
    evidence: CollectedRecoveryEvidence,
) -> bytes:
    """Serialize already collected evidence into versioned UTF-8 JSON.

    This does not re-query repositories or revalidate domain
    eligibility. The caller owns those responsibilities.

    The representation contains student-specific information and
    must not be logged or returned directly to clients.
    """

    if type(evidence) is not CollectedRecoveryEvidence:
        raise TypeError(
            "Expected CollectedRecoveryEvidence."
        )

    document = {
        "purpose": EVIDENCE_FINGERPRINT_PURPOSE,
        "schema_version": (
            EVIDENCE_FINGERPRINT_SCHEMA_VERSION
        ),
        "recovery_policy_version": (
            RECOVERY_POLICY_VERSION
        ),
        "evidence": _canonical_record(evidence),
    }

    return json.dumps(
        document,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def fingerprint_recovery_evidence(
    evidence: CollectedRecoveryEvidence,
) -> str:
    """Return the lowercase SHA-256 digest of canonical evidence."""

    canonical = canonical_recovery_evidence_bytes(
        evidence
    )

    return sha256(canonical).hexdigest()
