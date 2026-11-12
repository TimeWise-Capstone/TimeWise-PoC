"""Provider-neutral binding from a verified external identity to a student."""

from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.orm_base import Base


class ExternalIdentityRecord(Base):
    """Trusted provisioning record; not created from unverified API input."""

    __tablename__ = "external_identities"
    __table_args__ = (
        UniqueConstraint(
            "issuer", "subject", name="uq_external_identities_issuer_subject"
        ),
        CheckConstraint(
            "length(trim(issuer)) > 0", name="issuer_not_blank"
        ),
        CheckConstraint(
            "length(trim(subject)) > 0", name="subject_not_blank"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    issuer: Mapped[str] = mapped_column(String(512), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
