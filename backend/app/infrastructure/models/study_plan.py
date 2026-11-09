
"""Persistent FA2 study plan."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, JSON, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.orm_base import Base


class StudyPlanRecord(Base):
    """Student-owned generated study plan."""

    __tablename__ = "study_plans"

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

    result_snapshot: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    last_generated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
