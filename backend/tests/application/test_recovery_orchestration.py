"""Test read-only FA2 recovery orchestration and evidence boundaries."""

from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.application.planning.recovery_orchestration import (
    ReadOnlyRecoveryOrchestrationService,
)
from app.application.planning.recovery_workflow import (
    RecoveryProposalStatus,
)
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.study_session_report import (
    StudySessionOutcome,
    StudySessionReport,
)
from app.domain.planning.time_interval import TimeInterval


UTC = timezone.utc


def at(day, hour):
    return datetime(2026, 11, day, hour, tzinfo=UTC)


class FakeRevisionReader:
    def __init__(self, revision):
        self.revision = revision
        self.latest = revision
        self.current_plan_id = revision.plan.id
        self.calls = []

    def get_current_plan_id_for_student(self, student_id):
        self.calls.append(("current_plan", student_id))

        if student_id != self.revision.plan.student_id:
            return None

        return self.current_plan_id

    def get_for_student(self, student_id, revision_id):
        self.calls.append(("get", student_id, revision_id))

        if (
            student_id != self.revision.plan.student_id
            or revision_id != self.revision.revision_id
        ):
            return None

        return self.revision

    def get_latest_for_plan(self, student_id, plan_id):
        self.calls.append(("latest", student_id, plan_id))

        if (
            student_id != self.revision.plan.student_id
            or plan_id != self.revision.plan.id
        ):
            return None

        return self.latest


class FakeReportReader:
    def __init__(self, reports):
        self.reports = tuple(reports)
        self.calls = []

    def list_for_revision(self, student_id, revision_id):
        self.calls.append((student_id, revision_id))
        return self.reports


class FakeInputsReader:
    def __init__(self, snapshot):
        self.snapshot = snapshot
        self.calls = []

    def load_for_student(self, student_id):
        self.calls.append(student_id)
        return self.snapshot


def scenario(
    outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
    completed_minutes=25,
    current_remaining=120,
):
    student_id = uuid4()
    plan_id = uuid4()
    revision_id = uuid4()
    task_id = uuid4()
    block_id = uuid4()
    proposal_id = uuid4()

    block = StudyBlock(
        id=block_id,
        student_id=student_id,
        task_id=task_id,
        interval=TimeInterval(
            at(24, 9),
            at(24, 10),
        ),
    )

    plan = StudyPlan(
        id=plan_id,
        student_id=student_id,
        blocks=(block,),
    )

    historical = SimpleNamespace(
        revision_id=revision_id,
        revision_number=2,
        plan=plan,
        result_snapshot={
            "schema_version": 1,
            "evaluated_at": at(24, 8).isoformat(),
            "allocations": [
                {
                    "task_id": str(task_id),
                    "allocated_minutes": 60,
                    "unallocated_minutes": 60,
                }
            ],
        },
    )

    task = AcademicTask(
        id=task_id,
        course_id=uuid4(),
        title="Recover a study task",
        due_at=at(25, 18),
        weight_percent=Decimal("30"),
        estimated_effort_minutes=120,
        remaining_effort_minutes=current_remaining,
        difficulty=3,
    )

    availability = AvailabilityWindow(
        id=uuid4(),
        student_id=student_id,
        interval=TimeInterval(
            at(24, 12),
            at(24, 17),
        ),
    )

    reports = ()

    if outcome is not None:
        reports = (
            StudySessionReport(
                student_id=student_id,
                plan_id=plan_id,
                block_id=block_id,
                outcome=outcome,
                planned_minutes=60,
                completed_minutes=completed_minutes,
                reported_at=at(24, 11),
            ),
        )

    revisions = FakeRevisionReader(historical)
    report_reader = FakeReportReader(reports)
    inputs = FakeInputsReader(
        SimpleNamespace(
            tasks=(task,),
            availability=(availability,),
            commitments=(),
        )
    )

    service = ReadOnlyRecoveryOrchestrationService(
        revisions,
        report_reader,
        inputs,
    )

    ids = SimpleNamespace(
        student_id=student_id,
        plan_id=plan_id,
        revision_id=revision_id,
        task_id=task_id,
        block_id=block_id,
        proposal_id=proposal_id,
    )

    return service, ids, revisions, report_reader, inputs


def preview(service, ids, **overrides):
    arguments = {
        "student_id": ids.student_id,
        "revision_id": ids.revision_id,
        "proposal_id": ids.proposal_id,
        "evaluated_at": at(24, 12),
    }
    arguments.update(overrides)

    return service.preview_for_student(**arguments)


def test_partial_report_generates_recovery_only_for_unfinished_work():
    service, ids, revisions, reports, inputs = scenario()

    result = preview(service, ids)

    assert result is not None
    assert result.status is RecoveryProposalStatus.READY
    assert result.can_propose_blocks
    assert result.source_revision_id == ids.revision_id

    balance = result.proposal.reconciliation.tasks[0]

    assert balance.generated_remaining_minutes == 120
    assert balance.reported_completed_minutes == 25
    assert balance.effective_remaining_minutes == 95
    assert balance.unreserved_minutes == 95
    assert balance.progress_write_required is True

    assert sum(
        block.duration // timedelta(minutes=1)
        for block in result.proposal.proposed_blocks
    ) == 95

    assert reports.calls == [(ids.student_id, ids.revision_id)]
    assert inputs.calls == [ids.student_id]


@pytest.mark.parametrize(
    ("outcome", "completed_minutes", "expected_remaining"),
    [
        (StudySessionOutcome.COMPLETED, 60, 60),
        (StudySessionOutcome.PARTIALLY_COMPLETED, 25, 95),
        (StudySessionOutcome.MISSED, 0, 120),
    ],
)
def test_report_outcomes_produce_correct_remaining_effort(
    outcome,
    completed_minutes,
    expected_remaining,
):
    service, ids, _, _, _ = scenario(
        outcome=outcome,
        completed_minutes=completed_minutes,
    )

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.READY

    balance = result.proposal.reconciliation.tasks[0]
    assert balance.effective_remaining_minutes == expected_remaining
    assert balance.unreserved_minutes == expected_remaining


def test_unreported_past_block_requires_confirmation():
    service, ids, _, _, _ = scenario(outcome=None)

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert not result.can_propose_blocks
    assert result.proposal.proposed_blocks == ()

    assert any(
        "past_session_needs_confirmation" in reason
        for reason in result.review_reasons
    )


def test_already_reconciled_task_effort_is_not_deducted_twice():
    service, ids, _, _, _ = scenario(current_remaining=95)

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.READY

    balance = result.proposal.reconciliation.tasks[0]

    assert balance.effective_remaining_minutes == 95
    assert balance.progress_write_required is False


def test_foreign_student_cannot_read_revision_or_schedule():
    service, ids, _, reports, inputs = scenario()

    result = preview(
        service,
        ids,
        student_id=uuid4(),
    )

    assert result is None
    assert reports.calls == []
    assert inputs.calls == []


def test_unknown_revision_does_not_load_other_data():
    service, ids, _, reports, inputs = scenario()

    result = preview(
        service,
        ids,
        revision_id=uuid4(),
    )

    assert result is None
    assert reports.calls == []
    assert inputs.calls == []


def test_stale_revision_requires_review_before_loading_progress():
    service, ids, revisions, reports, inputs = scenario()

    revisions.latest = SimpleNamespace(revision_id=uuid4())

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.proposal is None
    assert result.review_reasons == (
        "source_plan_revision_is_outdated",
    )
    assert reports.calls == []
    assert inputs.calls == []


def test_missing_latest_revision_requires_review():
    service, ids, revisions, reports, inputs = scenario()

    revisions.latest = None

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.review_reasons == (
        "latest_plan_revision_unavailable",
    )
    assert reports.calls == []
    assert inputs.calls == []


def test_missing_original_snapshot_requires_review():
    service, ids, revisions, reports, inputs = scenario()

    revisions.revision.result_snapshot = None

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.proposal is None
    assert result.review_reasons == (
        "historical_generation_evidence_invalid",
    )
    assert reports.calls == []
    assert inputs.calls == []


def test_archived_allocation_mismatch_requires_review():
    service, ids, revisions, reports, inputs = scenario()

    revisions.revision.result_snapshot["allocations"][0][
        "allocated_minutes"
    ] = 59

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.proposal is None
    assert result.review_reasons == (
        "historical_generation_evidence_invalid",
    )
    assert reports.calls == []
    assert inputs.calls == []


def test_added_current_task_requires_review():
    service, ids, _, reports, inputs = scenario()

    original_task = inputs.snapshot.tasks[0]
    added_task = replace(original_task, id=uuid4())

    inputs.snapshot.tasks = (
        original_task,
        added_task,
    )

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.review_reasons == (
        "current_tasks_differ_from_historical_generation",
    )
    assert reports.calls == []


def test_missing_current_task_requires_review():
    service, ids, _, reports, inputs = scenario()

    inputs.snapshot.tasks = ()

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.review_reasons == (
        "current_tasks_differ_from_historical_generation",
    )
    assert reports.calls == []


def test_foreign_report_evidence_requires_review():
    service, ids, _, reports, _ = scenario()

    original = reports.reports[0]
    reports.reports = (
        replace(original, student_id=uuid4()),
    )

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.proposal is None
    assert result.review_reasons == (
        "session_reports_incompatible_with_revision",
    )


def test_wrong_plan_report_evidence_requires_review():
    service, ids, _, reports, _ = scenario()

    original = reports.reports[0]
    reports.reports = (
        replace(original, plan_id=uuid4()),
    )

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.proposal is None


def test_unknown_block_report_requires_review():
    service, ids, _, reports, _ = scenario()

    original = reports.reports[0]
    reports.reports = (
        replace(original, block_id=uuid4()),
    )

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.proposal is None


def test_duplicate_report_evidence_requires_review():
    service, ids, _, reports, _ = scenario()

    reports.reports = reports.reports + reports.reports

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.proposal is None


def test_recovery_before_original_generation_requires_review():
    service, ids, revisions, _, _ = scenario()

    revisions.revision.result_snapshot["evaluated_at"] = (
        at(24, 13).isoformat()
    )

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.review_reasons == (
        "recovery_precedes_original_plan_generation",
    )


def test_proposal_cannot_replace_original_plan_identity():
    service, ids, _, _, _ = scenario()

    with pytest.raises(ValueError, match="differ"):
        preview(service, ids, proposal_id=ids.plan_id)


def test_naive_evaluation_time_is_rejected():
    service, ids, _, _, _ = scenario()

    with pytest.raises(ValueError, match="timezone-aware"):
        preview(
            service,
            ids,
            evaluated_at=datetime(2026, 11, 24, 12),
        )


def test_recovery_uses_no_repository_write_operations():
    service, ids, revisions, reports, inputs = scenario()

    # Test doubles intentionally expose only read operations.
    # Any accidental write would fail rather than modify the database.
    result = preview(service, ids)

    assert result is not None
    assert result.proposal is not None

    assert all(
        call[0] in ("get", "latest", "current_plan")
        for call in revisions.calls
    )
    assert len(reports.calls) == 1
    assert len(inputs.calls) == 1


@pytest.mark.parametrize(
    "current_plan_exists,expected_reason",
    [
        (True, "source_plan_is_not_current"),
        (False, "current_saved_plan_unavailable"),
    ],
)
def test_ineligible_current_plan_requires_review_before_evidence(
    current_plan_exists, expected_reason
):
    service, ids, revisions, reports, inputs = scenario()

    revisions.current_plan_id = (
        uuid4() if current_plan_exists else None
    )

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.proposal is None
    assert result.evidence is None
    assert result.can_propose_blocks is False
    assert result.review_reasons == (expected_reason,)

    assert revisions.calls == [
        ("get", ids.student_id, ids.revision_id),
        ("latest", ids.student_id, ids.plan_id),
        ("current_plan", ids.student_id),
    ]

    assert reports.calls == []
    assert inputs.calls == []


def test_preview_retains_exact_collected_recovery_evidence():
    service, ids, revisions, reports, inputs = scenario()

    result = preview(service, ids, max_block_minutes=45)

    assert result.status is RecoveryProposalStatus.READY

    evidence = result.evidence

    assert evidence is not None
    assert evidence.student_id == ids.student_id
    assert evidence.current_plan_id == ids.plan_id
    assert evidence.source_revision_id == ids.revision_id
    assert evidence.source_revision_number == 2
    assert evidence.source_plan == revisions.revision.plan

    assert evidence.generation.evaluated_at == at(24, 8)
    assert evidence.generation.allocations[0].allocated_minutes == 60
    assert evidence.generation.allocations[0].unallocated_minutes == 60

    assert evidence.current_inputs.tasks == inputs.snapshot.tasks
    assert evidence.current_inputs.availability == inputs.snapshot.availability
    assert evidence.current_inputs.commitments == inputs.snapshot.commitments
    assert evidence.reports == reports.reports

    assert evidence.evaluated_at == at(24, 12)
    assert evidence.max_block_minutes == 45

    assert result.proposal.evaluated_at == evidence.evaluated_at

    assert all(
        block.duration <= timedelta(minutes=45)
        for block in result.proposal.proposed_blocks
    )

    assert inputs.calls == [ids.student_id]
    assert reports.calls == [(ids.student_id, ids.revision_id)]

    assert revisions.calls == [
        ("get", ids.student_id, ids.revision_id),
        ("latest", ids.student_id, ids.plan_id),
        ("current_plan", ids.student_id),
    ]


def test_collected_evidence_is_immutable_and_detached():
    service, ids, revisions, reports, inputs = scenario()

    result = preview(service, ids)
    evidence = result.evidence

    assert evidence is not None

    original_task = evidence.current_inputs.tasks[0]
    original_report = evidence.reports[0]

    with pytest.raises(FrozenInstanceError):
        evidence.max_block_minutes = 30

    with pytest.raises(FrozenInstanceError):
        evidence.current_inputs.tasks = ()

    revisions.revision.result_snapshot["allocations"][0][
        "allocated_minutes"
    ] = 1

    inputs.snapshot.tasks = (
        replace(original_task, remaining_effort_minutes=1),
    )

    reports.reports = ()

    assert evidence.generation.allocations[0].allocated_minutes == 60
    assert evidence.current_inputs.tasks == (original_task,)
    assert evidence.reports == (original_report,)


def test_valid_evidence_does_not_make_review_actionable():
    service, ids, _, _, _ = scenario(outcome=None)

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.evidence is not None
    assert result.evidence.reports == ()
    assert result.can_propose_blocks is False
    assert result.proposal.proposed_blocks == ()


def test_foreign_revision_does_not_load_current_plan_evidence():
    service, ids, revisions, reports, inputs = scenario()

    foreign_student = uuid4()

    result = preview(
        service,
        ids,
        student_id=foreign_student,
    )

    assert result is None

    assert revisions.calls == [
        ("get", foreign_student, ids.revision_id),
    ]

    assert reports.calls == []
    assert inputs.calls == []


# FA2-FIX-01: Completed tasks outside generation evidence.


@pytest.mark.parametrize("completed_count", [1, 2])
def test_completed_task_outside_generation_allows_preview(
    completed_count,
):
    service, ids, _, reports, inputs = scenario()

    original = inputs.snapshot.tasks[0]

    completed = tuple(
        replace(
            original,
            id=uuid4(),
            title=f"Previously completed task {index + 1}",
            remaining_effort_minutes=0,
            due_at=at(24, 8),
        )
        for index in range(completed_count)
    )

    inputs.snapshot.tasks = (original, *completed)

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.READY, (
        result.review_reasons
    )

    assert result.can_propose_blocks
    assert result.review_reasons == ()
    assert result.proposal is not None

    balances = result.proposal.reconciliation.tasks

    assert len(balances) == 1
    assert balances[0].task_id == original.id
    assert balances[0].reported_completed_minutes == 25
    assert balances[0].effective_remaining_minutes == 95
    assert balances[0].unreserved_minutes == 95
    assert balances[0].progress_write_required is True

    assert sum(
        item.duration // timedelta(minutes=1)
        for item in result.proposal.proposed_blocks
    ) == 95

    assert all(
        item.task_id == original.id
        for item in result.proposal.proposed_blocks
    )

    # Completed tasks remain part of authoritative evidence.
    assert result.evidence is not None
    assert result.evidence.current_inputs.tasks == (
        original,
        *completed,
    )

    # Preview must not mutate current academic records.
    assert inputs.snapshot.tasks == (original, *completed)
    assert original.remaining_effort_minutes == 120
    assert all(item.is_complete for item in completed)

    assert reports.calls == [
        (ids.student_id, ids.revision_id)
    ]


@pytest.mark.parametrize(
    "condition",
    [
        "duplicate_completed",
        "missing_historical",
        "unfinished_extra",
    ],
)
def test_completed_task_recovery_preserves_task_set_guards(
    condition,
):
    service, ids, _, reports, inputs = scenario()

    original = inputs.snapshot.tasks[0]

    completed = replace(
        original,
        id=uuid4(),
        remaining_effort_minutes=0,
    )

    if condition == "duplicate_completed":
        tasks = (original, completed, completed)
    elif condition == "missing_historical":
        tasks = (completed,)
    else:
        unfinished = replace(
            completed,
            remaining_effort_minutes=30,
        )
        tasks = (original, unfinished)

    inputs.snapshot.tasks = tasks

    result = preview(service, ids)

    assert result.status is RecoveryProposalStatus.NEEDS_REVIEW
    assert result.review_reasons == (
        "current_tasks_differ_from_historical_generation",
    )

    assert not result.can_propose_blocks
    assert result.proposal is None
    assert reports.calls == []
