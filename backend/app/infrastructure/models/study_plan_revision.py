
"""Historical records for FA2 study plan revisions.

Repository operations must append revisions and never mutate historical rows.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.orm_base import Base


class StudyPlanRevisionRecord(Base):
    """One historical snapshot of a student-owned study plan."""

    __tablename__ = "study_plan_revisions"
    __table_args__ = (
        UniqueConstraint(
            "plan_id",
            "revision_number",
            name="uq_study_plan_revisions_plan_revision_number",
        ),
        CheckConstraint(
            "revision_number >= 1",
            name="positive_revision_number",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    plan_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("study_plans.id"),
        nullable=False,
        index=True,
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id"),
        nullable=False,
        index=True,
    )

    revision_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    result_snapshot: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    generated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


class StudyPlanRevisionBlockRecord(Base):
    """The original block identity and interval in one plan revision."""

    __tablename__ = "study_plan_revision_blocks"
    __table_args__ = (
        CheckConstraint(
            "end_at > start_at",
            name="valid_interval",
        ),
    )

    revision_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("study_plan_revisions.id"),
        primary_key=True,
    )

    block_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id"),
        nullable=False,
    )

    task_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("academic_tasks.id"),
        nullable=False,
    )

    start_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    end_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
