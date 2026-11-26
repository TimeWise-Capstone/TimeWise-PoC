"""Shared student-scoped transaction locking for TimeWise.

All cooperating scheduling-evidence mutations must acquire the same
student row lock before reading or changing recovery-relevant state.

The caller owns the database transaction.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, SessionTransactionOrigin

from app.infrastructure.models.student import StudentRecord


def lock_student_for_update(
    session: Session,
    student_id: UUID,
) -> bool:
    """Acquire the existing student's row lock.

    The caller must already have opened an explicit outer transaction
    using session.begin(), and must acquire this lock before reading
    or writing recovery-relevant evidence.

    Return True if the student exists, otherwise False.

    PostgreSQL holds the row lock until transaction completion.
    SQLite does not provide equivalent SELECT FOR UPDATE semantics.

    This helper does not begin, commit, or roll back a transaction.
    It does not create student records or modify academic data.
    """

    if not isinstance(student_id, UUID):
        raise ValueError("Student ID must be a UUID.")

    transaction = session.get_transaction()

    if (
        transaction is None
        or not transaction.is_active
        or not session.is_active
        or transaction.origin is not SessionTransactionOrigin.BEGIN
    ):
        raise RuntimeError(
            "Student locking requires an explicit active transaction."
        )

    if session.in_nested_transaction():
        raise RuntimeError(
            "Acquire the student lock before opening a nested transaction."
        )

    statement = (
        select(StudentRecord.id)
        .where(StudentRecord.id == student_id)
        .with_for_update()
    )

    # Avoid flushing unrelated pending ORM changes before the lock query.
    with session.no_autoflush:
        locked_student_id = session.scalar(statement)

    return locked_student_id is not None
