"""Add FA3 per-student reminder preferences.

Revision ID: b5c9d13e71a2
Revises: a4f7c2e91b3d

Introduces a single new table owned by FA3. Existing tables are
unchanged. No data backfill is performed; students without a row use
the application's default reminder settings.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b5c9d13e71a2"
down_revision: Union[str, Sequence[str], None] = "d9e63f2a718b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "reminder_preferences",
        sa.Column("student_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "lead_time_minutes",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("15"),
        ),
        sa.Column(
            "in_app_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("TRUE"),
        ),
        sa.Column(
            "email_summary_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("FALSE"),
        ),
        sa.Column(
            "push_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("FALSE"),
        ),
        sa.PrimaryKeyConstraint("student_id"),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "lead_time_minutes >= 0 AND lead_time_minutes <= 1440",
            name="reminder_lead_time_range",
        ),
    )


def downgrade() -> None:
    op.drop_table("reminder_preferences")
