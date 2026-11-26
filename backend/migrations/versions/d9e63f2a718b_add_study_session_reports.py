"""Add revision-scoped FA2 study-session reports.

Revision ID: d9e63f2a718b
Revises: c83a1f5d2e90

A session report identifies a block in one historical revision.
The composite foreign key prevents references to nonexistent
historical revision/block combinations.
"""

from alembic import op
import sqlalchemy as sa


revision = "d9e63f2a718b"
down_revision = "c83a1f5d2e90"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "study_session_reports",
        sa.Column(
            "revision_id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "block_id",
            sa.Uuid(),
            nullable=False,
        ),
        sa.Column(
            "outcome",
            sa.String(length=32),
            nullable=False,
        ),
        sa.Column(
            "planned_minutes",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "completed_minutes",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column(
            "reported_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "revision_id",
            "block_id",
            name=op.f("pk_study_session_reports"),
        ),
        sa.ForeignKeyConstraint(
            ["revision_id", "block_id"],
            [
                "study_plan_revision_blocks.revision_id",
                "study_plan_revision_blocks.block_id",
            ],
            name="fk_session_reports_revision_block",
        ),
        sa.CheckConstraint(
            "planned_minutes > 0",
            name=op.f(
                "ck_study_session_reports_positive_planned_minutes"
            ),
        ),
        sa.CheckConstraint(
            "completed_minutes >= 0 "
            "AND completed_minutes <= planned_minutes",
            name=op.f(
                "ck_study_session_reports_valid_completed_minutes"
            ),
        ),
        sa.CheckConstraint(
            "outcome IN "
            "('completed', 'partially_completed', 'missed')",
            name=op.f(
                "ck_study_session_reports_valid_outcome"
            ),
        ),
        sa.CheckConstraint(
            "(outcome = 'completed' "
            "AND completed_minutes = planned_minutes) "
            "OR (outcome = 'missed' "
            "AND completed_minutes = 0) "
            "OR (outcome = 'partially_completed' "
            "AND completed_minutes > 0 "
            "AND completed_minutes < planned_minutes)",
            name=op.f(
                "ck_study_session_reports_outcome_matches_progress"
            ),
        ),
    )


def downgrade() -> None:
    """Never silently discard recorded student progress."""

    connection = op.get_bind()

    report_count = connection.execute(
        sa.text("SELECT COUNT(*) FROM study_session_reports")
    ).scalar_one()

    if report_count:
        raise RuntimeError(
            "Refusing to delete populated session-report history. "
            "Preserve the data and use an explicit recovery procedure."
        )

    op.drop_table("study_session_reports")