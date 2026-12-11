"""Optional real-PostgreSQL mapping and constraint checks (test DB ONLY)."""

import os
from uuid import uuid4

import pytest

from tests.infrastructure._postgres_test_safety import (
    expected_migration_head,
    isolated_url_matches,
    require_isolated_database,
)
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.infrastructure.database import create_database_engine
from app.infrastructure.models.external_identity import ExternalIdentityRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.repositories.external_identity_repository import (
    SqlAlchemyExternalIdentityRepository,
)
from app.security.oidc_tokens import VerifiedAccessToken


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_S24_PG_TESTS") != "1",
    reason="Opt-in isolated S24 PostgreSQL identity-mapping test.",
)
def test_external_identity_migration_and_constraints_on_isolated_postgres():
    engine = create_database_engine()
    try:
        if not (
            engine.url.drivername == "postgresql+psycopg"
            and engine.url.host == "127.0.0.1"
            and isolated_url_matches(engine.url, "legacy")
            and engine.url.username == "timewise_s23_test"
            and engine.url.database == "timewise_s23_test"
        ):
            pytest.fail("S24 integration test must target timewise_s23_test only.")

        require_isolated_database(engine, "legacy")

        with engine.connect() as connection:
            # Confirm target and migration before any writes.
            assert connection.exec_driver_sql("SELECT current_database()").scalar_one() == "timewise_s23_test"
            assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == expected_migration_head()
            assert "external_identities" in inspect(connection).get_table_names()

            transaction = connection.begin() if not connection.in_transaction() else None
            # A SQLAlchemy connection begins a transaction during the checks
            # above. Roll it back and start our disposable write transaction.
            if transaction is None:
                connection.rollback()
                transaction = connection.begin()
            try:
                first, second = uuid4(), uuid4()
                with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                    session.add_all([StudentRecord(id=first), StudentRecord(id=second)])
                    session.flush()
                    session.add(ExternalIdentityRecord(
                        issuer="https://issuer-a.test", subject="user-1", student_id=first
                    ))
                    session.flush()

                    repository = SqlAlchemyExternalIdentityRepository(session)
                    assert repository.resolve_student_id(
                        VerifiedAccessToken("https://issuer-a.test", "user-1")
                    ) == first
                    assert repository.resolve_student_id(
                        VerifiedAccessToken("https://issuer-b.test", "user-1")
                    ) is None

                    with pytest.raises(IntegrityError) as duplicate:
                        with session.begin_nested():
                            session.add(ExternalIdentityRecord(
                                issuer="https://issuer-a.test", subject="user-1", student_id=second
                            ))
                            session.flush()
                    assert duplicate.value.orig.sqlstate == "23505"

                    with pytest.raises(IntegrityError) as orphan:
                        with session.begin_nested():
                            session.add(ExternalIdentityRecord(
                                issuer="https://issuer-a.test", subject="other", student_id=uuid4()
                            ))
                            session.flush()
                    assert orphan.value.orig.sqlstate == "23503"

                    with pytest.raises(IntegrityError) as invalid:
                        with session.begin_nested():
                            session.add(ExternalIdentityRecord(
                                issuer=" ", subject="blank", student_id=first
                            ))
                            session.flush()
                    assert invalid.value.orig.sqlstate == "23514"
            finally:
                transaction.rollback()  # All temporary identity records discarded.
    finally:
        engine.dispose()
