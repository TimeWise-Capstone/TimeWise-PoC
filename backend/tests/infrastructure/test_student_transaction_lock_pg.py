"""Real PostgreSQL verification of student-scoped transaction locks.

Run only against the explicitly isolated FA2 recovery test database.

SQLite and SQL compilation tests do not establish actual PostgreSQL
cross-connection blocking behaviour.
"""

from concurrent.futures import ThreadPoolExecutor
import os
from queue import Queue
from time import monotonic, sleep
from uuid import uuid4

import pytest

from tests.infrastructure._postgres_test_safety import (
    expected_migration_head,
    isolated_url_matches,
    require_isolated_database,
)
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.infrastructure.models.student import StudentRecord
from app.infrastructure.student_transaction_lock import (
    lock_student_for_update,
)


pytestmark = pytest.mark.skipif(
    os.environ.get("TIMEWISE_FA2_LOCK_PG_TESTS") != "1",
    reason="Requires explicitly enabled isolated FA2 PostgreSQL database.",
)


@pytest.fixture
def isolated_students():
    """Create only test-owned student rows and remove them afterward."""

    raw_url = os.environ.get(
        "TIMEWISE_FA2_LOCK_TEST_DATABASE_URL"
    )

    if not raw_url:
        pytest.fail("Isolated FA2 lock test database URL is missing.")

    url = make_url(raw_url)

    if (
        url.drivername != "postgresql+psycopg"
        or url.host != "127.0.0.1"
        or not isolated_url_matches(url, "fa2_lock")
        or url.database != "timewise_fa2_recovery_test"
        or url.username != "timewise_fa2_test"
        or url.query
    ):
        pytest.fail("Unsafe PostgreSQL lock test database target.")

    engine = create_engine(
        url,
        pool_size=5,
        max_overflow=0,
        pool_timeout=5,
        connect_args={"connect_timeout": 5},
    )

    student_a = uuid4()
    student_b = uuid4()
    seeded = False

    try:
        require_isolated_database(engine, "fa2_lock")

        with Session(engine) as session:
            with session.begin():

                database_name = session.scalar(
                    text("SELECT current_database()")
                )

                database_user = session.scalar(
                    text("SELECT current_user")
                )

                migration = session.scalar(
                    text("SELECT version_num FROM alembic_version")
                )

                assert database_name == "timewise_fa2_recovery_test"
                assert database_user == "timewise_fa2_test"
                assert migration == expected_migration_head()

                existing_count = session.scalar(
                    select(func.count()).select_from(StudentRecord)
                )

                assert existing_count == 0, (
                    "Isolated database must contain no students."
                )

                session.add_all(
                    [
                        StudentRecord(id=student_a),
                        StudentRecord(id=student_b),
                    ]
                )

        seeded = True

        yield engine, student_a, student_b

    finally:
        try:
            if seeded:
                with Session(engine) as session:
                    with session.begin():

                        # Delete only rows owned by this test fixture.
                        session.execute(
                            delete(StudentRecord).where(
                                StudentRecord.id.in_(
                                    (student_a, student_b)
                                )
                            )
                        )

                with Session(engine) as session:
                    remaining = session.scalar(
                        select(func.count()).select_from(StudentRecord)
                    )

                    assert remaining == 0, (
                        "Unexpected students remain after test cleanup."
                    )

        finally:
            engine.dispose()


def wait_for_blocking_relationship(
    engine,
    *,
    owner_pid: int,
    waiter_pid: int,
    timeout_seconds: float = 5,
) -> None:
    """Observe actual PostgreSQL blocking, not just elapsed time."""

    deadline = monotonic() + timeout_seconds

    with engine.connect() as observer:
        observer.execute(
            text("SET LOCAL statement_timeout = '2s'")
        )

        while monotonic() < deadline:

            blocked_by_owner = observer.scalar(
                text(
                    "SELECT :owner_pid = ANY("
                    "pg_blocking_pids(:waiter_pid)"
                    ")"
                ),
                {
                    "owner_pid": owner_pid,
                    "waiter_pid": waiter_pid,
                },
            )

            if blocked_by_owner:
                return

            sleep(0.025)

    pytest.fail(
        "PostgreSQL did not report the expected blocking relationship."
    )


def acquire_student_in_worker(
    engine,
    student_id,
    pid_queue: Queue,
) -> bool:
    """Acquire a student lock using an independent transaction."""

    with Session(engine) as session:
        with session.begin():

            session.execute(
                text("SET LOCAL lock_timeout = '12s'")
            )

            session.execute(
                text("SET LOCAL statement_timeout = '15s'")
            )

            worker_pid = session.scalar(
                text("SELECT pg_backend_pid()")
            )

            pid_queue.put(worker_pid)

            acquired = lock_student_for_update(
                session,
                student_id,
            )

            assert session.in_transaction()

            return acquired


@pytest.mark.parametrize(
    "release_method",
    ["commit", "rollback"],
)
def test_same_student_waits_for_outer_transaction(
    isolated_students,
    release_method,
):
    engine, student_a, _ = isolated_students

    pid_queue = Queue(maxsize=1)

    with Session(engine) as owner:

        owner_transaction = owner.begin()

        try:
            owner_pid = owner.scalar(
                text("SELECT pg_backend_pid()")
            )

            assert lock_student_for_update(
                owner,
                student_a,
            ) is True

            with ThreadPoolExecutor(max_workers=1) as executor:

                future = executor.submit(
                    acquire_student_in_worker,
                    engine,
                    student_a,
                    pid_queue,
                )

                try:
                    waiter_pid = pid_queue.get(timeout=5)

                    assert owner_pid != waiter_pid

                    wait_for_blocking_relationship(
                        engine,
                        owner_pid=owner_pid,
                        waiter_pid=waiter_pid,
                    )

                    assert not future.done()

                    print(
                        f"Observed PostgreSQL blocking: "
                        f"owner={owner_pid}, waiter={waiter_pid}"
                    )

                    if release_method == "commit":
                        owner_transaction.commit()
                    else:
                        owner_transaction.rollback()

                    assert future.result(timeout=5) is True

                    print(
                        f"Waiting transaction acquired lock after "
                        f"owner {release_method}."
                    )

                finally:
                    # Release before the executor waits for its worker,
                    # including when an assertion or timeout occurs.
                    if owner_transaction.is_active:
                        owner_transaction.rollback()

        finally:
            if owner_transaction.is_active:
                owner_transaction.rollback()


def test_different_students_are_not_serialized_globally(
    isolated_students,
):
    engine, student_a, student_b = isolated_students

    with Session(engine) as first:
        with first.begin():

            first_pid = first.scalar(
                text("SELECT pg_backend_pid()")
            )

            assert lock_student_for_update(
                first,
                student_a,
            ) is True

            with Session(engine) as second:
                with second.begin():

                    second.execute(
                        text("SET LOCAL lock_timeout = '2s'")
                    )

                    second.execute(
                        text("SET LOCAL statement_timeout = '3s'")
                    )

                    second_pid = second.scalar(
                        text("SELECT pg_backend_pid()")
                    )

                    assert first_pid != second_pid

                    assert lock_student_for_update(
                        second,
                        student_b,
                    ) is True

                    assert first.in_transaction()
                    assert second.in_transaction()

                    print(
                        "Different student rows locked simultaneously "
                        "through independent PostgreSQL connections."
                    )
