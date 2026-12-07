"""Opt-in real-PostgreSQL integration test for FA2 adaptive recovery.

This test requires a dedicated disposable database.
Never run against the TimeWise development database.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from threading import Event
from time import monotonic, sleep
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from tests.infrastructure._postgres_test_safety import (
    expected_migration_head,
    require_isolated_database,
    require_isolated_url,
)
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.time_interval import TimeInterval
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.availability import AvailabilityWindowRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_block import StudyBlockRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionBlockRecord,
    StudyPlanRevisionRecord,
)
from app.infrastructure.models.study_session_report import (
    StudySessionReportRecord,
)
from app.infrastructure.repositories.scheduling_inputs_writer import (
    SqlAlchemySchedulingInputsWriter,
)
from app.main import create_app
from app.api.v1 import (
    persistent_planning,
    recovery_preview,
    scheduling_inputs,
    session_reporting,
)
from app.application.planning.recovery_orchestration import (
    ReadOnlyRecoveryOrchestrationService,
)
from app.application.planning.recovery_proposal_freshness import (
    RecoveryProposalFreshnessError,
    reconstruct_verified_recovery_proposal,
)
from app.application.planning.recovery_proposal_token import (
    RecoveryProposalTokenError,
)
from app.infrastructure.repositories.scheduling_inputs_repository import (
    SqlAlchemySchedulingInputsRepository,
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
from app.security.recovery_token_config import (
    load_recovery_token_codec,
)


pytestmark = pytest.mark.skipif(
    os.environ.get("TIMEWISE_FA2_RECOVERY_PG_TESTS") != "1",
    reason="Requires explicitly isolated FA2 PostgreSQL environment.",
)


EXPECTED = {
    "drivername": "postgresql+psycopg",
    "host": "127.0.0.1",
    "database": "timewise_fa2_recovery_test",
    "username": "timewise_fa2_test",
}


def assert_isolated(engine):
    """Verify URL, actual connection and migrated empty database."""

    require_isolated_database(engine, "fa2_recovery")

    for key, value in EXPECTED.items():
        assert getattr(engine.url, key) == value, (
            f"Unsafe PostgreSQL target: {key}"
        )

    with engine.connect() as connection:
        database, role = connection.execute(
            text("SELECT current_database(), current_user")
        ).one()

        assert database == EXPECTED["database"]
        assert role == EXPECTED["username"]

        revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()

        assert revision == expected_migration_head()

        required = (
            "students",
            "courses",
            "academic_tasks",
            "study_plans",
            "study_plan_revisions",
            "study_plan_revision_blocks",
            "study_session_reports",
        )

        for table in required:
            count = connection.execute(
                text(f"SELECT COUNT(*) FROM {table}")
            ).scalar_one()

            assert count == 0, (
                f"Test database must initially be empty: {table}"
            )


def read_immutable_state(engine):
    """Read plan and academic data using a fresh SQL connection.

    Session reports are excluded deliberately because inserting the
    student's report is the single intended application mutation.
    """

    tables = (
        "students",
        "courses",
        "academic_tasks",
        "availability_windows",
        "commitments",
        "study_plans",
        "study_blocks",
        "study_plan_revisions",
        "study_plan_revision_blocks",
    )

    with engine.connect() as connection:
        return {
            table: [
                dict(record)
                for record in connection.execute(
                    text(f"SELECT * FROM {table} ORDER BY 1")
                ).mappings().all()
            ]
            for table in tables
        }


def cleanup_fixture(
    engine, student, other, course, task, plan, *, extra_tasks=()
):
    """Remove only the generated test fixture's UUID-scoped rows."""

    revisions = select(StudyPlanRevisionRecord.id).where(
        StudyPlanRevisionRecord.plan_id == plan
    )

    with engine.begin() as connection:
        connection.execute(
            delete(StudySessionReportRecord).where(
                StudySessionReportRecord.revision_id.in_(revisions)
            )
        )

        connection.execute(
            delete(StudyPlanRevisionBlockRecord).where(
                StudyPlanRevisionBlockRecord.revision_id.in_(revisions)
            )
        )

        connection.execute(
            delete(StudyPlanRevisionRecord).where(
                StudyPlanRevisionRecord.plan_id == plan
            )
        )

        connection.execute(
            delete(StudyBlockRecord).where(
                StudyBlockRecord.plan_id == plan
            )
        )

        connection.execute(
            delete(StudyPlanRecord).where(
                StudyPlanRecord.id == plan
            )
        )

        connection.execute(
            delete(AvailabilityWindowRecord).where(
                AvailabilityWindowRecord.student_id == student
            )
        )

        connection.execute(
            delete(AcademicTaskRecord).where(
                AcademicTaskRecord.id.in_((task, *extra_tasks))
            )
        )

        connection.execute(
            delete(CourseRecord).where(
                CourseRecord.id == course
            )
        )

        connection.execute(
            delete(StudentRecord).where(
                StudentRecord.id.in_((student, other))
            )
        )


def run_serialized_http_pair(
    *,
    monkeypatch,
    engine,
    student_id,
    owner_module,
    waiter_module,
    owner_request,
    waiter_request,
    label,
):
    """Observe actual PostgreSQL blocking between real HTTP endpoints.

    Instrument only the lock boundary. Both endpoint implementations,
    database transactions, repositories and SQL locks remain real.
    """

    assert owner_module is not waiter_module

    owner_locked = Event()
    release_owner = Event()

    owner_pids = Queue(maxsize=1)
    waiter_pids = Queue(maxsize=1)

    real_owner_lock = owner_module.lock_student_for_update
    real_waiter_lock = waiter_module.lock_student_for_update

    assert real_owner_lock is lock_student_for_update
    assert real_waiter_lock is lock_student_for_update

    def prepare_transaction(session):
        assert session.in_transaction()

        session.execute(
            text("SET LOCAL lock_timeout = '20s'")
        )

        session.execute(
            text("SET LOCAL statement_timeout = '25s'")
        )

        return session.scalar(
            text("SELECT pg_backend_pid()")
        )

    def observed_owner_lock(session, requested_student):
        assert requested_student == student_id

        pid = prepare_transaction(session)

        result = real_owner_lock(
            session,
            requested_student,
        )

        assert result is True

        owner_pids.put(pid, timeout=2)
        owner_locked.set()

        assert release_owner.wait(timeout=15), (
            "Timed out waiting to release owning transaction."
        )

        return result

    def observed_waiter_lock(session, requested_student):
        assert requested_student == student_id

        pid = prepare_transaction(session)

        waiter_pids.put(pid, timeout=2)

        # This executes the real PostgreSQL FOR UPDATE.
        return real_waiter_lock(
            session,
            requested_student,
        )

    with monkeypatch.context() as patch:
        patch.setattr(
            owner_module,
            "lock_student_for_update",
            observed_owner_lock,
        )

        patch.setattr(
            waiter_module,
            "lock_student_for_update",
            observed_waiter_lock,
        )

        with ThreadPoolExecutor(max_workers=2) as executor:
            owner_future = executor.submit(owner_request)

            try:
                assert owner_locked.wait(timeout=8), (
                    "Owning endpoint did not acquire its student lock."
                )

                owner_pid = owner_pids.get(timeout=2)

                waiter_future = executor.submit(
                    waiter_request
                )

                waiter_pid = waiter_pids.get(timeout=8)

                assert owner_pid != waiter_pid

                deadline = monotonic() + 5
                observed = False

                with engine.connect() as observer:
                    observer.execute(
                        text(
                            "SET LOCAL statement_timeout = '2s'"
                        )
                    )

                    while monotonic() < deadline:
                        observed = observer.scalar(
                            text(
                                "SELECT :owner = ANY("
                                "pg_blocking_pids(:waiter))"
                            ),
                            {
                                "owner": owner_pid,
                                "waiter": waiter_pid,
                            },
                        )

                        if observed:
                            break

                        assert not waiter_future.done(), (
                            "Waiting endpoint completed before "
                            "the expected lock was released."
                        )

                        sleep(0.025)

                assert observed, (
                    "PostgreSQL did not confirm the expected "
                    "cross-endpoint blocking relationship."
                )

                assert not owner_future.done()
                assert not waiter_future.done()

                print(
                    f"PASS: {label}: PostgreSQL blocking observed "
                    f"(owner={owner_pid}, waiter={waiter_pid})."
                )

            finally:
                # Always release the owner, even when an assertion
                # fails, before the executor joins its workers.
                release_owner.set()

            owner_response = owner_future.result(timeout=30)
            waiter_response = waiter_future.result(timeout=30)

    assert owner_response.status_code == 200, (
        f"{label}: owning endpoint returned "
        f"{owner_response.status_code}"
    )

    assert waiter_response.status_code == 200, (
        f"{label}: waiting endpoint returned "
        f"{waiter_response.status_code}"
    )

    print(
        f"PASS: {label}: both endpoints completed "
        "after transaction serialization."
    )

    return owner_response, waiter_response


@pytest.mark.parametrize(
    "signed,concurrency",
    [
        (False, None),
        (True, None),
        (True, "report_first"),
        (True, "preview_first"),
        (True, "task_first"),
        (True, "generation_first"),
    ],
    ids=[
        "unsigned",
        "signed",
        "report-first",
        "preview-first",
        "task-first",
        "generation-first",
    ],
)
def test_authenticated_reporting_and_recovery_on_postgresql(
    monkeypatch,
    signed,
    concurrency,
):
    """Verify the full authenticated report-to-preview workflow."""

    url_text = os.environ.get(
        "TIMEWISE_FA2_RECOVERY_TEST_DATABASE_URL",
        "",
    )

    assert url_text, "Isolated test database URL is required."

    parsed = make_url(url_text)
    require_isolated_url(parsed, "fa2_recovery")

    for key, value in EXPECTED.items():
        assert getattr(parsed, key) == value, (
            f"Unsafe test database URL: {key}"
        )

    engine = create_engine(parsed, pool_pre_ping=True)

    try:
        # All identity and migration checks run before SQL writes.
        assert_isolated(engine)

        print(
            "PASS: Isolated database, migration and empty tables verified."
        )

        student, other, course, task, plan = (
            uuid4() for _ in range(5)
        )

        past_availability = uuid4()
        future_availability = uuid4()

        now = datetime.now(timezone.utc).replace(
            second=0,
            microsecond=0,
        )

        initial_evaluation = now - timedelta(hours=4)
        # Preserve the original unsigned scenario. Signed
        # recovery must not use a future evaluation timestamp.
        recovery_evaluation = (
            now if signed else now + timedelta(minutes=5)
        )
        report_time = now - timedelta(minutes=1)

        token = secrets.token_urlsafe(48)
        headers = {"Authorization": f"Bearer {token}"}

        # Ephemeral test key only; never printed or persisted.
        if signed:
            monkeypatch.setenv(
                "TIMEWISE_RECOVERY_SIGNING_KEY_HEX",
                secrets.token_hex(32),
            )
        else:
            monkeypatch.delenv(
                "TIMEWISE_RECOVERY_SIGNING_KEY_HEX",
                raising=False,
            )

        monkeypatch.setenv("TIMEWISE_DATABASE_URL", url_text)
        monkeypatch.setenv(
            "TIMEWISE_ENVIRONMENT",
            "development",
        )
        monkeypatch.setenv(
            "TIMEWISE_AUTH_MODE",
            "local-demo",
        )
        monkeypatch.setenv(
            "TIMEWISE_DEMO_STUDENT_ID",
            str(student),
        )
        monkeypatch.setenv(
            "TIMEWISE_DEMO_TOKEN",
            token,
        )

        try:
            # ------------------------------------------------
            # A. Seed a real student and scheduling inputs
            # ------------------------------------------------

            with engine.begin() as connection:
                with Session(bind=connection) as session:
                    session.add_all([
                        StudentRecord(id=student),
                        StudentRecord(id=other),
                    ])
                    session.flush()

                    session.add(
                        CourseRecord(
                            id=course,
                            student_id=student,
                            code="FA2PG901",
                            name="Isolated Adaptive Recovery",
                            term="Test Term",
                        )
                    )
                    session.flush()

                    writer = SqlAlchemySchedulingInputsWriter(
                        session
                    )

                    writer.save_task_for_student(
                        student,
                        AcademicTask(
                            id=task,
                            course_id=course,
                            title="Recover a study session",
                            due_at=now + timedelta(days=2),
                            weight_percent=Decimal("25"),
                            estimated_effort_minutes=180,
                            remaining_effort_minutes=180,
                            difficulty=3,
                        ),
                    )

                    writer.save_availability_for_student(
                        student,
                        AvailabilityWindow(
                            id=past_availability,
                            student_id=student,
                            interval=TimeInterval(
                                now - timedelta(hours=2),
                                now - timedelta(hours=1),
                            ),
                        ),
                    )

                    writer.save_availability_for_student(
                        student,
                        AvailabilityWindow(
                            id=future_availability,
                            student_id=student,
                            interval=TimeInterval(
                                now + timedelta(hours=1),
                                now + timedelta(hours=5),
                            ),
                        ),
                    )

            print("PASS: Academic inputs persisted in PostgreSQL.")

            # ------------------------------------------------
            # B. Generate an authenticated, persisted plan
            # ------------------------------------------------

            with TestClient(create_app()) as client:
                plan_path = (
                    f"/api/v1/planning/plans/{plan}"
                )

                unauthenticated = client.get(plan_path)

                assert unauthenticated.status_code == 401

                generation = client.put(
                    plan_path,
                    headers=headers,
                    json={
                        "evaluated_at":
                            initial_evaluation.isoformat(),
                    },
                )

                assert generation.status_code == 200, (
                    generation.text
                )

                generated = generation.json()

                assert generated["plan_id"] == str(plan)
                assert generated["total_scheduled_minutes"] == 180

                blocks = generated["blocks"]

                assert len(blocks) == 3, blocks

                past = [
                    block
                    for block in blocks
                    if datetime.fromisoformat(
                        block["interval"]["end_at"]
                    ) <= now
                ]

                future = [
                    block
                    for block in blocks
                    if datetime.fromisoformat(
                        block["interval"]["start_at"]
                    ) > now
                ]

                assert len(past) == 1, blocks
                assert len(future) == 2, blocks

                print(
                    "PASS: Authenticated generation saved "
                    "three study blocks."
                )

                # --------------------------------------------
                # C. Retrieve the historical revision
                # --------------------------------------------

                revisions_response = client.get(
                    f"{plan_path}/revisions",
                    headers=headers,
                )

                assert revisions_response.status_code == 200, (
                    revisions_response.text
                )

                revisions = revisions_response.json()["revisions"]

                assert len(revisions) == 1

                revision_id = revisions[0]["revision_id"]

                assert revisions[0]["revision_number"] == 1

                immutable_before = read_immutable_state(
                    engine
                )

                preview_path = (
                    "/api/v1/planning/revisions/"
                    f"{revision_id}/recovery/preview"
                )

                preview_request = {
                    "evaluated_at":
                        recovery_evaluation.isoformat(),
                    "max_block_minutes": 60,
                }

                # --------------------------------------------
                # D. Unreported past session needs review
                # --------------------------------------------

                before_report = client.post(
                    preview_path,
                    headers=headers,
                    json=preview_request,
                )

                assert before_report.status_code == 200, (
                    before_report.text
                )

                initial_preview = before_report.json()

                assert initial_preview["proposal_token"] is None
                assert before_report.headers["Cache-Control"] == "no-store"

                assert initial_preview["status"] == "needs_review"
                assert initial_preview["can_propose_blocks"] is False
                assert not initial_preview["proposed_blocks"]
                assert initial_preview["review_reasons"]

                assert (
                    read_immutable_state(engine)
                    == immutable_before
                )

                print(
                    "PASS: Unreported past session requires "
                    "review without modifying the plan."
                )

                # --------------------------------------------
                # E. Submit a partial-session progress report
                # --------------------------------------------

                block_id = past[0]["id"]

                report_path = (
                    "/api/v1/planning/revisions/"
                    f"{revision_id}/blocks/{block_id}/report"
                )

                payload = {
                    "outcome": "partially_completed",
                    "completed_minutes": 30,
                    "reported_at": report_time.isoformat(),
                }

                if concurrency == "report_first":
                    saved, concurrent_preview = (
                        run_serialized_http_pair(
                            monkeypatch=monkeypatch,
                            engine=engine,
                            student_id=student,
                            owner_module=session_reporting,
                            waiter_module=recovery_preview,
                            owner_request=lambda: client.put(
                                report_path,
                                headers=headers,
                                json=payload,
                            ),
                            waiter_request=lambda: client.post(
                                preview_path,
                                headers=headers,
                                json=preview_request,
                            ),
                            label="report-first",
                        )
                    )

                    observed_preview = concurrent_preview.json()

                    assert observed_preview["status"] == "ready"

                    assert isinstance(
                        observed_preview["proposal_token"], str
                    )

                    assert sum(
                        block["duration_minutes"]
                        for block in observed_preview["proposed_blocks"]
                    ) == 30

                    assert (
                        len(observed_preview["protected_blocks"])
                        == 2
                    )

                    print(
                        "PASS: report-first: waiting preview "
                        "observed committed partial progress."
                    )

                else:
                    saved = client.put(
                        report_path,
                        headers=headers,
                        json=payload,
                    )

                assert saved.status_code == 200, saved.text

                assert saved.json()["planned_minutes"] == 60
                assert saved.json()["completed_minutes"] == 30
                assert saved.json()["unfinished_minutes"] == 30

                assert (
                    read_immutable_state(engine)
                    == immutable_before
                )

                # Independently reload from PostgreSQL.
                with Session(engine) as fresh_session:
                    stored = fresh_session.get(
                        StudySessionReportRecord,
                        (UUID(revision_id), UUID(block_id)),
                    )

                    assert stored is not None
                    assert stored.completed_minutes == 30

                retrieved = client.get(
                    report_path,
                    headers=headers,
                )

                assert retrieved.status_code == 200
                assert (
                    retrieved.json()["completed_minutes"]
                    == 30
                )

                report_listing = client.get(
                    (
                        "/api/v1/planning/revisions/"
                        f"{revision_id}/reports"
                    ),
                    headers=headers,
                )

                assert report_listing.status_code == 200

                assert (
                    len(report_listing.json()["reports"])
                    == 1
                )

                print(
                    "PASS: Partial report committed and "
                    "retrieved through a new database session."
                )

                # --------------------------------------------
                # F. Test idempotence and conflict protection
                # --------------------------------------------

                repeated = client.put(
                    report_path,
                    headers=headers,
                    json=payload,
                )

                assert repeated.status_code == 200
                assert repeated.json() == saved.json()

                conflict = client.put(
                    report_path,
                    headers=headers,
                    json={
                        **payload,
                        "outcome": "completed",
                        "completed_minutes": 60,
                    },
                )

                assert conflict.status_code == 409

                with engine.connect() as connection:
                    count = connection.execute(
                        text(
                            "SELECT COUNT(*) "
                            "FROM study_session_reports"
                        )
                    ).scalar_one()

                assert count == 1

                print(
                    "PASS: Exact retry is idempotent; "
                    "conflicting retry rejected."
                )

                # --------------------------------------------
                # G. Calculate recovery from persisted progress
                # --------------------------------------------

                recovered = client.post(
                    preview_path,
                    headers=headers,
                    json=preview_request,
                )

                assert recovered.status_code == 200, (
                    recovered.text
                )

                recovery = recovered.json()

                assert recovered.headers["Cache-Control"] == "no-store"

                if signed:
                    assert isinstance(
                        recovery["proposal_token"], str
                    )
                    assert recovery["proposal_token"]
                else:
                    assert recovery["proposal_token"] is None

                assert recovery["status"] == "ready", recovery
                assert recovery["can_propose_blocks"] is True
                assert recovery["source_revision_id"] == revision_id
                assert recovery["source_plan_id"] == str(plan)
                assert recovery["unallocated_minutes"] == 0

                protected_ids = {
                    block["id"]
                    for block in recovery["protected_blocks"]
                }

                future_ids = {
                    block["id"]
                    for block in future
                }

                assert protected_ids == future_ids

                proposed_minutes = sum(
                    block["duration_minutes"]
                    for block in recovery["proposed_blocks"]
                )

                assert proposed_minutes == 30, recovery

                allocated_minutes = sum(
                    allocation["allocated_minutes"]
                    for allocation in recovery["allocations"]
                )

                assert allocated_minutes == proposed_minutes

                assert recovery["priorities"]
                assert recovery["task_balances"]

                assert (
                    read_immutable_state(engine)
                    == immutable_before
                )

                # A second preview must still be non-mutating.
                again = client.post(
                    preview_path,
                    headers=headers,
                    json=preview_request,
                )

                assert again.status_code == 200

                assert (
                    read_immutable_state(engine)
                    == immutable_before
                )

                print(
                    "PASS: Recovery proposes 30 minutes "
                    "and protects two future sessions."
                )

                print(
                    "PASS: Repeated previews do not modify "
                    "the saved plan, tasks, or revision history."
                )

                # --------------------------------------------
                # G.1. Authenticated reconstruction and freshness
                # --------------------------------------------

                if signed:
                    proposal_token = recovery["proposal_token"]

                    codec = load_recovery_token_codec()
                    assert codec is not None

                    revision_uuid = UUID(revision_id)

                    def reconstruct(authenticated_student=student):
                        with Session(engine) as verification_session:
                            with verification_session.begin():
                                assert lock_student_for_update(
                                    verification_session,
                                    authenticated_student,
                                )

                                service = (
                                    ReadOnlyRecoveryOrchestrationService(
                                        SqlAlchemyStudyPlanRevisionReader(
                                            verification_session
                                        ),
                                        SqlAlchemyStudySessionReportRepository(
                                            verification_session
                                        ),
                                        SqlAlchemySchedulingInputsRepository(
                                            verification_session
                                        ),
                                    )
                                )

                                return reconstruct_verified_recovery_proposal(
                                    proposal_token,
                                    codec=codec,
                                    service=service,
                                    student_id=authenticated_student,
                                    source_revision_id=revision_uuid,
                                    clock=lambda: datetime.now(timezone.utc),
                                )

                    def read_reports():
                        with engine.connect() as connection:
                            return [
                                dict(row)
                                for row in connection.execute(
                                    text(
                                        "SELECT * FROM "
                                        "study_session_reports ORDER BY "
                                        "revision_id, block_id"
                                    )
                                ).mappings().all()
                            ]

                    reports_before = read_reports()

                    verified = reconstruct()

                    assert verified.claims.binding.student_id == student
                    assert verified.claims.binding.plan_id == plan

                    assert (
                        verified.claims.binding.source_revision_id
                        == revision_uuid
                    )

                    assert (
                        str(verified.proposal.proposal_id)
                        == recovery["proposal_id"]
                    )

                    assert verified.proposal.status.value == "ready"

                    assert {
                        str(block.id)
                        for block in verified.proposal.proposed_blocks
                    } == {
                        block["id"]
                        for block in recovery["proposed_blocks"]
                    }

                    assert (
                        read_immutable_state(engine)
                        == immutable_before
                    )

                    assert read_reports() == reports_before

                    print(
                        "PASS: Signed HTTP proposal reconstructed "
                        "from actual PostgreSQL evidence."
                    )

                    with pytest.raises(RecoveryProposalTokenError):
                        reconstruct(other)

                    assert (
                        read_immutable_state(engine)
                        == immutable_before
                    )

                    assert read_reports() == reports_before

                    print(
                        "PASS: Foreign student cannot authenticate "
                        "the signed recovery proposal."
                    )

                    # Change one material evidence field using the
                    # actual authenticated scheduling-input endpoint.
                    task_list = client.get(
                        "/api/v1/scheduling-inputs/tasks",
                        headers=headers,
                    )

                    assert task_list.status_code == 200

                    task_payload = next(
                        item
                        for item in task_list.json()
                        if item["id"] == str(task)
                    )

                    task_payload.pop("id")
                    task_payload["title"] = (
                        "Updated recovery evidence"
                    )

                    concurrent_token = None

                    if concurrency in (
                        "preview_first",
                        "task_first",
                    ):
                        def update_request():
                            return client.put(
                                f"/api/v1/scheduling-inputs/tasks/{task}",
                                headers=headers,
                                json=task_payload,
                            )

                        def recovery_request():
                            return client.post(
                                preview_path,
                                headers=headers,
                                json=preview_request,
                            )

                        if concurrency == "preview_first":
                            concurrent_preview, update = (
                                run_serialized_http_pair(
                                    monkeypatch=monkeypatch,
                                    engine=engine,
                                    student_id=student,
                                    owner_module=recovery_preview,
                                    waiter_module=scheduling_inputs,
                                    owner_request=recovery_request,
                                    waiter_request=update_request,
                                    label="preview-first",
                                )
                            )

                        else:
                            update, concurrent_preview = (
                                run_serialized_http_pair(
                                    monkeypatch=monkeypatch,
                                    engine=engine,
                                    student_id=student,
                                    owner_module=scheduling_inputs,
                                    waiter_module=recovery_preview,
                                    owner_request=update_request,
                                    waiter_request=recovery_request,
                                    label="task-first",
                                )
                            )

                        observed = concurrent_preview.json()

                        assert observed["status"] == "ready"

                        concurrent_token = observed["proposal_token"]

                        assert isinstance(concurrent_token, str)

                        instant = datetime.now(timezone.utc)

                        original_claims = codec.verify(
                            proposal_token,
                            student_id=student,
                            source_revision_id=revision_uuid,
                            now=instant,
                        )

                        concurrent_claims = codec.verify(
                            concurrent_token,
                            student_id=student,
                            source_revision_id=revision_uuid,
                            now=instant,
                        )

                        original_fingerprint = (
                            original_claims.binding.evidence_fingerprint
                        )

                        concurrent_fingerprint = (
                            concurrent_claims.binding.evidence_fingerprint
                        )

                        if concurrency == "preview_first":
                            assert (
                                concurrent_fingerprint
                                == original_fingerprint
                            )

                            print(
                                "PASS: preview-first: signed proposal "
                                "bound pre-update evidence."
                            )

                        else:
                            assert (
                                concurrent_fingerprint
                                != original_fingerprint
                            )

                            print(
                                "PASS: task-first: signed proposal "
                                "bound committed updated evidence."
                            )

                    else:
                        update = client.put(
                            f"/api/v1/scheduling-inputs/tasks/{task}",
                            headers=headers,
                            json=task_payload,
                        )

                    assert update.status_code == 200

                    assert (
                        update.json()["title"]
                        == "Updated recovery evidence"
                    )

                    changed_state = read_immutable_state(engine)

                    assert (
                        changed_state["academic_tasks"]
                        != immutable_before["academic_tasks"]
                    )

                    for table, rows in immutable_before.items():
                        if table != "academic_tasks":
                            assert changed_state[table] == rows

                    with pytest.raises(
                        RecoveryProposalFreshnessError
                    ) as failure:
                        reconstruct()

                    assert (
                        failure.value.reason
                        == "evidence_fingerprint_changed"
                    )

                    assert (
                        read_immutable_state(engine)
                        == changed_state
                    )

                    assert read_reports() == reports_before

                    print(
                        "PASS: Committed HTTP task update invalidates "
                        "the authenticated proposal."
                    )

                    print(
                        "PASS: Freshness rejection preserves saved "
                        "plan, revisions and session reports."
                    )

                    if concurrent_token is not None:
                        proposal_token = concurrent_token

                        if concurrency == "preview_first":
                            with pytest.raises(
                                RecoveryProposalFreshnessError
                            ) as concurrent_failure:
                                reconstruct()

                            assert (
                                concurrent_failure.value.reason
                                == "evidence_fingerprint_changed"
                            )

                            print(
                                "PASS: preview-first: subsequent "
                                "committed update invalidated token."
                            )

                        else:
                            concurrent_verified = reconstruct()

                            assert (
                                concurrent_verified.claims.binding
                                .evidence_fingerprint
                                == concurrent_fingerprint
                            )

                            print(
                                "PASS: task-first: concurrent preview "
                                "reconstructs committed evidence."
                            )

                        assert (
                            read_immutable_state(engine)
                            == changed_state
                        )

                        assert read_reports() == reports_before

                    # A refreshed preview must remain available and
                    # bind the updated evidence.
                    refreshed = client.post(
                        preview_path,
                        headers=headers,
                        json=preview_request,
                    )

                    assert refreshed.status_code == 200

                    refreshed_payload = refreshed.json()

                    assert refreshed_payload["status"] == "ready"

                    assert isinstance(
                        refreshed_payload["proposal_token"], str
                    )

                    assert (
                        refreshed_payload["proposal_id"]
                        != recovery["proposal_id"]
                    )

                    proposal_token = (
                        refreshed_payload["proposal_token"]
                    )

                    verified_refreshed = reconstruct()

                    assert (
                        str(verified_refreshed.proposal.proposal_id)
                        == refreshed_payload["proposal_id"]
                    )

                    assert (
                        read_immutable_state(engine)
                        == changed_state
                    )

                    assert read_reports() == reports_before

                    print(
                        "PASS: Refreshed proposal authenticates "
                        "the updated PostgreSQL evidence."
                    )

                # --------------------------------------------
                # H. Student ownership isolation
                # --------------------------------------------

                monkeypatch.setenv(
                    "TIMEWISE_DEMO_STUDENT_ID",
                    str(other),
                )

                foreign_report = client.get(
                    report_path,
                    headers=headers,
                )

                foreign_preview = client.post(
                    preview_path,
                    headers=headers,
                    json=preview_request,
                )

                assert foreign_report.status_code == 404
                assert foreign_preview.status_code == 404

                monkeypatch.setenv(
                    "TIMEWISE_DEMO_STUDENT_ID",
                    str(student),
                )

                print(
                    "PASS: Foreign student cannot read "
                    "reports or recovery proposals."
                )

                if concurrency == "generation_first":
                    # Run after the original revision, reporting,
                    # freshness and ownership assertions.
                    old_state = read_immutable_state(engine)
                    old_reports = read_reports()

                    regenerated, waiting_preview = (
                        run_serialized_http_pair(
                            monkeypatch=monkeypatch,
                            engine=engine,
                            student_id=student,
                            owner_module=persistent_planning,
                            waiter_module=recovery_preview,
                            owner_request=lambda: client.put(
                                plan_path,
                                headers=headers,
                                json={
                                    "evaluated_at":
                                        initial_evaluation.isoformat(),
                                },
                            ),
                            waiter_request=lambda: client.post(
                                preview_path,
                                headers=headers,
                                json=preview_request,
                            ),
                            label="generation-first",
                        )
                    )

                    assert regenerated.json()["plan_id"] == str(plan)

                    waiting_payload = waiting_preview.json()

                    assert waiting_payload["status"] == "needs_review"
                    assert waiting_payload["can_propose_blocks"] is False
                    assert waiting_payload["proposal_token"] is None
                    assert not waiting_payload["proposed_blocks"]
                    assert waiting_payload["review_reasons"]

                    revisions_response = client.get(
                        f"{plan_path}/revisions",
                        headers=headers,
                    )

                    assert revisions_response.status_code == 200

                    revisions = revisions_response.json()["revisions"]

                    assert {
                        item["revision_number"]
                        for item in revisions
                    } == {1, 2}

                    assert len(revisions) == 2

                    latest = next(
                        item
                        for item in revisions
                        if item["revision_number"] == 2
                    )

                    assert latest["revision_id"] != revision_id

                    with pytest.raises(
                        RecoveryProposalFreshnessError
                    ) as old_failure:
                        reconstruct()

                    assert (
                        old_failure.value.reason
                        == "source_revision_no_longer_eligible"
                    )

                    new_state = read_immutable_state(engine)

                    for table in (
                        "students",
                        "courses",
                        "academic_tasks",
                        "availability_windows",
                        "commitments",
                    ):
                        assert new_state[table] == old_state[table]

                    assert read_reports() == old_reports

                    # Confirm the original immutable revision remains
                    # present despite replacement of the current plan.
                    previous_revision = next(
                        row
                        for row in old_state["study_plan_revisions"]
                        if str(row["id"]) == revision_id
                    )

                    assert (
                        previous_revision
                        in new_state["study_plan_revisions"]
                    )

                    for historical_block in (
                        old_state["study_plan_revision_blocks"]
                    ):
                        assert (
                            historical_block
                            in new_state["study_plan_revision_blocks"]
                        )

                    print(
                        "PASS: generation-first: waiting preview "
                        "rejected the superseded revision."
                    )

                    print(
                        "PASS: generation-first: old authenticated "
                        "proposal is no longer eligible."
                    )

                    print(
                        "PASS: generation-first: original revision "
                        "and session reports preserved."
                    )

        finally:
            # Clean only the UUID-scoped fixture.
            cleanup_fixture(
                engine,
                student,
                other,
                course,
                task,
                plan,
            )

            with engine.connect() as connection:
                assert connection.execute(
                    text(
                        "SELECT COUNT(*) "
                        "FROM study_session_reports"
                    )
                ).scalar_one() == 0

                assert connection.execute(
                    text(
                        "SELECT COUNT(*) "
                        "FROM study_plans"
                    )
                ).scalar_one() == 0

                assert connection.execute(
                    text(
                        "SELECT COUNT(*) "
                        "FROM students"
                    )
                ).scalar_one() == 0

            print(
                "PASS: Isolated fixture removed; "
                "migrated database schema retained."
            )

    finally:
        engine.dispose()


@pytest.mark.parametrize(
    "scenario",
    [
        "ready", "partial", "concurrent", "rollback",
        "completed_extra",
    ],
)
def test_recovery_acceptance_on_postgresql(monkeypatch, scenario):
    """Exercise real authenticated acceptance and committed PostgreSQL state."""

    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from app.api.v1 import recovery_preview
    from app.infrastructure.repositories.study_plan_repository import (
        SqlAlchemyStudyPlanRepository,
    )

    url_text = os.environ[
        "TIMEWISE_FA2_RECOVERY_TEST_DATABASE_URL"
    ]

    parsed = make_url(url_text)
    require_isolated_url(parsed, "fa2_recovery")

    for key, value in EXPECTED.items():
        assert getattr(parsed, key) == value

    assert not parsed.query

    engine = create_engine(parsed, pool_pre_ping=True)

    try:
        assert_isolated(engine)

        student, other, course, task, plan = (
            uuid4() for _ in range(5)
        )

        extra_task = (
            uuid4() if scenario == "completed_extra" else None
        )

        past_window = uuid4()
        future_window = uuid4()

        now = datetime.now(timezone.utc).replace(
            second=0, microsecond=0
        )

        clock = {"now": now}

        auth_token = secrets.token_urlsafe(48)
        headers = {"Authorization": f"Bearer {auth_token}"}

        monkeypatch.setenv("TIMEWISE_DATABASE_URL", url_text)
        monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
        monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
        monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(student))
        monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", auth_token)
        monkeypatch.setenv(
            "TIMEWISE_RECOVERY_SIGNING_KEY_HEX",
            secrets.token_hex(32),
        )

        monkeypatch.setattr(
            recovery_preview,
            "recovery_server_now",
            lambda: clock["now"],
        )

        plan_path = f"/api/v1/planning/plans/{plan}"

        def report_path(revision_id, block_id):
            return (
                f"/api/v1/planning/revisions/{revision_id}"
                f"/blocks/{block_id}/report"
            )

        def full_state():
            result = read_immutable_state(engine)

            with engine.connect() as connection:
                result["study_session_reports"] = [
                    dict(row)
                    for row in connection.execute(text(
                        "SELECT * FROM study_session_reports "
                        "ORDER BY revision_id, block_id"
                    )).mappings()
                ]

            return result

        def remaining_effort():
            with Session(engine) as session:
                return session.get(
                    AcademicTaskRecord, task
                ).remaining_effort_minutes

        def signed_preview(client, revision_id, status):
            before = full_state()

            response = client.post(
                f"/api/v1/planning/revisions/{revision_id}/recovery/preview",
                headers=headers,
                json={
                    "evaluated_at": clock["now"].isoformat(),
                    "max_block_minutes": 60,
                    "for_acceptance": True,
                },
            )

            assert response.status_code == 200, response.status_code

            preview = response.json()

            assert preview["status"] == status
            assert preview["can_propose_blocks"] is True
            assert isinstance(preview["proposal_token"], str)
            assert full_state() == before

            return preview

        try:
            # Seed only UUID-scoped test data.
            with engine.begin() as connection:
                with Session(bind=connection) as session:
                    session.add_all([
                        StudentRecord(id=student),
                        StudentRecord(id=other),
                    ])
                    session.flush()

                    session.add(CourseRecord(
                        id=course,
                        student_id=student,
                        code="FA2PG902",
                        name="Isolated Recovery Acceptance",
                        term="Test Term",
                    ))
                    session.flush()

                    writer = SqlAlchemySchedulingInputsWriter(session)

                    writer.save_task_for_student(
                        student,
                        AcademicTask(
                            id=task,
                            course_id=course,
                            title="Recover academic study progress",
                            due_at=now + timedelta(days=2),
                            weight_percent=Decimal("25"),
                            estimated_effort_minutes=180,
                            remaining_effort_minutes=180,
                            difficulty=3,
                        ),
                    )

                    if extra_task is not None:
                        writer.save_task_for_student(
                            student,
                            AcademicTask(
                                id=extra_task,
                                course_id=course,
                                title="Previously completed academic work",
                                due_at=now - timedelta(days=1),
                                weight_percent=Decimal("20"),
                                estimated_effort_minutes=60,
                                remaining_effort_minutes=0,
                                difficulty=2,
                            ),
                        )

                    for identifier, start, end in (
                        (
                            past_window,
                            now - timedelta(hours=2),
                            now - timedelta(hours=1),
                        ),
                        (
                            future_window,
                            now + timedelta(hours=1),
                            now + timedelta(hours=5),
                        ),
                    ):
                        writer.save_availability_for_student(
                            student,
                            AvailabilityWindow(
                                id=identifier,
                                student_id=student,
                                interval=TimeInterval(start, end),
                            ),
                        )

            with TestClient(
                create_app(),
                raise_server_exceptions=False,
            ) as client:

                generation = client.put(
                    plan_path,
                    headers=headers,
                    json={
                        "evaluated_at": (
                            now - timedelta(hours=4)
                        ).isoformat(),
                    },
                )

                assert generation.status_code == 200
                generated = generation.json()

                assert generated["total_scheduled_minutes"] == 180
                assert len(generated["blocks"]) == 3

                if extra_task is not None:
                    assert {
                        item["task_id"]
                        for item in generated["allocations"]
                    } == {str(task)}

                    assert {
                        item["task_id"]
                        for item in generated["priorities"]
                    } == {str(task)}

                    assert {
                        item["task_id"]
                        for item in generated["blocks"]
                    } == {str(task)}

                    print(
                        "PASS: Generation excluded completed task."
                    )

                blocks = sorted(
                    generated["blocks"],
                    key=lambda block: block["interval"]["start_at"],
                )

                past = blocks[0]
                protected = blocks[1:]

                revisions = client.get(
                    f"{plan_path}/revisions",
                    headers=headers,
                )

                assert revisions.status_code == 200

                original_revisions = revisions.json()["revisions"]

                assert len(original_revisions) == 1

                source = original_revisions[0]["revision_id"]

                submitted = client.put(
                    report_path(source, past["id"]),
                    headers=headers,
                    json={
                        "outcome": "partially_completed",
                        "completed_minutes": 30,
                        "reported_at": (
                            now - timedelta(minutes=1)
                        ).isoformat(),
                    },
                )

                assert submitted.status_code == 200
                assert remaining_effort() == 180

                if scenario == "partial":
                    # Preserve both protected hours, but leave
                    # only ten additional minutes for recovery.
                    with Session(engine) as session:
                        with session.begin():
                            assert lock_student_for_update(
                                session, student
                            )

                            SqlAlchemySchedulingInputsWriter(
                                session
                            ).save_availability_for_student(
                                student,
                                AvailabilityWindow(
                                    id=future_window,
                                    student_id=student,
                                    interval=TimeInterval(
                                        now + timedelta(hours=1),
                                        now + timedelta(
                                            hours=3, minutes=10
                                        ),
                                    ),
                                ),
                            )

                expected_status = (
                    "partial" if scenario == "partial"
                    else "ready"
                )

                preview = signed_preview(
                    client, source, expected_status
                )

                assert {
                    block["id"]
                    for block in preview["protected_blocks"]
                } == {
                    block["id"]
                    for block in protected
                }

                accept_path = (
                    f"/api/v1/planning/revisions/{source}"
                    "/recovery/accept"
                )

                body = {
                    "proposal_token": preview["proposal_token"],
                    "confirmed": True,
                }

                if extra_task is not None:
                    tasks_response = client.get(
                        "/api/v1/scheduling-inputs/tasks",
                        headers=headers,
                    )

                    assert tasks_response.status_code == 200

                    completed_record = next(
                        item for item in tasks_response.json()
                        if item["id"] == str(extra_task)
                    )

                    assert completed_record[
                        "remaining_effort_minutes"
                    ] == 0

                    payload = {
                        key: value
                        for key, value in completed_record.items()
                        if key != "id"
                    }

                    task_path = (
                        "/api/v1/scheduling-inputs/tasks/"
                        f"{extra_task}"
                    )

                    def save_extra():
                        saved = client.put(
                            task_path,
                            headers=headers,
                            json=payload,
                        )
                        assert saved.status_code == 200

                    # Completed task metadata remains part of
                    # authoritative signed freshness evidence.
                    payload["title"] = "Edited completed academic work"
                    save_extra()

                    changed_state = full_state()

                    stale = client.post(
                        accept_path,
                        headers=headers,
                        json=body,
                    )

                    assert stale.status_code == 409
                    assert full_state() == changed_state

                    print(
                        "PASS: Changed completed evidence "
                        "invalidated the signed proposal."
                    )

                    # Reopened work must not be silently ignored.
                    payload["remaining_effort_minutes"] = 30
                    save_extra()

                    reopened_state = full_state()

                    blocked = client.post(
                        f"/api/v1/planning/revisions/{source}"
                        "/recovery/preview",
                        headers=headers,
                        json={
                            "evaluated_at": clock["now"].isoformat(),
                            "for_acceptance": True,
                        },
                    )

                    assert blocked.status_code == 200

                    review = blocked.json()

                    assert review["status"] == "needs_review"
                    assert review["can_propose_blocks"] is False
                    assert review["proposal_token"] is None
                    assert review["review_reasons"] == [
                        "current_tasks_differ_from_historical_generation"
                    ]

                    assert full_state() == reopened_state

                    print(
                        "PASS: Reopened extra task requires review."
                    )

                    # Restore completion in the isolated fixture.
                    payload["remaining_effort_minutes"] = 0
                    save_extra()

                    preview = signed_preview(client, source, "ready")

                    assert {
                        item["task_id"]
                        for item in preview["task_balances"]
                    } == {str(task)}

                    body = {
                        "proposal_token": preview["proposal_token"],
                        "confirmed": True,
                    }

                before = full_state()

                # Foreign authenticated student must not accept.
                monkeypatch.setenv(
                    "TIMEWISE_DEMO_STUDENT_ID", str(other)
                )

                foreign = client.post(
                    accept_path,
                    headers=headers,
                    json=body,
                )

                assert foreign.status_code == 404
                assert full_state() == before

                monkeypatch.setenv(
                    "TIMEWISE_DEMO_STUDENT_ID", str(student)
                )

                clock["now"] = now + timedelta(seconds=2)

                if scenario == "rollback":
                    real_save = (
                        SqlAlchemyStudyPlanRepository.save_for_student
                    )

                    def fail_after_save(repository, *args, **kwargs):
                        real_save(repository, *args, **kwargs)
                        raise RuntimeError(
                            "Injected test persistence failure."
                        )

                    with monkeypatch.context() as patch:
                        patch.setattr(
                            SqlAlchemyStudyPlanRepository,
                            "save_for_student",
                            fail_after_save,
                        )

                        failed = client.post(
                            accept_path,
                            headers=headers,
                            json=body,
                        )

                        assert failed.status_code == 500

                    assert full_state() == before
                    assert remaining_effort() == 180

                    print(
                        "PASS: PostgreSQL rollback restored "
                        "effort, current plan and revision history."
                    )

                if scenario == "concurrent":
                    barrier = Barrier(2, timeout=10)

                    def submit_acceptance():
                        with TestClient(
                            create_app(),
                            raise_server_exceptions=False,
                        ) as concurrent_client:
                            barrier.wait()

                            return concurrent_client.post(
                                accept_path,
                                headers=headers,
                                json=body,
                            )

                    with ThreadPoolExecutor(max_workers=2) as workers:
                        futures = [
                            workers.submit(submit_acceptance)
                            for _ in range(2)
                        ]

                        first, second = [
                            future.result(timeout=30)
                            for future in futures
                        ]

                    assert first.status_code == 200
                    assert second.status_code == 200
                    assert first.json() == second.json()

                    response = first

                    print(
                        "PASS: Concurrent acceptance requests "
                        "returned one identical accepted revision."
                    )

                else:
                    response = client.post(
                        accept_path,
                        headers=headers,
                        json=body,
                    )

                assert response.status_code == 200

                accepted = response.json()

                assert accepted["revision_number"] == 2
                assert accepted["source_revision_id"] == source
                assert accepted["plan"]["plan_id"] == str(plan)

                accepted_id = accepted["revision_id"]

                expected_minutes = (
                    130 if scenario == "partial" else 150
                )

                expected_shortage = 150 - expected_minutes

                assert (
                    accepted["plan"]["total_scheduled_minutes"]
                    == expected_minutes
                )

                assert accepted["plan"]["allocations"] == [{
                    "task_id": str(task),
                    "allocated_minutes": expected_minutes,
                    "unallocated_minutes": expected_shortage,
                }]

                assert remaining_effort() == 150

                # Check committed data through fresh SQL connections.
                after = full_state()

                if extra_task is not None:
                    def completed_rows(state):
                        return [
                            row for row in state["academic_tasks"]
                            if str(row["id"]) == str(extra_task)
                        ]

                    assert len(completed_rows(before)) == 1
                    assert completed_rows(after) == completed_rows(before)
                    assert completed_rows(after)[0][
                        "remaining_effort_minutes"
                    ] == 0

                    print(
                        "PASS: Accepted recovery preserved "
                        "the completed academic record."
                    )

                assert len(after["study_plan_revisions"]) == 2

                assert after["study_session_reports"] == (
                    before["study_session_reports"]
                )

                old_revision = before["study_plan_revisions"][0]

                assert old_revision in after["study_plan_revisions"]

                assert all(
                    block in after["study_plan_revision_blocks"]
                    for block in before["study_plan_revision_blocks"]
                )

                with Session(engine) as fresh:
                    stored = fresh.get(
                        StudyPlanRevisionRecord,
                        UUID(accepted_id),
                    )

                    assert stored is not None
                    assert stored.revision_number == 2

                    lineage = stored.result_snapshot[
                        "recovery_acceptance"
                    ]

                    assert lineage["source_revision_id"] == source
                    assert set(lineage["retained_block_ids"]) == {
                        block["id"] for block in protected
                    }

                    assert lineage["receipt"]["token_sha256"]

                latest = client.get(
                    "/api/v1/planning/plans/latest",
                    headers=headers,
                )

                assert latest.status_code == 200
                assert latest.json() == accepted["plan"]

                print(
                    f"PASS: {scenario} acceptance committed "
                    f"{expected_minutes} scheduled minutes, "
                    f"{expected_shortage} unallocated minutes "
                    "and 150 minutes of remaining effort."
                )

                # Exact successful retry remains valid after expiry.
                clock["now"] = now + timedelta(minutes=10)

                retry = client.post(
                    accept_path,
                    headers=headers,
                    json=body,
                )

                assert retry.status_code == 200
                assert retry.json() == accepted
                assert full_state() == after

                print(
                    "PASS: Expired exact retry preserved "
                    "the accepted PostgreSQL revision."
                )

                if scenario in {"ready", "completed_extra"}:
                    # The first retained session now ends.
                    retained = protected[0]

                    reported_at = datetime.fromisoformat(
                        retained["interval"]["end_at"]
                    )

                    clock["now"] = reported_at

                    report_body = {
                        "outcome": "partially_completed",
                        "completed_minutes": 20,
                        "reported_at": reported_at.isoformat(),
                    }

                    old_alias = report_path(
                        source, retained["id"]
                    )

                    new_alias = report_path(
                        accepted_id, retained["id"]
                    )

                    # Exercise the reporting boundary using the same controlled
                    # clock as recovery, rather than relying on actual wall time.
                    from app.infrastructure.repositories import (
                        study_session_report_repository as report_module,
                    )


                    class SimulatedReportDateTime(datetime):
                        @classmethod
                        def now(cls, tz=None):
                            instant = clock["now"]

                            if tz is None:
                                return instant.replace(tzinfo=None)

                            return instant.astimezone(tz)


                    monkeypatch.setattr(
                        report_module,
                        "datetime",
                        SimulatedReportDateTime,
                    )

                    before_premature_report = full_state()

                    # One second before the retained session ends.
                    premature_time = reported_at - timedelta(seconds=1)
                    clock["now"] = premature_time

                    try:
                        assert (
                            report_module.datetime.now(timezone.utc)
                            == premature_time
                        )

                        premature = client.put(
                            old_alias,
                            headers=headers,
                            json=report_body,
                        )

                        assert premature.status_code == 422

                        assert premature.json()["detail"] == (
                            "Study session has not ended."
                        )

                        assert full_state() == before_premature_report

                        print(
                            "PASS: Premature retained report rejected "
                            "with HTTP 422 and no persistence."
                        )

                    finally:
                        # Restore the existing scenario's expected clock even
                        # if the premature reporting assertion fails.
                        clock["now"] = reported_at

                    assert report_module.datetime.now(timezone.utc) == reported_at

                    print(
                        "PASS: Test reporting clock synchronized "
                        "with retained session end."
                    )

                    original_report = client.put(
                        old_alias,
                        headers=headers,
                        json=report_body,
                    )

                    alias_retry = client.put(
                        new_alias,
                        headers=headers,
                        json=report_body,
                    )

                    assert original_report.status_code == 200
                    assert alias_retry.status_code == 200

                    original_payload = original_report.json()
                    alias_payload = alias_retry.json()

                    assert original_payload.pop(
                        "revision_id"
                    ) == source

                    assert alias_payload.pop(
                        "revision_id"
                    ) == accepted_id

                    assert original_payload == alias_payload

                    with Session(engine) as fresh:
                        rows = fresh.scalars(
                            select(StudySessionReportRecord).where(
                                StudySessionReportRecord.block_id
                                == UUID(retained["id"])
                            )
                        ).all()

                        assert len(rows) == 1

                        assert rows[0].revision_id == UUID(source)
                        assert rows[0].completed_minutes == 20

                    print(
                        "PASS: Retained aliases resolved "
                        "to one committed historical report."
                    )

                    second_preview = signed_preview(
                        client, accepted_id, "ready"
                    )

                    second_path = (
                        f"/api/v1/planning/revisions/{accepted_id}"
                        "/recovery/accept"
                    )

                    clock["now"] += timedelta(seconds=2)

                    second_response = client.post(
                        second_path,
                        headers=headers,
                        json={
                            "proposal_token":
                                second_preview["proposal_token"],
                            "confirmed": True,
                        },
                    )

                    assert second_response.status_code == 200

                    second_result = second_response.json()

                    assert second_result["revision_number"] == 3

                    assert (
                        second_result["plan"]["total_scheduled_minutes"]
                        == 130
                    )

                    assert remaining_effort() == 130

                    final_state = full_state()

                    if extra_task is not None:
                        assert (
                            completed_rows(final_state)
                            == completed_rows(before)
                        )

                        assert {
                            item["task_id"]
                            for item in second_result["plan"]["allocations"]
                        } == {str(task)}

                        print(
                            "PASS: Repeated recovery preserved "
                            "the completed academic record."
                        )

                    assert len(
                        final_state["study_plan_revisions"]
                    ) == 3

                    assert len(
                        final_state["study_session_reports"]
                    ) == 2

                    print(
                        "PASS: Repeated PostgreSQL recovery "
                        "reconciled effort from 180 to 150 to 130 "
                        "without counting progress twice."
                    )

        finally:
            cleanup_fixture(
                engine, student, other, course, task, plan,
                extra_tasks=(
                    () if extra_task is None else (extra_task,)
                ),
            )

            assert_isolated(engine)

            print(
                "PASS: UUID-scoped acceptance fixture removed."
            )

    finally:
        engine.dispose()
