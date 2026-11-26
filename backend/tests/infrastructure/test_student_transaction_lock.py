"""Focused tests for the shared student transaction-locking utility.

SQLite verifies functional behaviour and transaction ownership.
PostgreSQL dialect compilation verifies the intended SQL statement.

Actual cross-connection PostgreSQL locking requires separate
real-database integration tests.
"""

from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.infrastructure.models.student import StudentRecord
from app.infrastructure.student_transaction_lock import (
    lock_student_for_update,
)


STUDENT_A = UUID("11111111-1111-4111-8111-111111111111")
STUDENT_B = UUID("22222222-2222-4222-8222-222222222222")


@pytest.fixture
def engine():
    """Use a private in-memory database, never the development database."""

    database = create_engine("sqlite+pysqlite:///:memory:")

    try:
        StudentRecord.__table__.create(database)

        with Session(database) as session:
            with session.begin():
                session.add_all(
                    [
                        StudentRecord(id=STUDENT_A),
                        StudentRecord(id=STUDENT_B),
                    ]
                )

        yield database

    finally:
        database.dispose()


def test_existing_student_can_be_locked(engine):
    with Session(engine) as session:
        with session.begin():
            assert lock_student_for_update(session, STUDENT_A) is True
            assert lock_student_for_update(session, STUDENT_A) is True
            assert lock_student_for_update(session, STUDENT_B) is True


def test_missing_student_returns_false_without_creating_record(engine):
    missing_id = uuid4()

    with Session(engine) as session:
        with session.begin():
            assert lock_student_for_update(session, missing_id) is False

            assert session.get(StudentRecord, missing_id) is None

    with Session(engine) as session:
        ids = set(session.scalars(select(StudentRecord.id)).all())

        assert ids == {STUDENT_A, STUDENT_B}


@pytest.mark.parametrize(
    "invalid_id",
    [
        None,
        str(STUDENT_A),
        123,
    ],
)
def test_invalid_student_identity_is_rejected(engine, invalid_id):
    with Session(engine) as session:
        with session.begin():
            with pytest.raises(ValueError, match="must be a UUID"):
                lock_student_for_update(session, invalid_id)


def test_explicit_transaction_is_required(engine):
    with Session(engine) as session:

        assert not session.in_transaction()

        with pytest.raises(
            RuntimeError,
            match="explicit active transaction",
        ):
            lock_student_for_update(session, STUDENT_A)

        assert not session.in_transaction()


def test_implicit_autobegin_transaction_is_rejected(engine):
    with Session(engine) as session:

        assert session.scalar(
            select(StudentRecord.id).where(
                StudentRecord.id == STUDENT_A
            )
        ) == STUDENT_A

        assert session.in_transaction()

        with pytest.raises(
            RuntimeError,
            match="explicit active transaction",
        ):
            lock_student_for_update(session, STUDENT_A)

        session.rollback()


def test_nested_transaction_is_rejected(engine):
    with Session(engine) as session:
        with session.begin():
            with session.begin_nested():

                with pytest.raises(
                    RuntimeError,
                    match="before opening a nested transaction",
                ):
                    lock_student_for_update(session, STUDENT_A)

            # The outer transaction remains usable.
            assert lock_student_for_update(session, STUDENT_A) is True


def test_statement_locks_only_requested_student(
    engine,
    monkeypatch,
):
    with Session(engine) as session:
        with session.begin():

            statements = []
            original_scalar = session.scalar

            def capture_statement(statement, *args, **kwargs):
                statements.append(statement)

                return original_scalar(
                    statement,
                    *args,
                    **kwargs,
                )

            monkeypatch.setattr(
                session,
                "scalar",
                capture_statement,
            )

            assert lock_student_for_update(
                session,
                STUDENT_A,
            ) is True

            assert len(statements) == 1

            compiled = statements[0].compile(
                dialect=postgresql.dialect()
            )

            sql = " ".join(str(compiled).split())

            assert sql.startswith("SELECT students.id")
            assert "FROM students" in sql
            assert "WHERE students.id =" in sql
            assert sql.endswith("FOR UPDATE")
            assert list(compiled.params.values()) == [STUDENT_A]


def test_caller_retains_transaction_and_rollback_control(engine):
    additional_student = uuid4()

    with Session(engine) as session:

        with pytest.raises(
            RuntimeError,
            match="intentional rollback",
        ):
            with session.begin() as transaction:

                assert lock_student_for_update(
                    session,
                    STUDENT_A,
                ) is True

                assert session.get_transaction() is transaction
                assert transaction.is_active

                session.add(
                    StudentRecord(id=additional_student)
                )

                session.flush()

                assert session.get(
                    StudentRecord,
                    additional_student,
                ) is not None

                raise RuntimeError("intentional rollback")

        assert not session.in_transaction()

    with Session(engine) as session:

        assert session.get(
            StudentRecord,
            additional_student,
        ) is None

        assert session.get(StudentRecord, STUDENT_A) is not None
        assert session.get(StudentRecord, STUDENT_B) is not None
