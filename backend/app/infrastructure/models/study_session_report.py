"""Historical FA2 study-session report persistence."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.orm_base import Base


class StudySessionReportRecord(Base):
    """One report for a block in one historical plan revision.

    Ownership and planned duration must be validated against the
    historical revision block by the application repository.
    """

    __tablename__ = "study_session_reports"

    __table_args__ = (
        ForeignKeyConstraint(
            ["revision_id", "block_id"],
            [
                "study_plan_revision_blocks.revision_id",
                "study_plan_revision_blocks.block_id",
            ],
            name="fk_session_reports_revision_block",
        ),
        CheckConstraint(
            "planned_minutes > 0",
            name="positive_planned_minutes",
        ),
        CheckConstraint(
            "completed_minutes >= 0 "
            "AND completed_minutes <= planned_minutes",
            name="valid_completed_minutes",
        ),
        CheckConstraint(
            "outcome IN "
            "('completed', 'partially_completed', 'missed')",
            name="valid_outcome",
        ),
        CheckConstraint(
            "(outcome = 'completed' "
            "AND completed_minutes = planned_minutes) "
            "OR (outcome = 'missed' "
            "AND completed_minutes = 0) "
            "OR (outcome = 'partially_completed' "
            "AND completed_minutes > 0 "
            "AND completed_minutes < planned_minutes)",
            name="outcome_matches_progress",
        ),
    )

    revision_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    block_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    outcome: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
    )

    planned_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    completed_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )