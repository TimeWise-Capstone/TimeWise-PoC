
"""Preserve the currently saved study plan as its first historical revision.

Revision ID: c83a1f5d2e90
Revises: a4f7c2e91b3d

Historical versions overwritten before this migration cannot be recovered.
"""

from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

from alembic import op
import sqlalchemy as sa


revision = "c83a1f5d2e90"
down_revision = "a4f7c2e91b3d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()

    plans = sa.table(
        "study_plans",
        sa.column("id", sa.Uuid()),
        sa.column("student_id", sa.Uuid()),
        sa.column("result_snapshot", sa.JSON()),
        sa.column(
            "last_generated_at",
            sa.DateTime(timezone=True),
        ),
    )

    blocks = sa.table(
        "study_blocks",
        sa.column("id", sa.Uuid()),
        sa.column("plan_id", sa.Uuid()),
        sa.column("student_id", sa.Uuid()),
        sa.column("task_id", sa.Uuid()),
        sa.column("start_at", sa.DateTime(timezone=True)),
        sa.column("end_at", sa.DateTime(timezone=True)),
    )

    tasks = sa.table(
        "academic_tasks",
        sa.column("id", sa.Uuid()),
        sa.column("student_id", sa.Uuid()),
    )

    # Never archive inconsistent student ownership silently.
    invalid_block = conn.execute(
        sa.select(blocks.c.id)
        .join(
            plans,
            blocks.c.plan_id == plans.c.id,
        )
        .join(
            tasks,
            blocks.c.task_id == tasks.c.id,
        )
        .where(
            sa.or_(
                blocks.c.student_id != plans.c.student_id,
                tasks.c.student_id != plans.c.student_id,
            )
        )
        .limit(1)
    ).first()

    if invalid_block is not None:
        raise RuntimeError(
            "Cannot backfill study plan history: "
            "block/student/task ownership mismatch."
        )

    revisions = op.create_table(
        "study_plan_revisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column(
            "revision_number",
            sa.Integer(),
            nullable=False,
        ),
        sa.Column("result_snapshot", sa.JSON(), nullable=True),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_study_plan_revisions"),
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["study_plans.id"],
            name=op.f(
                "fk_study_plan_revisions_plan_id_study_plans"
            ),
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f(
                "fk_study_plan_revisions_student_id_students"
            ),
        ),
        sa.UniqueConstraint(
            "plan_id",
            "revision_number",
            name="uq_study_plan_revisions_plan_revision_number",
        ),
        sa.CheckConstraint(
            "revision_number >= 1",
            name=op.f(
                "ck_study_plan_revisions_positive_revision_number"
            ),
        ),
    )

    op.create_index(
        "ix_study_plan_revisions_plan_id",
        "study_plan_revisions",
        ["plan_id"],
    )
    op.create_index(
        "ix_study_plan_revisions_student_id",
        "study_plan_revisions",
        ["student_id"],
    )

    revision_blocks = op.create_table(
        "study_plan_revision_blocks",
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("block_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column(
            "start_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "end_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "revision_id",
            "block_id",
            name=op.f("pk_study_plan_revision_blocks"),
        ),
        sa.ForeignKeyConstraint(
            ["revision_id"],
            ["study_plan_revisions.id"],
            name=op.f(
                "fk_study_plan_revision_blocks_revision_id_study_plan_revisions"
            ),
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f(
                "fk_study_plan_revision_blocks_student_id_students"
            ),
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["academic_tasks.id"],
            name=op.f(
                "fk_study_plan_revision_blocks_task_id_academic_tasks"
            ),
        ),
        sa.CheckConstraint(
            "end_at > start_at",
            name=op.f(
                "ck_study_plan_revision_blocks_valid_interval"
            ),
        ),
    )

    # Backfill the latest saved state as historical revision 1.
    # Do not modify the original study_plans or study_blocks.
    recorded_at = datetime.now(timezone.utc)

    for plan in conn.execute(
        sa.select(plans).order_by(plans.c.id)
    ).mappings():

        revision_id = uuid5(
            NAMESPACE_URL,
            f"timewise:legacy-plan-revision-1:{plan['id']}",
        )

        conn.execute(
            revisions.insert().values(
                id=revision_id,
                plan_id=plan["id"],
                student_id=plan["student_id"],
                revision_number=1,
                result_snapshot=plan["result_snapshot"],
                generated_at=plan["last_generated_at"],
                recorded_at=recorded_at,
            )
        )

        original_blocks = conn.execute(
            sa.select(blocks)
            .where(blocks.c.plan_id == plan["id"])
            .order_by(
                blocks.c.start_at,
                blocks.c.id,
            )
        ).mappings().all()

        if original_blocks:
            conn.execute(
                revision_blocks.insert(),
                [
                    {
                        "revision_id": revision_id,
                        "block_id": block["id"],
                        "student_id": block["student_id"],
                        "task_id": block["task_id"],
                        "start_at": block["start_at"],
                        "end_at": block["end_at"],
                    }
                    for block in original_blocks
                ],
            )


def downgrade() -> None:
    """Prevent accidental destruction of populated revision history."""

    conn = op.get_bind()

    row_count = conn.execute(
        sa.text(
            "SELECT COUNT(*) FROM study_plan_revisions"
        )
    ).scalar_one()

    if row_count:
        raise RuntimeError(
            "Refusing to delete populated plan revision history; "
            "preserve a verified backup and use an explicit "
            "recovery procedure."
        )

    op.drop_table("study_plan_revision_blocks")

    op.drop_index(
        "ix_study_plan_revisions_student_id",
        table_name="study_plan_revisions",
    )
    op.drop_index(
        "ix_study_plan_revisions_plan_id",
        table_name="study_plan_revisions",
    )

    op.drop_table("study_plan_revisions")
