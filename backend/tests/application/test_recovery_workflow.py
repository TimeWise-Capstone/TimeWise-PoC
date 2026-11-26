
"""M9.1F: read-only recovery proposals, safety and explanation."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.application.planning.recovery_workflow import (
    RecoveryProposalStatus,
    generate_recovery_proposal,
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


STUDENT = UUID(int=1)
SOURCE = UUID(int=2)
PROPOSAL = UUID(int=3)
TASK = UUID(int=4)
NOW = datetime(2026, 11, 24, 12, tzinfo=timezone.utc)


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(
        2026, 11, 24, hour, minute, tzinfo=timezone.utc
    )


def academic_task(remaining: int = 180) -> AcademicTask:
    return AcademicTask(
        id=TASK,
        course_id=UUID(int=5),
        title="Report",
        due_at=at(18),
        weight_percent=Decimal("25"),
        estimated_effort_minutes=180,
        remaining_effort_minutes=remaining,
        difficulty=3,
    )


def block(identifier: int, start: int, end: int) -> StudyBlock:
    return StudyBlock(
        id=UUID(int=identifier),
        student_id=STUDENT,
        task_id=TASK,
        interval=TimeInterval(at(start), at(end)),
    )


def report(
    original: StudyBlock,
    outcome: StudySessionOutcome,
    completed: int,
) -> StudySessionReport:
    return StudySessionReport(
        student_id=STUDENT,
        plan_id=SOURCE,
        block_id=original.id,
        outcome=outcome,
        planned_minutes=60,
        completed_minutes=completed,
        reported_at=NOW,
    )


def window(
    identifier: int,
    start: datetime,
    end: datetime,
) -> AvailabilityWindow:
    return AvailabilityWindow(
        id=UUID(int=identifier),
        student_id=STUDENT,
        interval=TimeInterval(start, end),
    )


def setup():
    done = block(10, 8, 9)
    missed = block(11, 9, 10)
    future = block(12, 13, 14)

    saved = StudyPlan(
        id=SOURCE,
        student_id=STUDENT,
        blocks=(done, missed, future),
    )

    reports = (
        report(done, StudySessionOutcome.COMPLETED, 60),
        report(missed, StudySessionOutcome.MISSED, 0),
    )

    return saved, reports, future


def propose(
    *,
    saved=None,
    reports=None,
    remaining=180,
    availability=None,
    commitments=(),
    allocations=None,
    **changes,
):
    original, usual_reports, _ = setup()

    if saved is None:
        saved = original

    if reports is None:
        reports = usual_reports

    if availability is None:
        availability = (
            window(40, at(12), at(17)),
        )

    if allocations is None:
        allocations = (
            TaskAllocation(TASK, 180, 0),
        )

    values = dict(
        student_id=STUDENT,
        source_plan=saved,
        proposal_id=PROPOSAL,
        tasks=(academic_task(remaining),),
        reports=reports,
        generation_allocations=allocations,
        availability=availability,
        commitments=commitments,
        evaluated_at=NOW,
    )

    values.update(changes)
    return generate_recovery_proposal(**values)


def test_full_recovery_keeps_history_and_future_reservation():
    saved, _, future = setup()
    original_blocks = saved.blocks

    result = propose(saved=saved)

    assert result.status is RecoveryProposalStatus.READY
    assert result.source_plan_id == SOURCE
    assert result.proposal_id == PROPOSAL
    assert result.protected_blocks == (future,)
    assert len(result.proposed_blocks) == 1
    assert result.proposed_blocks[0].interval == TimeInterval(
        at(12), at(13)
    )
    assert result.unallocated_minutes == 0
    assert result.allocation.plan.id == PROPOSAL

    assert (
        result.ranked_tasks[0].task.remaining_effort_minutes
        == 60
    )

    assert result.ranked_tasks[0].explanation.contributions
    assert saved.blocks == original_blocks


def test_partial_availability_explains_unallocated_work():
    result = propose(
        availability=(
            window(40, at(12), at(12, 30)),
            window(41, at(13), at(14)),
        )
    )

    assert result.status is RecoveryProposalStatus.PARTIAL
    assert result.unallocated_minutes == 30
    assert result.proposed_blocks[0].interval == TimeInterval(
        at(12), at(12, 30)
    )


def test_confirmed_commitment_blocks_recovery_time():
    lecture = Commitment(
        id=UUID(int=55),
        student_id=STUDENT,
        title="Lecture",
        interval=TimeInterval(at(12), at(13)),
        confirmed=True,
    )

    result = propose(commitments=(lecture,))

    assert result.status is RecoveryProposalStatus.READY
    assert result.proposed_blocks[0].interval == TimeInterval(
        at(14), at(15)
    )


def test_updated_effort_is_not_deducted_twice():
    result = propose(remaining=120)

    assert result.status is RecoveryProposalStatus.READY
    assert (
        result.ranked_tasks[0].task.remaining_effort_minutes
        == 60
    )

    assert (
        result.reconciliation.tasks[0].progress_write_required
        is False
    )


def test_unreported_past_session_requires_review():
    result = propose(reports=())

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.allocation is None
    assert result.proposed_blocks == ()

    assert any(
        "past_session_needs_confirmation" in reason
        for reason in result.review_reasons
    )


def test_conflicting_manual_effort_requires_review():
    result = propose(remaining=90)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW

    assert any(
        "stored_task_effort_requires_review" in reason
        for reason in result.review_reasons
    )

    assert result.unallocated_minutes is None


def test_protected_block_outside_current_availability_requires_review():
    result = propose(
        availability=(
            window(40, at(12), at(13)),
        )
    )

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert (
        "protected_blocks_conflict_with_current_calendar"
        in result.review_reasons
    )
    assert result.proposed_blocks == ()


def test_new_commitment_conflicting_with_protected_block_requires_review():
    conflict = Commitment(
        id=UUID(int=55),
        student_id=STUDENT,
        title="Class",
        interval=TimeInterval(at(13), at(14)),
        confirmed=True,
    )

    result = propose(commitments=(conflict,))

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert (
        "protected_blocks_conflict_with_current_calendar"
        in result.review_reasons
    )


def test_no_unreserved_work_generates_no_new_blocks():
    sessions = (
        block(10, 8, 9),
        block(11, 9, 10),
        block(12, 10, 11),
    )

    saved = StudyPlan(
        id=SOURCE,
        student_id=STUDENT,
        blocks=sessions,
    )

    reports = tuple(
        report(item, StudySessionOutcome.COMPLETED, 60)
        for item in sessions
    )

    result = propose(
        saved=saved,
        reports=reports,
        remaining=0,
    )

    assert result.status is RecoveryProposalStatus.READY
    assert result.proposed_blocks == ()
    assert result.ranked_tasks == ()
    assert result.unallocated_minutes == 0


def test_deterministic_proposal_for_same_snapshot_and_id():
    first = propose()
    second = propose()

    assert first == second
    assert first.proposed_blocks[0].id == second.proposed_blocks[0].id


def test_proposal_id_must_not_match_source():
    with pytest.raises(ValueError, match="Proposal ID"):
        propose(proposal_id=SOURCE)


def test_source_student_must_match():
    with pytest.raises(ValueError, match="another student"):
        propose(student_id=UUID(int=99))


def test_invalid_max_block_size_rejected_even_if_review_required():
    with pytest.raises(ValueError, match="max_block_minutes"):
        propose(reports=(), max_block_minutes=0)


def test_mismatched_allocation_snapshot_fails_closed():
    with pytest.raises(ValueError, match="generation allocation"):
        propose(
            allocations=(
                TaskAllocation(TASK, 120, 60),
            )
        )


def test_custom_max_block_minutes_segments_proposal():
    result = propose(max_block_minutes=30)

    assert len(result.proposed_blocks) == 2

    assert sum(
        (item.duration for item in result.proposed_blocks),
        timedelta(),
    ) == timedelta(minutes=60)

    assert all(
        item.duration == timedelta(minutes=30)
        for item in result.proposed_blocks
    )


def test_foreign_availability_rejected():
    foreign = AvailabilityWindow(
        UUID(int=8),
        UUID(int=99),
        TimeInterval(at(12), at(17)),
    )

    with pytest.raises(ValueError, match="another student"):
        propose(availability=(foreign,))


# M9.6.3B.1 - Independent recovery scheduling start.


def test_recovery_scheduling_floor_preserves_evaluation_and_sessions():
    saved, _, future = setup()

    result = propose(
        saved=saved,
        scheduling_not_before=at(12, 6),
    )

    assert result.status is RecoveryProposalStatus.READY

    assert result.evaluated_at == NOW
    assert result.protected_blocks == (future,)

    assert tuple(
        block.interval
        for block in result.proposed_blocks
    ) == (
        TimeInterval(at(12, 6), at(13)),
        TimeInterval(at(14), at(14, 6)),
    )

    assert result.unallocated_minutes == 0

    assert (
        result.ranked_tasks[0].explanation.context.evaluated_at
        == NOW
    )

    assert (
        result.ranked_tasks[0].explanation.context
        .available_minutes_before_deadline
        == 234
    )

    assert (
        result.reconciliation.tasks[0].reported_completed_minutes
        == 60
    )

    assert (
        result.reconciliation.tasks[0].effective_remaining_minutes
        == 120
    )

    assert (
        result.reconciliation.tasks[0].reserved_minutes
        == 60
    )

    assert saved.blocks == setup()[0].blocks


def test_recovery_scheduling_floor_explains_reduced_capacity():
    result = propose(
        scheduling_not_before=at(12, 6),
        availability=(
            window(40, at(12), at(12, 30)),
            window(41, at(13), at(14)),
        ),
    )

    assert result.status is RecoveryProposalStatus.PARTIAL

    assert tuple(
        block.interval
        for block in result.proposed_blocks
    ) == (
        TimeInterval(at(12, 6), at(12, 30)),
    )

    assert result.unallocated_minutes == 36

    context = result.ranked_tasks[0].explanation.context

    assert context.evaluated_at == NOW
    assert context.available_minutes_before_deadline == 24


def test_recovery_scheduling_floor_can_exhaust_free_capacity():
    result = propose(
        scheduling_not_before=at(12, 6),
        availability=(
            window(40, at(12), at(12, 6)),
            window(41, at(13), at(14)),
        ),
    )

    assert result.status is RecoveryProposalStatus.PARTIAL
    assert result.proposed_blocks == ()
    assert result.unallocated_minutes == 60

    assert (
        result.ranked_tasks[0].explanation.context
        .available_minutes_before_deadline
        == 0
    )


def test_recovery_scheduling_floor_at_evaluation_preserves_behavior():
    original = propose()

    restricted = propose(
        scheduling_not_before=NOW,
    )

    assert restricted == original


def test_recovery_scheduling_floor_normalizes_timezone_offsets():
    utc_floor = at(12, 6)

    local_floor = utc_floor.astimezone(
        timezone(timedelta(hours=-5))
    )

    assert propose(
        scheduling_not_before=local_floor,
    ) == propose(
        scheduling_not_before=utc_floor,
    )


def test_recovery_scheduling_floor_does_not_reclassify_history():
    result = propose(
        reports=(),
        scheduling_not_before=at(14),
    )

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.evaluated_at == NOW
    assert result.protected_blocks == (setup()[2],)
    assert result.proposed_blocks == ()
    assert result.review_reasons


@pytest.mark.parametrize(
    "invalid_floor",
    [
        at(11, 59),
        datetime(2026, 11, 24, 12, 6),
        "2026-11-24T12:06:00Z",
    ],
)
def test_recovery_rejects_invalid_scheduling_floor(invalid_floor):
    with pytest.raises(ValueError, match="[Ss]cheduling start"):
        propose(
            scheduling_not_before=invalid_floor,
        )
