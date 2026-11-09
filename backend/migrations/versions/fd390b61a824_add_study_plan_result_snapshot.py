"""Add explainability snapshot and generation timestamp to study plans.

Revision ID: fd390b61a824
Revises: 9dcaa9d51f03

Existing study plans are preserved. New fields are nullable
because historical plans do not have explanation snapshots.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "fd390b61a824"
down_revision: Union[str, Sequence[str], None] = "9dcaa9d51f03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add nullable plan-generation metadata."""

    op.add_column(
        "study_plans",
        sa.Column(
            "result_snapshot",
            sa.JSON(),
            nullable=True,
        ),
    )

    op.add_column(
        "study_plans",
        sa.Column(
            "last_generated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    """Remove M8.3 metadata columns."""

    op.drop_column("study_plans", "last_generated_at")
    op.drop_column("study_plans", "result_snapshot")
