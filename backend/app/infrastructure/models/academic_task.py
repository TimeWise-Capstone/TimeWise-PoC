
"""Persistent FA2 academic scheduling task."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.orm_base import Base


class AcademicTaskRecord(Base):
    """Database representation of a schedulable academic task."""

    __tablename__ = "academic_tasks"

    __table_args__ = (
        CheckConstraint(
            "length(trim(title)) > 0",
            name="title_not_blank",
        ),
        CheckConstraint(
            "weight_percent BETWEEN 0 AND 100",
            name="weight_percent_range",
        ),
        CheckConstraint(
            "estimated_effort_minutes > 0",
            name="positive_estimated_effort",
        ),
        CheckConstraint(
            "remaining_effort_minutes >= 0",
            name="nonnegative_remaining_effort",
        ),
        CheckConstraint(
            "difficulty BETWEEN 1 AND 5",
            name="difficulty_range",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id"),
        nullable=False,
        index=True,
    )

    course_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("courses.id"),
        nullable=False,
        index=True,
    )

    source_assessment_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("assessments.id"),
        nullable=True,
    )

    title: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    weight_percent: Mapped[Decimal] = mapped_column(
        Numeric,
        nullable=False,
    )

    estimated_effort_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    remaining_effort_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    difficulty: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
