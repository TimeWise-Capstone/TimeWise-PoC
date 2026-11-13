"""Persistent curated learning-resource catalog for FA4."""

from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, JSON, SmallInteger, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql.expression import false, true

from app.infrastructure.orm_base import Base


class LearningResourceRecord(Base):
    """A real, source-backed resource that FA4 may recommend."""

    __tablename__ = "learning_resources"
    __table_args__ = (
        CheckConstraint(
            "difficulty BETWEEN 1 AND 5",
            name="difficulty_range",
        ),
        CheckConstraint(
            "url LIKE 'https://%'",
            name="url_https",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    url: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    provider: Mapped[str] = mapped_column(String(100), nullable=False)
    format: Mapped[str] = mapped_column(String(20), nullable=False)
    topics: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    difficulty: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    is_general: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=false(), default=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=true(), default=True,
    )
