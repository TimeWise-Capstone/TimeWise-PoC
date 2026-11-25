"""M9.6.4A: atomic recovery persistence using isolated SQLite.

The scheduling reader is adapted in the fixture because SQLite
does not preserve timezone-aware timestamps like PostgreSQL.
Acceptance, history, reports, effort writes and rollback use
the actual persistence implementation.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

import pytest

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.application.planning.recovery_orchestration import (
    ReadOnlyRecoveryOrchestrationService,
)
from app.application.planning.recovery_proposal_freshness import (
    RecoveryProposalFreshnessError,
)
from app.application.planning.recovery_proposal_token import (
    RecoveryProposalTokenCodec,
    RecoveryProposalTokenError,
    confirmation_scheduling_floor,
)
from app.application.planning.recovery_token_issuance import (
    issue_recovery_preview_token,
)
from app.application.ports.scheduling_inputs_repository import (
    SchedulingSnapshot,
)
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.study_session_report import (
    StudySessionOutcome,
)
from app.domain.planning.time_interval import TimeInterval
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.availability import AvailabilityWindowRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_block import StudyBlockRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionRecord,
)
from app.infrastructure.models.study_session_report import (
    StudySessionReportRecord,
)
from app.infrastructure.orm_base import Base
from app.infrastructure.recovery_acceptance import (
    RecoveryAcceptanceNotFound,
    accept_recovery_for_student,
)
from app.infrastructure.repositories.scheduling_inputs_repository import (
    SqlAlchemySchedulingInputsRepository,
)
from app.infrastructure.repositories.study_plan_repository import (
    SqlAlchemyStudyPlanRepository,
)
from app.infrastructure.repositories.study_plan_revision_reader import (
    SqlAlchemyStudyPlanRevisionReader,
)
from app.infrastructure.repositories.study_session_report_repository import (
    SqlAlchemyStudySessionReportRepository,
)
from app.infrastructure.student_transaction_lock import (
    lock_student_for_update,
)


def at(hour, minute=0):
    return datetime(
        2026, 11, 25, hour, minute,
        tzinfo=timezone.utc,
    )


NOW = at(12)


def utc(value):
    return value.replace(tzinfo=timezone.utc)


@pytest.fixture
def make_case(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)

    # Test-only SQLite input adaptation. Read actual stored task
    # and availability rows, restoring their known UTC timezone.
    def read_inputs(self, student_id):
        records = self._session.scalars(
            select(AcademicTaskRecord).where(
                AcademicTaskRecord.student_id == student_id
            )
        ).all()

        windows = self._session.scalars(
            select(AvailabilityWindowRecord).where(
                AvailabilityWindowRecord.student_id == student_id
            )
        ).all()

        return SchedulingSnapshot(
            tasks=tuple(
                AcademicTask(
                    id=r.id,
                    course_id=r.course_id,
                    title=r.title,
                    due_at=utc(r.due_at),
                    weight_percent=r.weight_percent,
                    estimated_effort_minutes=(
                        r.estimated_effort_minutes
                    ),
                    remaining_effort_minutes=(
                        r.remaining_effort_minutes
                    ),
                    difficulty=r.difficulty,
                    source_assessment_id=r.source_assessment_id,
                )
                for r in records
            ),
            availability=tuple(
                AvailabilityWindow(
                    id=r.id,
                    student_id=student_id,
                    interval=TimeInterval(
                        utc(r.start_at), utc(r.end_at)
                    ),
                )
                for r in windows
            ),
            commitments=(),
        )

    monkeypatch.setattr(
        SqlAlchemySchedulingInputsRepository,
        "load_for_student",
        read_inputs,
    )

    def factory(mode="ready"):
        owner, other, course, task, plan_id = (
            uuid4() for _ in range(5)
        )

        blocks = tuple(
            StudyBlock(
                id=uuid4(),
                student_id=owner,
                task_id=task,
                interval=TimeInterval(at(start), at(end)),
            )
            for start, end in ((9, 10), (13, 14), (14, 15))
        )

        plan = StudyPlan(
            id=plan_id,
            student_id=owner,
            blocks=blocks,
        )

        initial_snapshot = {
            "schema_version": 1,
            "evaluated_at": at(8).isoformat(),
            "priorities": [],
            "allocations": [{
                "task_id": str(task),
                "allocated_minutes": 180,
                "unallocated_minutes": 0,
            }],
        }

        with Session(engine) as session:
            with session.begin():
                session.add_all([
                    StudentRecord(id=owner),
                    StudentRecord(id=other),
                ])
                session.flush()

                session.add(
                    CourseRecord(
                        id=course,
                        student_id=owner,
                        code="M964",
                        name="Recovery Persistence",
                        term="Test",
                    )
                )
                session.flush()

                session.add(
                    AcademicTaskRecord(
                        id=task,
                        student_id=owner,
                        course_id=course,
                        source_assessment_id=None,
                        title="Academic assignment",
                        due_at=at(20),
                        weight_percent=Decimal("30"),
                        estimated_effort_minutes=180,
                        remaining_effort_minutes=180,
                        difficulty=3,
                    )
                )

                windows = (
                    ((at(12), at(18)),)
                    if mode == "ready"
                    else (
                        (at(12), at(12, 16)),
                        (at(13), at(15)),
                    )
                )

                for start, end in windows:
                    session.add(
                        AvailabilityWindowRecord(
                            id=uuid4(),
                            student_id=owner,
                            start_at=start,
                            end_at=end,
                        )
                    )

                session.flush()

                SqlAlchemyStudyPlanRepository(
                    session
                ).save_for_student(
                    owner,
                    plan,
                    result_snapshot=initial_snapshot,
                )

                reader = SqlAlchemyStudyPlanRevisionReader(
                    session
                )

                source = reader.get_latest_for_plan(
                    owner, plan_id
                )

                SqlAlchemyStudySessionReportRepository(
                    session
                ).save_for_student(
                    owner,
                    revision_id=source.revision_id,
                    block_id=blocks[0].id,
                    outcome=(
                        StudySessionOutcome.PARTIALLY_COMPLETED
                    ),
                    completed_minutes=30,
                    reported_at=at(11),
                )

        codec = RecoveryProposalTokenCodec(bytes(range(32)))

        with Session(engine) as session:
            with session.begin():
                assert lock_student_for_update(session, owner)

                service = ReadOnlyRecoveryOrchestrationService(
                    SqlAlchemyStudyPlanRevisionReader(session),
                    SqlAlchemyStudySessionReportRepository(session),
                    SqlAlchemySchedulingInputsRepository(session),
                )

                preview = service.preview_for_student(
                    student_id=owner,
                    revision_id=source.revision_id,
                    proposal_id=uuid4(),
                    evaluated_at=NOW,
                    scheduling_not_before=(
                        confirmation_scheduling_floor(NOW)
                    ),
                )

                assert preview.status.value == mode

                token = issue_recovery_preview_token(
                    preview,
                    codec=codec,
                    student_id=owner,
                    source_revision_id=source.revision_id,
                    now=NOW + timedelta(seconds=1),
                )

                assert isinstance(token, str)

        return SimpleNamespace(
            engine=engine,
            owner=owner,
            other=other,
            task=task,
            plan=plan,
            source=source,
            preview=preview,
            token=token,
            codec=codec,
        )

    try:
        yield factory
    finally:
        engine.dispose()


def accept(case, **overrides):
    arguments = {
        "student_id": case.owner,
        "source_revision_id": case.source.revision_id,
        "token": case.token,
        "confirmed": True,
        "codec": case.codec,
        "clock": lambda: NOW + timedelta(seconds=2),
    }

    arguments.update(overrides)

    with Session(case.engine) as session:
        return accept_recovery_for_student(
            session,
            **arguments,
        )


def state(case):
    with Session(case.engine) as session:
        task = session.get(
            AcademicTaskRecord, case.task
        )

        current = session.get(
            StudyPlanRecord, case.plan.id
        )

        revisions = session.scalars(
            select(StudyPlanRevisionRecord)
            .where(
                StudyPlanRevisionRecord.plan_id
                == case.plan.id
            )
            .order_by(
                StudyPlanRevisionRecord.revision_number
            )
        ).all()

        blocks = session.scalars(
            select(StudyBlockRecord)
            .where(
                StudyBlockRecord.plan_id == case.plan.id
            )
            .order_by(
                StudyBlockRecord.start_at,
                StudyBlockRecord.id,
            )
        ).all()

        reports = session.scalars(
            select(StudySessionReportRecord)
        ).all()

        return {
            "remaining": task.remaining_effort_minutes,
            "title": task.title,
            "snapshot": current.result_snapshot,
            "revisions": [
                (r.id, r.result_snapshot)
                for r in revisions
            ],
            "blocks": [
                (r.id, r.task_id, r.start_at, r.end_at)
                for r in blocks
            ],
            "reports": [
                (
                    r.revision_id,
                    r.block_id,
                    r.completed_minutes,
                )
                for r in reports
            ],
        }


@pytest.mark.parametrize(
    "mode,scheduled,shortage",
    [
        ("ready", 150, 0),
        ("partial", 130, 20),
    ],
)
def test_atomic_acceptance_persists_complete_plan(
    make_case, mode, scheduled, shortage
):
    case = make_case(mode)
    before = state(case)

    accepted = accept(case)

    after = state(case)

    assert before["remaining"] == 180
    assert after["remaining"] == 150

    assert accepted.revision_number == 2
    assert accepted.plan.id == case.plan.id
    assert accepted.plan.student_id == case.owner

    assert accepted.plan.total_duration == timedelta(
        minutes=scheduled
    )

    assert set(case.plan.blocks[1:]) <= set(
        accepted.plan.blocks
    )

    assert len(after["blocks"]) == len(
        accepted.plan.blocks
    )

    assert len(after["revisions"]) == 2
    assert after["revisions"][0] == before["revisions"][0]
    assert after["reports"] == before["reports"]

    snapshot = after["snapshot"]

    assert snapshot == accepted.result_snapshot

    assert snapshot["allocations"] == [{
        "task_id": str(case.task),
        "allocated_minutes": scheduled,
        "unallocated_minutes": shortage,
    }]

    lineage = snapshot["recovery_acceptance"]

    assert lineage["source_revision_id"] == str(
        case.source.revision_id
    )

    assert lineage["receipt"]["token_sha256"] == (
        sha256(case.token.encode()).hexdigest()
    )

    assert case.token not in str(snapshot)


def test_exact_retry_after_expiration_does_not_write_again(
    make_case,
):
    case = make_case()

    first = accept(case)
    saved = state(case)

    retry = accept(
        case,
        clock=lambda: NOW + timedelta(hours=1),
    )

    assert retry == first
    assert state(case) == saved
    assert saved["remaining"] == 150
    assert len(saved["revisions"]) == 2


def test_acceptance_rolls_back_after_plan_write_failure(
    make_case, monkeypatch,
):
    case = make_case()
    before = state(case)

    original_save = (
        SqlAlchemyStudyPlanRepository.save_for_student
    )

    def fail_after_save(self, *args, **kwargs):
        original_save(self, *args, **kwargs)
        raise RuntimeError("Injected persistence failure")

    monkeypatch.setattr(
        SqlAlchemyStudyPlanRepository,
        "save_for_student",
        fail_after_save,
    )

    with pytest.raises(
        RuntimeError,
        match="Injected persistence failure",
    ):
        accept(case)

    assert state(case) == before


def test_changed_task_invalidates_acceptance(make_case):
    case = make_case()

    with Session(case.engine) as session:
        with session.begin():
            assert lock_student_for_update(
                session, case.owner
            )

            record = session.get(
                AcademicTaskRecord, case.task
            )

            record.title = "Changed academic assignment"

    before = state(case)

    with pytest.raises(RecoveryProposalFreshnessError):
        accept(case)

    assert state(case) == before


def test_foreign_student_cannot_accept(make_case):
    case = make_case()
    before = state(case)

    with pytest.raises(RecoveryAcceptanceNotFound):
        accept(case, student_id=case.other)

    assert state(case) == before


def test_explicit_confirmation_is_required(make_case):
    case = make_case()
    before = state(case)

    with pytest.raises(
        ValueError, match="Explicit recovery confirmation"
    ):
        accept(case, confirmed=False)

    assert state(case) == before


def test_expiration_after_preparation_prevents_writes(
    make_case,
):
    case = make_case()
    before = state(case)

    instants = iter((
        NOW + timedelta(seconds=2),
        NOW + timedelta(seconds=3),
        NOW + timedelta(minutes=5),
    ))

    with pytest.raises(RecoveryProposalTokenError):
        accept(
            case,
            clock=lambda: next(instants),
        )

    assert state(case) == before


def submit_session(
    case, revision_id, block_id, *,
    completed, outcome, reported_at,
):
    with Session(case.engine) as session:
        with session.begin():
            assert lock_student_for_update(session, case.owner)

            return SqlAlchemyStudySessionReportRepository(
                session
            ).save_for_student(
                case.owner,
                revision_id=revision_id,
                block_id=block_id,
                outcome=outcome,
                completed_minutes=completed,
                reported_at=reported_at,
            )


def read_reports(case, revision_id):
    with Session(case.engine) as session:
        return SqlAlchemyStudySessionReportRepository(
            session
        ).list_for_revision(
            case.owner, revision_id
        )


@pytest.mark.parametrize("old_first", [True, False])
def test_retained_session_has_one_canonical_report(
    make_case, old_first,
):
    case = make_case()
    accepted = accept(case)

    retained = case.plan.blocks[1]

    revisions = (
        case.source.revision_id,
        accepted.revision_id,
    )

    if not old_first:
        revisions = tuple(reversed(revisions))

    arguments = dict(
        completed=20,
        outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
        reported_at=at(14),
    )

    first = submit_session(
        case, revisions[0], retained.id, **arguments
    )

    retry = submit_session(
        case, revisions[1], retained.id, **arguments
    )

    assert first == retry
    assert first.completed_minutes == 20

    assert read_reports(
        case, accepted.revision_id
    ) == (first,)

    with Session(case.engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(
            session
        )

        for revision_id in revisions:
            assert repository.get_for_student(
                case.owner,
                revision_id=revision_id,
                block_id=retained.id,
            ) == first

        rows = session.scalars(
            select(StudySessionReportRecord).where(
                StudySessionReportRecord.block_id
                == retained.id
            )
        ).all()

        assert len(rows) == 1
        assert rows[0].revision_id == case.source.revision_id


def test_conflicting_retained_report_is_rejected(make_case):
    case = make_case()
    accepted = accept(case)
    retained = case.plan.blocks[1]

    submit_session(
        case,
        accepted.revision_id,
        retained.id,
        completed=20,
        outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
        reported_at=at(14),
    )

    before = state(case)

    with pytest.raises(
        ValueError, match="Conflicting study-session report"
    ):
        submit_session(
            case,
            case.source.revision_id,
            retained.id,
            completed=60,
            outcome=StudySessionOutcome.COMPLETED,
            reported_at=at(14),
        )

    assert state(case) == before


def second_recovery(case, accepted):
    original_ids = {block.id for block in case.plan.blocks}

    new_block = next(
        block for block in accepted.plan.blocks
        if block.id not in original_ids
    )

    submit_session(
        case,
        accepted.revision_id,
        new_block.id,
        completed=0,
        outcome=StudySessionOutcome.MISSED,
        reported_at=at(13),
    )

    # Report the protected block via the OLD revision.
    submit_session(
        case,
        case.source.revision_id,
        case.plan.blocks[1].id,
        completed=20,
        outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
        reported_at=at(14),
    )

    instant = at(14)

    with Session(case.engine) as session:
        with session.begin():
            assert lock_student_for_update(
                session, case.owner
            )

            service = ReadOnlyRecoveryOrchestrationService(
                SqlAlchemyStudyPlanRevisionReader(session),
                SqlAlchemyStudySessionReportRepository(session),
                SqlAlchemySchedulingInputsRepository(session),
            )

            preview = service.preview_for_student(
                student_id=case.owner,
                revision_id=accepted.revision_id,
                proposal_id=uuid4(),
                evaluated_at=instant,
                scheduling_not_before=(
                    confirmation_scheduling_floor(instant)
                ),
            )

            assert preview.status.value == "ready"

            token = issue_recovery_preview_token(
                preview,
                codec=case.codec,
                student_id=case.owner,
                source_revision_id=accepted.revision_id,
                now=instant + timedelta(seconds=1),
            )

            assert isinstance(token, str)

    return accept(
        case,
        source_revision_id=accepted.revision_id,
        token=token,
        clock=lambda: instant + timedelta(seconds=2),
    )


def test_second_persisted_recovery_counts_old_alias_once(
    make_case,
):
    case = make_case()

    first = accept(case)
    second = second_recovery(case, first)

    assert second.revision_number == 3
    assert state(case)["remaining"] == 130
    assert second.plan.total_duration == timedelta(minutes=130)

    # The last original block has survived two acceptances.
    retained = case.plan.blocks[2]

    assert retained in second.plan.blocks

    report = submit_session(
        case,
        second.revision_id,
        retained.id,
        completed=60,
        outcome=StudySessionOutcome.COMPLETED,
        reported_at=at(15),
    )

    # All three aliases resolve to the same canonical report.
    with Session(case.engine) as session:
        repository = SqlAlchemyStudySessionReportRepository(
            session
        )

        for revision_id in (
            case.source.revision_id,
            first.revision_id,
            second.revision_id,
        ):
            assert repository.get_for_student(
                case.owner,
                revision_id=revision_id,
                block_id=retained.id,
            ) == report

        rows = session.scalars(
            select(StudySessionReportRecord).where(
                StudySessionReportRecord.block_id == retained.id
            )
        ).all()

        assert len(rows) == 1
        assert rows[0].revision_id == case.source.revision_id

    assert read_reports(
        case, second.revision_id
    ) == (report,)


def regenerate(case, plan_id):
    from app.application.planning.persistent_planning import (
        PersistentPlanningService,
    )

    with Session(case.engine) as session:
        with session.begin():
            assert lock_student_for_update(
                session, case.owner
            )

            return PersistentPlanningService(
                SqlAlchemySchedulingInputsRepository(session),
                SqlAlchemyStudyPlanRepository(session),
            ).generate_for_student(
                student_id=case.owner,
                plan_id=plan_id,
                evaluated_at=at(15),
            )


@pytest.mark.parametrize("new_plan", [True, False])
def test_regeneration_cannot_discard_reported_recovery_progress(
    make_case, new_plan,
):
    from app.infrastructure.repositories.study_plan_repository import (
        RecoveryProgressPending,
    )

    case = make_case()
    accepted = accept(case)

    submit_session(
        case,
        case.source.revision_id,
        case.plan.blocks[1].id,
        completed=20,
        outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
        reported_at=at(14),
    )

    before = state(case)
    target = uuid4() if new_plan else case.plan.id

    with pytest.raises(
        RecoveryProgressPending, match="Reconcile"
    ):
        regenerate(case, target)

    assert state(case) == before
    assert read_reports(case, accepted.revision_id)


def test_regeneration_preserves_reconciled_effort_and_receipt(
    make_case,
):
    case = make_case()
    first = accept(case)
    second = second_recovery(case, first)

    result = regenerate(case, case.plan.id)

    assert result.allocation.plan.total_duration == (
        timedelta(minutes=130)
    )

    after = state(case)

    assert after["remaining"] == 130
    assert len(after["revisions"]) == 4

    assert after["revisions"][2] == (
        second.revision_id, second.result_snapshot
    )

    assert "recovery_acceptance" not in after["snapshot"]

    # Previously accepted requests remain retryable even after
    # another recovery and ordinary plan regeneration.
    retry = accept(
        case,
        clock=lambda: NOW + timedelta(hours=8),
    )

    assert retry == first
    assert state(case) == after


def test_invalid_retained_lineage_fails_closed(make_case):
    case = make_case()
    accepted = accept(case)

    # Deliberately corrupt only the isolated test database.
    with Session(case.engine) as session:
        with session.begin():
            row = session.get(
                StudyPlanRevisionRecord,
                accepted.revision_id,
            )

            snapshot = dict(row.result_snapshot)
            lineage = dict(snapshot["recovery_acceptance"])
            lineage["source_revision_id"] = str(uuid4())
            snapshot["recovery_acceptance"] = lineage
            row.result_snapshot = snapshot

    before = state(case)

    with pytest.raises(
        RuntimeError, match="Invalid recovery lineage parent"
    ):
        submit_session(
            case,
            accepted.revision_id,
            case.plan.blocks[1].id,
            completed=20,
            outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
            reported_at=at(14),
        )

    assert state(case) == before
