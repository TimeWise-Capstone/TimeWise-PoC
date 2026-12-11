"""Add audit table for student self-registration.

Revision ID: e4b8a2c6f1d3
Revises: b5c9d13e71a2

Creates only account_registration_events. Existing students and
external identity mappings are unchanged.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e4b8a2c6f1d3"
down_revision: Union[str, Sequence[str], None] = "b5c9d13e71a2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "account_registration_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("issuer", sa.String(length=512), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_account_registration_events")),
        sa.ForeignKeyConstraint(
            ["student_id"], ["students.id"],
            name=op.f("fk_account_registration_events_student_id_students"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "event_type IN ('self_registered')",
            name=op.f("ck_account_registration_events_event_type_allowed"),
        ),
    )
    op.create_index(
        op.f("ix_account_registration_events_student_id"),
        "account_registration_events", ["student_id"], unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_account_registration_events_student_id"),
        table_name="account_registration_events",
    )
    op.drop_table("account_registration_events")
