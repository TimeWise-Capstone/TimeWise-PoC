
"""Persistent student record for TimeWise."""

from uuid import UUID

from sqlalchemy import Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.orm_base import Base


class StudentRecord(Base):
    """Stable database identity for a TimeWise student."""

    __tablename__ = "students"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
    )
