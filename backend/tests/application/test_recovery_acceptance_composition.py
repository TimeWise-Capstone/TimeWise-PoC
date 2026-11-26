"""M9.6.3C-D: accepted recovery composition and accounting."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.api.v1.persistent_planning_adapter import (
    study_plan_to_response,
)
from app.application.planning.recovery_evidence import (
    RecoveryGenerationEvidence,
)
from app.application.planning.recovery_orchestration import (
    CollectedRecoveryEvidence,
)
from app.application.ports.scheduling_inputs_repository import (
    SchedulingSnapshot,
)
from app.application.planning.planning_snapshot import (
    build_planning_snapshot,
)
from app.application.planning.recovery_acceptance_composition import (
    compose_accepted_plan,
    prepare_recovery_acceptance,
    RemainingEffortUpdate,
)
from app.application.planning.recovery_evidence import (
    parse_recovery_generation_snapshot,
)
from app.application.planning.recovery_workflow import (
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


STUDENT = UUID(int=1)
PLAN = UUID(int=2)
PROPOSAL = UUID(int=3)

FIRST = UUID(int=10)
SECOND = UUID(int=11)
THIRD = UUID(int=12)


def at(hour, minute=0):
    return datetime(
        2026, 11, 25, hour, minute,
        tzinfo=timezone.utc,
    )


NOW = at(12)


def make_task(task_id, minutes):
    return AcademicTask(
        id=task_id,
        course_id=UUID(int=20),
        title=f"Task {task_id.int}",
        due_at=at(20),
        weight_percent=Decimal("25"),
        estimated_effort_minutes=minutes,
        remaining_effort_minutes=minutes,
        difficulty=3,
    )


def make_block(identifier, task_id, start, end):
    return StudyBlock(
        id=UUID(int=identifier),
        student_id=STUDENT,
        task_id=task_id,
        interval=TimeInterval(at(start), at(end)),
    )


def make_report(block, outcome, completed):
    return StudySessionReport(
        student_id=STUDENT,
        plan_id=PLAN,
        block_id=block.id,
        outcome=outcome,
        planned_minutes=60,
        completed_minutes=completed,
        reported_at=at(11),
    )


def make_window(identifier, start, end):
    return AvailabilityWindow(
        id=UUID(int=identifier),
        student_id=STUDENT,
        interval=TimeInterval(start, end),
    )


def scenario(
    mode="ready",
    *,
    already_applied=False,
    with_evidence=False,
):
    # FIRST: 180 generated, 30 completed, 120 protected.
    # SECOND: 60 generated, all protected.
    # THIRD: 60 generated, all completed.
    past_first = make_block(30, FIRST, 9, 10)
    past_third = make_block(31, THIRD, 8, 9)

    protected = (
        make_block(32, FIRST, 13, 14),
        make_block(33, FIRST, 14, 15),
        make_block(34, SECOND, 15, 16),
    )

    source = StudyPlan(
        id=PLAN,
        student_id=STUDENT,
        blocks=(past_first, past_third, *protected),
    )

    tasks = (
        make_task(FIRST, 180),
        make_task(SECOND, 60),
        make_task(THIRD, 60),
    )

    if already_applied:
        tasks = (
            tasks[0].with_remaining_effort(150),
            tasks[1],
            tasks[2].with_remaining_effort(0),
        )

    reports = (
        make_report(
            past_first,
            StudySessionOutcome.PARTIALLY_COMPLETED,
            30,
        ),
        make_report(
            past_third,
            StudySessionOutcome.COMPLETED,
            60,
        ),
    )

    if mode == "review":
        reports = ()

    availability = (
        make_window(40, at(12), at(18)),
    )

    if mode == "partial":
        availability = (
            make_window(40, at(12), at(12, 16)),
            make_window(41, at(13), at(16)),
        )

    elif mode == "no_free_capacity":
        availability = (
            make_window(41, at(13), at(16)),
        )

    proposal = generate_recovery_proposal(
        student_id=STUDENT,
        source_plan=source,
        proposal_id=PROPOSAL,
        tasks=tasks,
        reports=reports,
        generation_allocations=(
            TaskAllocation(FIRST, 180, 0),
            TaskAllocation(SECOND, 60, 0),
            TaskAllocation(THIRD, 60, 0),
        ),
        availability=availability,
        commitments=(),
        evaluated_at=NOW,
        scheduling_not_before=at(12, 6),
    )

    if with_evidence:
        evidence = CollectedRecoveryEvidence(
            student_id=STUDENT,
            current_plan_id=PLAN,
            source_revision_id=UUID(int=100),
            source_revision_number=1,
            source_plan=source,
            generation=RecoveryGenerationEvidence(
                evaluated_at=at(7),
                allocations=(
                    TaskAllocation(FIRST, 180, 0),
                    TaskAllocation(SECOND, 60, 0),
                    TaskAllocation(THIRD, 60, 0),
                ),
            ),
            current_inputs=SchedulingSnapshot(
                tasks=tasks,
                availability=availability,
                commitments=(),
            ),
            reports=reports,
            evaluated_at=NOW,
            max_block_minutes=60,
            scheduling_not_before=at(12, 6),
        )

        return evidence, proposal

    return source, proposal, protected


@pytest.mark.parametrize(
    "mode,added,shortage",
    [
        ("ready", 30, 0),
        ("partial", 10, 20),
        ("no_free_capacity", 0, 30),
    ],
)
def test_complete_accepted_allocation(mode, added, shortage):
    source, proposal, protected = scenario(mode)

    original_blocks = source.blocks

    result = compose_accepted_plan(
        source_plan=source,
        proposal=proposal,
    )

    plan = result.allocation.plan

    assert plan.id == PLAN
    assert plan.student_id == STUDENT

    assert set(protected) <= set(plan.blocks)

    assert all(
        block in plan.blocks
        for block in proposal.proposed_blocks
    )

    assert set(plan.blocks) == (
        set(protected) | set(proposal.proposed_blocks)
    )

    assert plan.total_duration == timedelta(
        minutes=180 + added
    )

    assert result.allocation.task_allocations == (
        TaskAllocation(FIRST, 120 + added, shortage),
        TaskAllocation(SECOND, 60, 0),
        TaskAllocation(THIRD, 0, 0),
    )

    assert result.ranked_tasks == proposal.ranked_tasks

    assert source.blocks == original_blocks
    assert len(source.blocks) == 5

    # Historical completed effort remains outside
    # the new current plan.
    assert UUID(int=30) not in {
        block.id for block in plan.blocks
    }

    assert UUID(int=31) not in {
        block.id for block in plan.blocks
    }


@pytest.mark.parametrize("mode", ["ready", "partial"])
def test_accepted_snapshot_round_trip(mode):
    source, proposal, _ = scenario(mode)

    result = compose_accepted_plan(
        source_plan=source,
        proposal=proposal,
    )

    snapshot = build_planning_snapshot(
        result,
        evaluated_at=proposal.evaluated_at,
    )

    plan = result.allocation.plan

    restored = parse_recovery_generation_snapshot(
        plan=plan,
        snapshot=snapshot,
    )

    assert restored.allocations == (
        result.allocation.task_allocations
    )

    assert restored.evaluated_at == NOW

    response = study_plan_to_response(
        plan,
        result_snapshot=snapshot,
    )

    assert response.total_scheduled_minutes == (
        plan.total_duration // timedelta(minutes=1)
    )

    assert response.explanation_available is True
    assert len(response.allocations) == 3

    assert sum(
        item.allocated_minutes
        for item in response.allocations
    ) == response.total_scheduled_minutes


def test_review_required_proposal_cannot_be_composed():
    source, proposal, _ = scenario("review")

    assert proposal.status is (
        RecoveryProposalStatus.NEEDS_REVIEW
    )

    with pytest.raises(ValueError, match="requires review"):
        compose_accepted_plan(
            source_plan=source,
            proposal=proposal,
        )


def test_changed_protected_session_is_rejected():
    source, proposal, protected = scenario()

    changed = replace(
        protected[0],
        id=UUID(int=999),
    )

    invalid = replace(
        proposal,
        protected_blocks=(changed, *protected[1:]),
    )

    with pytest.raises(ValueError, match="Protected"):
        compose_accepted_plan(
            source_plan=source,
            proposal=invalid,
        )


def test_conflicting_new_session_is_rejected():
    source, proposal, _ = scenario()

    new_block = proposal.proposed_blocks[0]

    changed = replace(
        new_block,
        interval=TimeInterval(at(13), at(13, 30)),
    )

    allocation = replace(
        proposal.allocation,
        plan=replace(
            proposal.allocation.plan,
            blocks=(changed,),
        ),
    )

    with pytest.raises(ValueError, match="overlap"):
        compose_accepted_plan(
            source_plan=source,
            proposal=replace(
                proposal,
                allocation=allocation,
            ),
        )


def test_historical_block_identity_cannot_be_reused():
    source, proposal, _ = scenario()

    changed = replace(
        proposal.proposed_blocks[0],
        id=UUID(int=30),
    )

    allocation = replace(
        proposal.allocation,
        plan=replace(
            proposal.allocation.plan,
            blocks=(changed,),
        ),
    )

    with pytest.raises(ValueError, match="reuses"):
        compose_accepted_plan(
            source_plan=source,
            proposal=replace(
                proposal,
                allocation=allocation,
            ),
        )


def test_inconsistent_allocation_minutes_are_rejected():
    source, proposal, _ = scenario()

    allocation = replace(
        proposal.allocation,
        task_allocations=(
            TaskAllocation(FIRST, 29, 1),
        ),
    )

    with pytest.raises(ValueError, match="balance"):
        compose_accepted_plan(
            source_plan=source,
            proposal=replace(
                proposal,
                allocation=allocation,
            ),
        )


def test_wrong_source_plan_is_rejected():
    source, proposal, _ = scenario()

    with pytest.raises(ValueError, match="identity"):
        compose_accepted_plan(
            source_plan=replace(
                source,
                id=UUID(int=999),
            ),
            proposal=proposal,
        )


@pytest.mark.parametrize(
    "mode,scheduled,shortage",
    [
        ("ready", 210, 0),
        ("partial", 190, 20),
        ("no_free_capacity", 180, 30),
    ],
)
def test_preparation_records_complete_progress_and_lineage(
    mode, scheduled, shortage
):
    evidence, proposal = scenario(
        mode, with_evidence=True
    )

    prepared = prepare_recovery_acceptance(
        evidence=evidence,
        proposal=proposal,
    )

    assert prepared.effort_updates == (
        RemainingEffortUpdate(FIRST, 180, 150),
        RemainingEffortUpdate(THIRD, 60, 0),
    )

    result = prepared.result
    plan = result.allocation.plan

    assert plan.total_duration == timedelta(
        minutes=scheduled
    )

    assert sum(
        item.unallocated_minutes
        for item in result.allocation.task_allocations
    ) == shortage

    snapshot = prepared.result_snapshot

    restored = parse_recovery_generation_snapshot(
        plan=plan,
        snapshot=snapshot,
    )

    assert restored.allocations == (
        result.allocation.task_allocations
    )

    lineage = snapshot["recovery_acceptance"]

    assert lineage["source_revision_id"] == str(
        evidence.source_revision_id
    )

    assert lineage["proposal_id"] == str(PROPOSAL)

    assert lineage["retained_block_ids"] == [
        str(block.id)
        for block in proposal.protected_blocks
    ]

    assert {
        item["block_id"]: item["completed_minutes"]
        for item in lineage["consumed_reports"]
    } == {
        str(UUID(int=30)): 30,
        str(UUID(int=31)): 60,
    }

    # Preparation must not change current task objects.
    assert [
        task.remaining_effort_minutes
        for task in evidence.current_inputs.tasks
    ] == [180, 60, 60]

    # Existing persisted-plan response accepts the snapshot.
    response = study_plan_to_response(
        plan,
        result_snapshot=snapshot,
    )

    assert response.total_scheduled_minutes == scheduled


def test_already_applied_progress_is_not_deducted_again():
    evidence, proposal = scenario(
        already_applied=True,
        with_evidence=True,
    )

    prepared = prepare_recovery_acceptance(
        evidence=evidence,
        proposal=proposal,
    )

    assert prepared.effort_updates == ()

    assert prepared.result.allocation.task_allocations == (
        TaskAllocation(FIRST, 150, 0),
        TaskAllocation(SECOND, 60, 0),
        TaskAllocation(THIRD, 0, 0),
    )

    assert len(
        prepared.result_snapshot["recovery_acceptance"]
        ["consumed_reports"]
    ) == 2


def simulate_next_revision(
    evidence,
    prepared,
    *,
    revision_id,
    evaluated_at,
    reports,
):
    updated_minutes = {
        item.task_id: item.remaining_minutes
        for item in prepared.effort_updates
    }

    tasks = tuple(
        task.with_remaining_effort(
            updated_minutes.get(
                task.id,
                task.remaining_effort_minutes,
            )
        )
        for task in evidence.current_inputs.tasks
    )

    plan = prepared.result.allocation.plan

    generation = parse_recovery_generation_snapshot(
        plan=plan,
        snapshot=prepared.result_snapshot,
    )

    return replace(
        evidence,
        source_revision_id=revision_id,
        source_revision_number=(
            evidence.source_revision_number + 1
        ),
        source_plan=plan,
        generation=generation,
        current_inputs=replace(
            evidence.current_inputs,
            tasks=tasks,
        ),
        reports=tuple(reports),
        evaluated_at=evaluated_at,
        scheduling_not_before=(
            evaluated_at + timedelta(minutes=6)
        ),
    )


def propose_from_evidence(evidence, proposal_id):
    return generate_recovery_proposal(
        student_id=evidence.student_id,
        source_plan=evidence.source_plan,
        proposal_id=proposal_id,
        tasks=evidence.current_inputs.tasks,
        reports=evidence.reports,
        generation_allocations=(
            evidence.generation.allocations
        ),
        availability=(
            evidence.current_inputs.availability
        ),
        commitments=evidence.current_inputs.commitments,
        evaluated_at=evidence.evaluated_at,
        max_block_minutes=evidence.max_block_minutes,
        scheduling_not_before=(
            evidence.scheduling_not_before
        ),
    )


def test_repeated_recovery_uses_new_remaining_effort_baseline():
    original_evidence, original_proposal = scenario(
        with_evidence=True,
    )

    first = prepare_recovery_acceptance(
        evidence=original_evidence,
        proposal=original_proposal,
    )

    recovered = original_proposal.proposed_blocks[0]

    report = StudySessionReport(
        student_id=STUDENT,
        plan_id=PLAN,
        block_id=recovered.id,
        outcome=StudySessionOutcome.COMPLETED,
        planned_minutes=30,
        completed_minutes=30,
        reported_at=at(13),
    )

    second_evidence = simulate_next_revision(
        original_evidence,
        first,
        revision_id=UUID(int=101),
        evaluated_at=at(13),
        reports=(report,),
    )

    second_proposal = propose_from_evidence(
        second_evidence,
        UUID(int=4),
    )

    second = prepare_recovery_acceptance(
        evidence=second_evidence,
        proposal=second_proposal,
    )

    # FIRST: 180 -> 150 -> 120.
    # The original 30 completed minutes are not deducted twice.
    assert second.effort_updates == (
        RemainingEffortUpdate(FIRST, 150, 120),
    )

    assert second.result.allocation.task_allocations == (
        TaskAllocation(FIRST, 120, 0),
        TaskAllocation(SECOND, 60, 0),
        TaskAllocation(THIRD, 0, 0),
    )

    assert second.result.allocation.plan.total_duration == (
        timedelta(minutes=180)
    )

    lineage = second.result_snapshot["recovery_acceptance"]

    assert lineage["source_revision_id"] == str(
        UUID(int=101)
    )

    assert [
        item["block_id"]
        for item in lineage["consumed_reports"]
    ] == [str(recovered.id)]

    # A third preview with no new progress or planning change
    # must not create a redundant accepted revision.
    third_evidence = simulate_next_revision(
        second_evidence,
        second,
        revision_id=UUID(int=102),
        evaluated_at=at(13),
        reports=(),
    )

    third_proposal = propose_from_evidence(
        third_evidence,
        UUID(int=5),
    )

    with pytest.raises(
        ValueError,
        match="no meaningful change",
    ):
        prepare_recovery_acceptance(
            evidence=third_evidence,
            proposal=third_proposal,
        )


def test_changed_progress_evidence_cannot_be_prepared():
    evidence, proposal = scenario(
        with_evidence=True,
    )

    changed_reports = (
        replace(
            evidence.reports[0],
            completed_minutes=31,
        ),
        evidence.reports[1],
    )

    changed = replace(
        evidence,
        reports=changed_reports,
    )

    with pytest.raises(
        ValueError,
        match="progress evidence mismatch",
    ):
        prepare_recovery_acceptance(
            evidence=changed,
            proposal=proposal,
        )


def test_preparation_rejects_changed_plan_identity():
    evidence, proposal = scenario(
        with_evidence=True,
    )

    with pytest.raises(
        ValueError,
        match="identity mismatch",
    ):
        prepare_recovery_acceptance(
            evidence=replace(
                evidence,
                current_plan_id=UUID(int=999),
            ),
            proposal=proposal,
        )


def test_preparation_rejects_session_before_signed_floor():
    evidence, proposal = scenario(
        with_evidence=True,
    )

    with pytest.raises(
        ValueError,
        match="scheduling floor",
    ):
        prepare_recovery_acceptance(
            evidence=replace(
                evidence,
                scheduling_not_before=at(12, 7),
            ),
            proposal=proposal,
        )
