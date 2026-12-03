"""FA3 persistent reminder/notification preferences per student."""

from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.orm_base import Base


class ReminderPreferenceRecord(Base):
    """One row per student holds that student's reminder settings.

    Owned by FA3. Reminder delivery itself is a separate concern; this
    table only captures what the student wants delivered.
    """

    __tablename__ = "reminder_preferences"

    __table_args__ = (
        CheckConstraint(
            "lead_time_minutes >= 0 AND lead_time_minutes <= 1440",
            name="reminder_lead_time_range",
        ),
    )

    student_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("students.id", ondelete="CASCADE"),
        primary_key=True,
    )

    lead_time_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=15,
    )

    in_app_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )

    email_summary_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )

    push_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
