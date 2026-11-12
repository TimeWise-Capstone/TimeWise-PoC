"""Add provider-neutral external identity mapping.

Revision ID: 61bb8a94db37
Revises: fd390b61a824

Existing student, course and study-plan records remain unchanged.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "61bb8a94db37"
down_revision: Union[str, Sequence[str], None] = "fd390b61a824"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create an isolated binding table with database-enforced ownership."""
    op.create_table(
        "external_identities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("issuer", sa.String(length=512), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_external_identities")),
        sa.UniqueConstraint(
            "issuer", "subject", name="uq_external_identities_issuer_subject"
        ),
        sa.ForeignKeyConstraint(
            ["student_id"], ["students.id"],
            name=op.f("fk_external_identities_student_id_students"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "length(trim(issuer)) > 0",
            name=op.f("ck_external_identities_issuer_not_blank"),
        ),
        sa.CheckConstraint(
            "length(trim(subject)) > 0",
            name=op.f("ck_external_identities_subject_not_blank"),
        ),
    )
    op.create_index(
        op.f("ix_external_identities_student_id"),
        "external_identities", ["student_id"], unique=False,
    )


def downgrade() -> None:
    """Remove only identity mappings; preserve existing student records."""
    op.drop_index(
        op.f("ix_external_identities_student_id"), table_name="external_identities"
    )
    op.drop_table("external_identities")
