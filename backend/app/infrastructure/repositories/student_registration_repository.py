"""Explicit, idempotent self-registration of a verified external identity.

This is the enrollment workflow anticipated by S24.5/S24.6 (see
docs/architecture/S24.9-student-self-registration.md). It is invoked only by
an explicit POST /api/v1/account call, never by get_current_student_id, so
ordinary authenticated requests remain lookup-only.

Guarantees:
- The student UUID is always generated server-side; nothing client-supplied
  is trusted beyond the verified (issuer, subject) pair.
- An identity can never be attached to a pre-existing student.
- Repeated or concurrent calls for the same identity create at most one
  student (enforced by the unique (issuer, subject) constraint).
- Every created account writes an audit row in the same transaction.
"""

from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.infrastructure.models.account_registration_event import (
    AccountRegistrationEventRecord,
)
from app.infrastructure.models.external_identity import ExternalIdentityRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.repositories.external_identity_repository import (
    SqlAlchemyExternalIdentityRepository,
)
from app.security.oidc_tokens import VerifiedAccessToken


@dataclass(frozen=True)
class RegistrationResult:
    student_id: UUID
    created: bool


class SqlAlchemyStudentRegistrationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def register(self, identity: VerifiedAccessToken) -> RegistrationResult:
        if not isinstance(identity, VerifiedAccessToken):
            raise TypeError("A verified external identity is required.")

        lookup = SqlAlchemyExternalIdentityRepository(self._session)
        existing = lookup.resolve_student_id(identity)
        if existing is not None:
            return RegistrationResult(student_id=existing, created=False)

        student_id = uuid4()
        try:
            self._session.add(StudentRecord(id=student_id))
            self._session.flush()
            self._session.add(
                ExternalIdentityRecord(
                    issuer=identity.issuer,
                    subject=identity.subject,
                    student_id=student_id,
                )
            )
            self._session.add(
                AccountRegistrationEventRecord(
                    student_id=student_id,
                    issuer=identity.issuer,
                    subject=identity.subject,
                    event_type="self_registered",
                )
            )
            self._session.commit()
        except IntegrityError:
            # A concurrent request registered the same identity first.
            self._session.rollback()
            winner = lookup.resolve_student_id(identity)
            if winner is None:
                raise
            return RegistrationResult(student_id=winner, created=False)

        return RegistrationResult(student_id=student_id, created=True)
