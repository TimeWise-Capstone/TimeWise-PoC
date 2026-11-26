"""Verify canonical FA2 evidence fingerprints without database access."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
import hashlib
import json
import re
from uuid import UUID

import pytest

from app.application.planning import recovery_fingerprint
from app.application.planning.recovery_evidence import (
    RecoveryGenerationEvidence,
)
from app.application.planning.recovery_fingerprint import (
    canonical_recovery_evidence_bytes,
    fingerprint_recovery_evidence,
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


UTC = timezone.utc
OFFSET = timezone(timedelta(hours=-5))


def uid(value):
    return UUID(int=value)


def at(hour):
    return datetime(
        2026, 11, 24, hour, tzinfo=UTC
    )


@pytest.fixture
def evidence():
    student = uid(1)
    plan_id = uid(2)

    first = AcademicTask(
        id=uid(10),
        course_id=uid(20),
        title="Research assignment",
        due_at=at(22),
        weight_percent=Decimal("25.00"),
        estimated_effort_minutes=120,
        remaining_effort_minutes=120,
        difficulty=3,
        source_assessment_id=None,
    )

    second = AcademicTask(
        id=uid(11),
        course_id=uid(21),
        title="Architecture review",
        due_at=at(23),
        weight_percent=Decimal("30.000"),
        estimated_effort_minutes=120,
        remaining_effort_minutes=120,
        difficulty=4,
        source_assessment_id=uid(30),
    )

    blocks = (
        StudyBlock(
            id=uid(40),
            student_id=student,
            task_id=first.id,
            interval=TimeInterval(at(8), at(9)),
        ),
        StudyBlock(
            id=uid(41),
            student_id=student,
            task_id=second.id,
            interval=TimeInterval(at(9), at(10)),
        ),
    )

    plan = StudyPlan(
        id=plan_id,
        student_id=student,
        blocks=blocks,
    )

    generation = RecoveryGenerationEvidence(
        evaluated_at=at(7),
        allocations=(
            TaskAllocation(first.id, 60, 60),
            TaskAllocation(second.id, 60, 60),
        ),
    )

    windows = (
        AvailabilityWindow(
            id=uid(50),
            student_id=student,
            interval=TimeInterval(at(12), at(15)),
        ),
        AvailabilityWindow(
            id=uid(51),
            student_id=student,
            interval=TimeInterval(at(16), at(20)),
        ),
    )

    commitments = (
        Commitment(
            id=uid(60),
            student_id=student,
            title="Lecture",
            interval=TimeInterval(at(14), at(15)),
            confirmed=True,
        ),
        Commitment(
            id=uid(61),
            student_id=student,
            title="Optional meeting",
            interval=TimeInterval(at(18), at(19)),
            confirmed=False,
        ),
    )

    reports = (
        StudySessionReport(
            student_id=student,
            plan_id=plan_id,
            block_id=blocks[0].id,
            outcome=(
                StudySessionOutcome.PARTIALLY_COMPLETED
            ),
            planned_minutes=60,
            completed_minutes=25,
            reported_at=at(10),
        ),
        StudySessionReport(
            student_id=student,
            plan_id=plan_id,
            block_id=blocks[1].id,
            outcome=StudySessionOutcome.MISSED,
            planned_minutes=60,
            completed_minutes=0,
            reported_at=at(11),
        ),
    )

    return CollectedRecoveryEvidence(
        student_id=student,
        current_plan_id=plan_id,
        source_revision_id=uid(3),
        source_revision_number=2,
        source_plan=plan,
        generation=generation,
        current_inputs=SchedulingSnapshot(
            tasks=(first, second),
            availability=windows,
            commitments=commitments,
        ),
        reports=reports,
        evaluated_at=at(12),
        max_block_minutes=60,
    )


def change_at_path(value, path, replacement):
    """Create a changed frozen record without mutating the original."""

    if not path:
        return replacement

    name, *remaining = path

    if isinstance(value, tuple):
        items = list(value)
        index = int(name)

        items[index] = change_at_path(
            items[index],
            remaining,
            replacement,
        )

        return tuple(items)

    updated = change_at_path(
        getattr(value, name),
        remaining,
        replacement,
    )

    return replace(value, **{name: updated})


def test_fingerprint_is_deterministic_sha256(evidence):
    canonical = canonical_recovery_evidence_bytes(
        evidence
    )

    digest = fingerprint_recovery_evidence(evidence)

    assert re.fullmatch(r"[0-9a-f]{64}", digest)

    assert digest == hashlib.sha256(
        canonical
    ).hexdigest()

    assert digest == fingerprint_recovery_evidence(
        evidence
    )

    assert digest == fingerprint_recovery_evidence(
        replace(evidence)
    )


def test_canonical_document_has_explicit_versions_and_fields(
    evidence,
):
    canonical = canonical_recovery_evidence_bytes(
        evidence
    )

    document = json.loads(canonical)

    assert document["purpose"] == (
        "timewise.fa2.recovery.evidence"
    )

    assert document["schema_version"] == 2
    assert document["recovery_policy_version"] == 2

    body = document["evidence"]

    assert set(body) == {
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
    }

    assert body["student_id"] == str(uid(1))

    task = body["current_inputs"]["tasks"][0]

    assert set(task) == {
        "id",
        "course_id",
        "title",
        "due_at",
        "weight_percent",
        "estimated_effort_minutes",
        "remaining_effort_minutes",
        "difficulty",
        "source_assessment_id",
    }

    assert task["weight_percent"] == "25"
    assert task["source_assessment_id"] is None

    assert body["evaluated_at"] == (
        "2026-11-24T12:00:00.000000+00:00"
    )

    assert body["reports"][0]["outcome"] == (
        "partially_completed"
    )

    assert body["current_inputs"]["commitments"][0][
        "confirmed"
    ] is True

    assert canonical == json.dumps(
        document,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def test_collection_order_does_not_change_fingerprint(
    evidence,
):
    inputs = evidence.current_inputs

    reordered = replace(
        evidence,
        current_inputs=replace(
            inputs,
            tasks=tuple(reversed(inputs.tasks)),
            availability=tuple(
                reversed(inputs.availability)
            ),
            commitments=tuple(
                reversed(inputs.commitments)
            ),
        ),
        generation=replace(
            evidence.generation,
            allocations=tuple(
                reversed(evidence.generation.allocations)
            ),
        ),
        source_plan=replace(
            evidence.source_plan,
            blocks=tuple(
                reversed(evidence.source_plan.blocks)
            ),
        ),
        reports=tuple(reversed(evidence.reports)),
    )

    assert canonical_recovery_evidence_bytes(
        evidence
    ) == canonical_recovery_evidence_bytes(
        reordered
    )


def test_timezone_offsets_preserve_equivalent_instants(
    evidence,
):
    original = fingerprint_recovery_evidence(
        evidence
    )

    changed = replace(
        evidence,
        evaluated_at=evidence.evaluated_at.astimezone(
            OFFSET
        ),
    )

    changed = change_at_path(
        changed,
        ["generation", "evaluated_at"],
        evidence.generation.evaluated_at.astimezone(
            OFFSET
        ),
    )

    changed = change_at_path(
        changed,
        ["current_inputs", "tasks", "0", "due_at"],
        at(22).astimezone(OFFSET),
    )

    changed = change_at_path(
        changed,
        [
            "source_plan",
            "blocks",
            "0",
            "interval",
            "start_at",
        ],
        at(8).astimezone(OFFSET),
    )

    changed = change_at_path(
        changed,
        ["reports", "0", "reported_at"],
        at(10).astimezone(OFFSET),
    )

    assert fingerprint_recovery_evidence(
        changed
    ) == original


def test_equivalent_decimal_formats_have_same_fingerprint(
    evidence,
):
    changed = change_at_path(
        evidence,
        ["current_inputs", "tasks", "0", "weight_percent"],
        Decimal("25.000000000"),
    )

    assert fingerprint_recovery_evidence(
        changed
    ) == fingerprint_recovery_evidence(
        evidence
    )


def test_decimal_precision_is_not_rounded_by_context(
    evidence,
):
    exact = Decimal(
        "25.123456789012345678901234567890"
    )

    changed = change_at_path(
        evidence,
        ["current_inputs", "tasks", "0", "weight_percent"],
        exact,
    )

    expected = fingerprint_recovery_evidence(
        changed
    )

    with localcontext() as context:
        context.prec = 3

        actual = fingerprint_recovery_evidence(
            changed
        )

        document = json.loads(
            canonical_recovery_evidence_bytes(
                changed
            )
        )

    assert actual == expected

    assert document["evidence"]["current_inputs"][
        "tasks"
    ][0]["weight_percent"] == (
        "25.12345678901234567890123456789"
    )


def test_signed_decimal_zero_is_canonical(evidence):
    path = [
        "current_inputs",
        "tasks",
        "0",
        "weight_percent",
    ]

    positive = change_at_path(
        evidence,
        path,
        Decimal("0.000"),
    )

    negative = change_at_path(
        evidence,
        path,
        Decimal("-0.000"),
    )

    assert fingerprint_recovery_evidence(
        positive
    ) == fingerprint_recovery_evidence(
        negative
    )


@pytest.mark.parametrize(
    "path,value",
    [
        ("student_id", uid(99)),
        ("current_plan_id", uid(99)),
        ("source_revision_id", uid(99)),
        ("source_revision_number", 3),
        ("evaluated_at", at(13)),
        ("max_block_minutes", 30),
        ("generation.evaluated_at", at(6)),
        (
            "generation.allocations.0.allocated_minutes",
            59,
        ),
        (
            "generation.allocations.0.unallocated_minutes",
            61,
        ),
        ("source_plan.blocks.0.id", uid(99)),
        (
            "source_plan.blocks.0.interval.start_at",
            at(7),
        ),
        (
            "current_inputs.tasks.0.id",
            uid(99),
        ),
        (
            "current_inputs.tasks.0.course_id",
            uid(99),
        ),
        (
            "current_inputs.tasks.0.title",
            "Updated research assignment",
        ),
        (
            "current_inputs.tasks.0.due_at",
            at(21),
        ),
        (
            "current_inputs.tasks.0.weight_percent",
            Decimal("25.01"),
        ),
        (
            "current_inputs.tasks.0.estimated_effort_minutes",
            121,
        ),
        (
            "current_inputs.tasks.0.remaining_effort_minutes",
            119,
        ),
        (
            "current_inputs.tasks.0.difficulty",
            5,
        ),
        (
            "current_inputs.tasks.0.source_assessment_id",
            uid(99),
        ),
        (
            "current_inputs.availability.0.interval.end_at",
            at(14),
        ),
        (
            "current_inputs.commitments.0.confirmed",
            False,
        ),
        (
            "current_inputs.commitments.0.interval.start_at",
            at(13),
        ),
        (
            "reports.0.completed_minutes",
            26,
        ),
        (
            "reports.0.reported_at",
            at(11),
        ),
    ],
)
def test_material_evidence_changes_change_fingerprint(
    evidence, path, value
):
    # These are isolated field-sensitivity probes. Some changes
    # intentionally break cross-record consistency. Eligibility
    # validation remains the orchestration service's responsibility.
    original = fingerprint_recovery_evidence(
        evidence
    )

    modified = change_at_path(
        evidence,
        path.split("."),
        value,
    )

    assert fingerprint_recovery_evidence(
        modified
    ) != original

    assert fingerprint_recovery_evidence(
        evidence
    ) == original


@pytest.mark.parametrize(
    "collection_path",
    [
        "current_inputs.tasks",
        "current_inputs.availability",
        "current_inputs.commitments",
        "generation.allocations",
        "reports",
    ],
)
def test_duplicate_collection_identities_are_rejected(
    evidence, collection_path
):
    path = collection_path.split(".")

    items = evidence

    for name in path:
        items = getattr(items, name)

    duplicate = change_at_path(
        evidence,
        path,
        (*items, items[0]),
    )

    with pytest.raises(
        ValueError,
        match="Duplicate identity",
    ):
        fingerprint_recovery_evidence(
            duplicate
        )


@pytest.mark.parametrize(
    "collection_path",
    [
        "current_inputs.tasks",
        "current_inputs.availability",
        "current_inputs.commitments",
        "reports",
    ],
)
def test_collection_membership_changes_fingerprint(
    evidence, collection_path
):
    path = collection_path.split(".")

    items = evidence

    for name in path:
        items = getattr(items, name)

    modified = change_at_path(
        evidence,
        path,
        items[1:],
    )

    assert fingerprint_recovery_evidence(
        modified
    ) != fingerprint_recovery_evidence(
        evidence
    )


def test_naive_datetime_is_rejected(evidence):
    invalid = replace(
        evidence,
        evaluated_at=datetime(2026, 11, 24, 12),
    )

    with pytest.raises(
        ValueError,
        match="timezone-aware",
    ):
        fingerprint_recovery_evidence(invalid)


def test_float_is_not_silently_coerced(evidence):
    invalid = replace(
        evidence,
        max_block_minutes=60.0,
    )

    with pytest.raises(
        TypeError,
        match="Unsupported recovery evidence type",
    ):
        fingerprint_recovery_evidence(invalid)


def test_arbitrary_mapping_is_not_evidence():
    with pytest.raises(
        TypeError,
        match="CollectedRecoveryEvidence",
    ):
        fingerprint_recovery_evidence({})


def test_schema_version_participates_in_fingerprint(
    evidence, monkeypatch
):
    original = fingerprint_recovery_evidence(
        evidence
    )

    monkeypatch.setattr(
        recovery_fingerprint,
        "EVIDENCE_FINGERPRINT_SCHEMA_VERSION",
        3,
    )

    assert fingerprint_recovery_evidence(
        evidence
    ) != original


def test_recovery_policy_version_participates_in_fingerprint(
    evidence, monkeypatch
):
    original = fingerprint_recovery_evidence(
        evidence
    )

    monkeypatch.setattr(
        recovery_fingerprint,
        "RECOVERY_POLICY_VERSION",
        3,
    )

    assert fingerprint_recovery_evidence(
        evidence
    ) != original


def test_added_domain_field_fails_closed(
    evidence, monkeypatch
):
    original_fields = recovery_fingerprint._RECORD_FIELDS[
        AcademicTask
    ]

    monkeypatch.setitem(
        recovery_fingerprint._RECORD_FIELDS,
        AcademicTask,
        original_fields[:-1],
    )

    with pytest.raises(
        ValueError,
        match="Unversioned fingerprint schema change",
    ):
        fingerprint_recovery_evidence(evidence)
