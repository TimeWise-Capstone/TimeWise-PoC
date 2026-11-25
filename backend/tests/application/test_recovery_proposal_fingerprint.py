"""Verify complete computed FA2 recovery proposal fingerprints."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from app.application.planning.recovery_workflow import (
    RecoveryProposal,
    RecoveryProposalStatus,
    generate_recovery_proposal,
)
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.study_allocator import TaskAllocation
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.study_session_report import (
    StudySessionOutcome,
    StudySessionReport,
)
from app.domain.planning.time_interval import TimeInterval


UTC = timezone.utc


def uid(value):
    return UUID(int=value)


def at(hour):
    return datetime(2026, 11, 24, hour, tzinfo=UTC)


def make_scenario():
    student = uid(1)
    plan_id = uid(2)

    first = AcademicTask(
        id=uid(10),
        course_id=uid(20),
        title="Architecture review",
        due_at=at(22),
        weight_percent=Decimal("40.00"),
        estimated_effort_minutes=120,
        remaining_effort_minutes=120,
        difficulty=4,
    )

    second = AcademicTask(
        id=uid(11),
        course_id=uid(21),
        title="Research assignment",
        due_at=at(23),
        weight_percent=Decimal("25.00"),
        estimated_effort_minutes=120,
        remaining_effort_minutes=120,
        difficulty=3,
    )

    past = StudyBlock(
        id=uid(30),
        student_id=student,
        task_id=first.id,
        interval=TimeInterval(at(8), at(9)),
    )

    future = StudyBlock(
        id=uid(31),
        student_id=student,
        task_id=second.id,
        interval=TimeInterval(at(15), at(16)),
    )

    source = StudyPlan(
        id=plan_id,
        student_id=student,
        blocks=(past, future),
    )

    report = StudySessionReport(
        student_id=student,
        plan_id=plan_id,
        block_id=past.id,
        outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
        planned_minutes=60,
        completed_minutes=30,
        reported_at=at(10),
    )

    return {
        "student_id": student,
        "source_plan": source,
        "proposal_id": uid(3),
        "tasks": (first, second),
        "reports": (report,),
        "generation_allocations": (
            TaskAllocation(first.id, 60, 60),
            TaskAllocation(second.id, 60, 60),
        ),
        "availability": (
            AvailabilityWindow(
                id=uid(40),
                student_id=student,
                interval=TimeInterval(at(13), at(20)),
            ),
        ),
        "commitments": (),
        "evaluated_at": at(12),
        "max_block_minutes": 60,
    }


def make_partial_scenario(scenario):
    return {
        **scenario,
        "availability": (
            AvailabilityWindow(
                id=uid(41),
                student_id=scenario["student_id"],
                interval=TimeInterval(at(15), at(17)),
            ),
        ),
    }


def changed_at(value, path, replacement):
    """Alter one frozen-record field without mutating the original."""

    if not path:
        return replacement

    name, *remaining = path

    if isinstance(value, tuple):
        items = list(value)
        index = int(name)

        items[index] = changed_at(
            items[index],
            remaining,
            replacement,
        )

        return tuple(items)

    updated = changed_at(
        getattr(value, name),
        remaining,
        replacement,
    )

    return replace(value, **{name: updated})


import hashlib
import json
import re

import pytest

from app.application.planning import recovery_fingerprint
from app.application.planning import recovery_proposal_fingerprint
from app.application.planning.recovery_proposal_fingerprint import (
    canonical_recovery_proposal_bytes,
    fingerprint_recovery_proposal,
)


@pytest.fixture
def scenario():
    return make_scenario()


@pytest.fixture
def proposal(scenario):
    result = generate_recovery_proposal(**scenario)

    assert result.status is RecoveryProposalStatus.READY
    assert result.allocation is not None
    assert result.protected_blocks
    assert result.proposed_blocks
    assert len(result.ranked_tasks) == 2

    return result


def test_proposal_fingerprint_is_deterministic_sha256(proposal):
    canonical = canonical_recovery_proposal_bytes(proposal)
    digest = fingerprint_recovery_proposal(proposal)

    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert digest == hashlib.sha256(canonical).hexdigest()
    assert digest == fingerprint_recovery_proposal(replace(proposal))


def test_reconstruction_with_same_proposal_id_is_stable(
    scenario, proposal
):
    rebuilt = generate_recovery_proposal(**scenario)

    assert fingerprint_recovery_proposal(
        rebuilt
    ) == fingerprint_recovery_proposal(proposal)


def test_different_proposal_id_changes_fingerprint(
    scenario, proposal
):
    rebuilt = generate_recovery_proposal(
        **{**scenario, "proposal_id": uid(99)}
    )

    assert fingerprint_recovery_proposal(
        rebuilt
    ) != fingerprint_recovery_proposal(proposal)


def test_reordered_input_collections_preserve_computed_fingerprint(
    scenario, proposal
):
    reordered = {
        **scenario,
        **{
            key: tuple(reversed(scenario[key]))
            for key in (
                "tasks",
                "generation_allocations",
                "availability",
                "reports",
            )
        },
    }

    rebuilt = generate_recovery_proposal(**reordered)

    assert fingerprint_recovery_proposal(
        rebuilt
    ) == fingerprint_recovery_proposal(proposal)


def test_canonical_document_contains_complete_proposal(proposal):
    canonical = canonical_recovery_proposal_bytes(proposal)
    document = json.loads(canonical)

    assert document["purpose"] == (
        "timewise.fa2.recovery.proposal"
    )

    assert document["schema_version"] == 1
    assert document["recovery_policy_version"] == 1

    body = document["proposal"]

    assert set(body) == {
        "proposal_id",
        "source_plan_id",
        "evaluated_at",
        "status",
        "reconciliation",
        "protected_blocks",
        "ranked_tasks",
        "allocation",
        "review_reasons",
    }

    assert body["status"] == "ready"
    assert body["proposal_id"] == str(proposal.proposal_id)
    assert body["allocation"]["plan"]["blocks"]
    assert body["allocation"]["task_allocations"]
    assert body["reconciliation"]["tasks"]
    assert body["reconciliation"]["triage"]["partial_reports"]
    assert body["protected_blocks"]

    explanation = body["ranked_tasks"][0]["explanation"]

    assert set(explanation) == {
        "task_id",
        "context",
        "contributions",
    }

    assert set(explanation["context"]) == {
        "evaluated_at",
        "available_minutes_before_deadline",
    }

    assert explanation["contributions"]

    for contribution in explanation["contributions"]:
        assert set(contribution) == {
            "factor",
            "points",
            "reason",
        }

    assert "total_score" not in explanation

    assert sum(
        (
            Decimal(item["points"])
            for item in explanation["contributions"]
        ),
        Decimal("0"),
    ) == proposal.ranked_tasks[0].explanation.total_score


def test_ranked_output_order_is_significant(proposal):
    changed = replace(
        proposal,
        ranked_tasks=tuple(reversed(proposal.ranked_tasks)),
    )

    assert fingerprint_recovery_proposal(
        changed
    ) != fingerprint_recovery_proposal(proposal)


def test_priority_contribution_order_is_significant(proposal):
    contributions = (
        proposal.ranked_tasks[0].explanation.contributions
    )

    assert len(contributions) > 1

    changed = changed_at(
        proposal,
        ["ranked_tasks", "0", "explanation", "contributions"],
        tuple(reversed(contributions)),
    )

    assert fingerprint_recovery_proposal(
        changed
    ) != fingerprint_recovery_proposal(proposal)


def test_timezone_equivalence(proposal):
    offset = timezone(timedelta(hours=-5))

    changed = replace(
        proposal,
        evaluated_at=proposal.evaluated_at.astimezone(offset),
    )

    assert fingerprint_recovery_proposal(
        changed
    ) == fingerprint_recovery_proposal(proposal)


def test_equivalent_task_weight_decimal_format(proposal):
    first = proposal.ranked_tasks[0].task

    changed = changed_at(
        proposal,
        ["ranked_tasks", "0", "task", "weight_percent"],
        Decimal(format(first.weight_percent, ".8f")),
    )

    assert fingerprint_recovery_proposal(
        changed
    ) == fingerprint_recovery_proposal(proposal)


@pytest.mark.parametrize(
    "path,value",
    [
        ("proposal_id", uid(100)),
        ("source_plan_id", uid(101)),
        ("evaluated_at", at(13)),
        ("status", RecoveryProposalStatus.PARTIAL),
        ("review_reasons", ("changed_review_reason",)),
        ("protected_blocks.0.id", uid(102)),
        (
            "protected_blocks.0.interval.start_at",
            at(14),
        ),
        ("allocation.plan.blocks.0.id", uid(103)),
        (
            "allocation.task_allocations.0.allocated_minutes",
            1,
        ),
        (
            "allocation.task_allocations.0.unallocated_minutes",
            1,
        ),
        (
            "reconciliation.tasks.0.reported_completed_minutes",
            31,
        ),
        (
            "reconciliation.tasks.0.effective_remaining_minutes",
            89,
        ),
        (
            "reconciliation.tasks.0.progress_write_required",
            False,
        ),
        (
            "reconciliation.triage.partial_reports.0.completed_minutes",
            29,
        ),
        ("ranked_tasks.0.rank", 99),
        ("ranked_tasks.0.capacity_shortfall_minutes", 99),
        ("ranked_tasks.0.task.title", "Modified task title"),
        (
            "ranked_tasks.0.explanation.contributions.0.reason",
            "Modified priority explanation",
        ),
        (
            "ranked_tasks.0.explanation.context.evaluated_at",
            at(13),
        ),
        (
            "ranked_tasks.0.explanation.context.available_minutes_before_deadline",
            1,
        ),
    ],
)
def test_material_proposal_changes_change_fingerprint(
    proposal, path, value
):
    # Isolated field-sensitivity probes may deliberately
    # violate cross-record relationships. They are not
    # acceptance candidates.

    original = fingerprint_recovery_proposal(proposal)

    changed = changed_at(
        proposal,
        path.split("."),
        value,
    )

    assert fingerprint_recovery_proposal(changed) != original
    assert fingerprint_recovery_proposal(proposal) == original


def test_contribution_points_bind_computed_total_score(proposal):
    explanation = proposal.ranked_tasks[0].explanation

    original_score = explanation.total_score
    original_points = explanation.contributions[0].points
    original_fingerprint = fingerprint_recovery_proposal(proposal)

    changed = changed_at(
        proposal,
        [
            "ranked_tasks",
            "0",
            "explanation",
            "contributions",
            "0",
            "points",
        ],
        original_points + Decimal("1"),
    )

    changed_explanation = changed.ranked_tasks[0].explanation

    assert changed_explanation.total_score == (
        original_score + Decimal("1")
    )

    assert fingerprint_recovery_proposal(
        changed
    ) != original_fingerprint

    assert explanation.total_score == original_score

    document = json.loads(
        canonical_recovery_proposal_bytes(changed)
    )

    serialized = document["proposal"]["ranked_tasks"][0][
        "explanation"
    ]

    assert "total_score" not in serialized

    assert sum(
        (
            Decimal(item["points"])
            for item in serialized["contributions"]
        ),
        Decimal("0"),
    ) == changed_explanation.total_score


def test_partial_proposal_is_fingerprinted(scenario, proposal):
    partial = generate_recovery_proposal(
        **make_partial_scenario(scenario)
    )

    assert partial.status is RecoveryProposalStatus.PARTIAL
    assert partial.unallocated_minutes > 0

    assert fingerprint_recovery_proposal(
        partial
    ) != fingerprint_recovery_proposal(proposal)


def test_review_proposal_is_fingerprinted_without_authorizing_it(
    scenario, proposal
):
    review = generate_recovery_proposal(
        **{**scenario, "reports": ()}
    )

    assert review.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert review.allocation is None
    assert review.review_reasons

    canonical = json.loads(
        canonical_recovery_proposal_bytes(review)
    )

    assert canonical["proposal"]["status"] == "needs_review"
    assert canonical["proposal"]["allocation"] is None

    assert fingerprint_recovery_proposal(
        review
    ) != fingerprint_recovery_proposal(proposal)


def test_proposal_purpose_is_separate_from_evidence(proposal):
    document = json.loads(
        canonical_recovery_proposal_bytes(proposal)
    )

    assert document["purpose"] != (
        recovery_fingerprint.EVIDENCE_FINGERPRINT_PURPOSE
    )


def test_schema_version_changes_fingerprint(proposal, monkeypatch):
    original = fingerprint_recovery_proposal(proposal)

    monkeypatch.setattr(
        recovery_proposal_fingerprint,
        "PROPOSAL_FINGERPRINT_SCHEMA_VERSION",
        2,
    )

    assert fingerprint_recovery_proposal(proposal) != original


def test_shared_recovery_policy_version_changes_fingerprint(
    proposal, monkeypatch
):
    original = fingerprint_recovery_proposal(proposal)

    monkeypatch.setattr(
        recovery_fingerprint,
        "RECOVERY_POLICY_VERSION",
        2,
    )

    assert fingerprint_recovery_proposal(proposal) != original


def test_unversioned_proposal_field_is_rejected(
    proposal, monkeypatch
):
    original = (
        recovery_proposal_fingerprint._RECORD_FIELDS[
            RecoveryProposal
        ]
    )

    monkeypatch.setitem(
        recovery_proposal_fingerprint._RECORD_FIELDS,
        RecoveryProposal,
        original[:-1],
    )

    with pytest.raises(
        ValueError,
        match="Unversioned proposal fingerprint schema change",
    ):
        fingerprint_recovery_proposal(proposal)


def test_unsupported_float_is_rejected(proposal):
    changed = changed_at(
        proposal,
        ["reconciliation", "tasks", "0", "reserved_minutes"],
        60.0,
    )

    with pytest.raises(
        TypeError,
        match="Unsupported recovery proposal type",
    ):
        fingerprint_recovery_proposal(changed)


def test_naive_evaluation_time_is_rejected(proposal):
    changed = replace(
        proposal,
        evaluated_at=datetime(2026, 11, 24, 12),
    )

    with pytest.raises(
        ValueError,
        match="timezone-aware",
    ):
        fingerprint_recovery_proposal(changed)


def test_arbitrary_mapping_is_not_a_proposal():
    with pytest.raises(
        TypeError,
        match="Expected RecoveryProposal",
    ):
        fingerprint_recovery_proposal({})
