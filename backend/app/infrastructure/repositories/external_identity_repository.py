"""Read-only resolution of verified external identities to TimeWise students."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.infrastructure.models.external_identity import ExternalIdentityRecord
from app.security.oidc_tokens import VerifiedAccessToken


class SqlAlchemyExternalIdentityRepository:
    """Resolve a verified issuer+subject pair without provisioning accounts.

    This repository performs *only* a lookup. Binding an external account to
    an existing student UUID must be performed through a separate trusted,
    audited provisioning process; never from client-supplied student IDs.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def resolve_student_id(self, identity: VerifiedAccessToken) -> UUID | None:
        """Return an existing linked student UUID or None; do not mutate data."""
        if not isinstance(identity, VerifiedAccessToken):
            raise TypeError("A verified external identity is required.")

        return self._session.scalar(
            select(ExternalIdentityRecord.student_id).where(
                ExternalIdentityRecord.issuer == identity.issuer,
                ExternalIdentityRecord.subject == identity.subject,
            )
        )
