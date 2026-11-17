"""Offline tests for the provider-neutral external identity mapping."""

from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.infrastructure.models.external_identity import ExternalIdentityRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.orm_base import Base
from app.infrastructure.repositories.external_identity_repository import (
    SqlAlchemyExternalIdentityRepository,
)
from app.security.oidc_tokens import VerifiedAccessToken


@pytest.fixture
def engine():
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


def test_existing_verified_identity_resolves_to_student(engine):
    student_id = uuid4()
    identity = VerifiedAccessToken("https://issuer.example.test", "subject-123")

    with Session(engine) as session:
        session.add(StudentRecord(id=student_id))
        session.flush()  # Enforce FK parent creation before the identity insert.
        session.add(ExternalIdentityRecord(
            issuer=identity.issuer, subject=identity.subject, student_id=student_id
        ))
        session.commit()

    with Session(engine) as session:
        resolved = SqlAlchemyExternalIdentityRepository(session).resolve_student_id(identity)
        assert resolved == student_id


def test_unknown_identity_fails_closed_without_provisioning(engine):
    with Session(engine) as session:
        repository = SqlAlchemyExternalIdentityRepository(session)
        assert repository.resolve_student_id(
            VerifiedAccessToken("https://issuer.example.test", "missing")
        ) is None
        assert session.scalar(select(ExternalIdentityRecord.id)) is None
        assert session.scalar(select(StudentRecord.id)) is None


def test_same_subject_at_different_issuers_is_distinct(engine):
    first, second = uuid4(), uuid4()
    with Session(engine) as session:
        session.add_all([StudentRecord(id=first), StudentRecord(id=second)])
        session.flush()
        session.add_all([
            ExternalIdentityRecord(issuer="https://issuer-a.test", subject="user-1", student_id=first),
            ExternalIdentityRecord(issuer="https://issuer-b.test", subject="user-1", student_id=second),
        ])
        session.commit()

    with Session(engine) as session:
        lookup = SqlAlchemyExternalIdentityRepository(session)
        assert lookup.resolve_student_id(VerifiedAccessToken("https://issuer-a.test", "user-1")) == first
        assert lookup.resolve_student_id(VerifiedAccessToken("https://issuer-b.test", "user-1")) == second


def test_same_issuer_with_different_subjects_is_distinct(engine):
    first, second = uuid4(), uuid4()
    with Session(engine) as session:
        session.add_all([StudentRecord(id=first), StudentRecord(id=second)])
        session.flush()
        session.add_all([
            ExternalIdentityRecord(issuer="https://issuer-a.test", subject="user-1", student_id=first),
            ExternalIdentityRecord(issuer="https://issuer-a.test", subject="user-2", student_id=second),
        ])
        session.commit()

    with Session(engine) as session:
        lookup = SqlAlchemyExternalIdentityRepository(session)
        assert lookup.resolve_student_id(VerifiedAccessToken("https://issuer-a.test", "user-1")) == first
        assert lookup.resolve_student_id(VerifiedAccessToken("https://issuer-a.test", "user-2")) == second


def test_duplicate_issuer_subject_is_rejected_even_for_another_student(engine):
    first, second = uuid4(), uuid4()
    with Session(engine) as session:
        session.add_all([StudentRecord(id=first), StudentRecord(id=second)])
        session.flush()
        session.add(ExternalIdentityRecord(
            issuer="https://issuer-a.test", subject="subject-1", student_id=first
        ))
        session.commit()

    with Session(engine) as session:
        session.add(ExternalIdentityRecord(
            issuer="https://issuer-a.test", subject="subject-1", student_id=second
        ))
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()


def test_nonexistent_student_is_rejected_by_foreign_key(engine):
    with Session(engine) as session:
        session.add(ExternalIdentityRecord(
            issuer="https://issuer-a.test", subject="user-1", student_id=uuid4()
        ))
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()


@pytest.mark.parametrize("field,value", [
    ("issuer", ""), ("issuer", "   "),
    ("subject", ""), ("subject", "   "),
])
def test_blank_identity_fields_are_rejected(engine, field, value):
    with Session(engine) as session:
        student_id = uuid4()
        session.add(StudentRecord(id=student_id))
        session.flush()
        data = {"issuer": "https://issuer-a.test", "subject": "user-1"}
        data[field] = value
        session.add(ExternalIdentityRecord(student_id=student_id, **data))
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()


def test_repository_rejects_non_verified_identity_input(engine):
    with Session(engine) as session:
        with pytest.raises(TypeError, match="verified external identity"):
            SqlAlchemyExternalIdentityRepository(session).resolve_student_id(
                ("https://issuer-a.test", "user-1")  # type: ignore[arg-type]
            )
