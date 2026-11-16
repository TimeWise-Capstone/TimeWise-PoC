"""SQLAlchemy read access to the FA4 learning-resource catalog."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.resources.learning_resource import (
    LearningResource,
    ResourceFormat,
)
from app.infrastructure.models.learning_resource import LearningResourceRecord


class SqlAlchemyResourceCatalog:
    """Load active resources as validated domain objects."""

    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(record: LearningResourceRecord) -> LearningResource:
        return LearningResource(
            id=record.id,
            title=record.title,
            url=record.url,
            provider=record.provider,
            format=ResourceFormat(record.format),
            topics=tuple(record.topics),
            description=record.description,
            difficulty=record.difficulty,
            is_general=record.is_general,
        )

    def list_active(self) -> tuple[LearningResource, ...]:
        statement = (
            select(LearningResourceRecord)
            .where(LearningResourceRecord.is_active.is_(True))
            .order_by(
                func.lower(LearningResourceRecord.title),
                LearningResourceRecord.id,
            )
        )

        return tuple(
            self._to_domain(record)
            for record in self._session.scalars(statement).all()
        )

    def get(self, resource_id: UUID) -> LearningResource | None:
        statement = select(LearningResourceRecord).where(
            LearningResourceRecord.id == resource_id,
            LearningResourceRecord.is_active.is_(True),
        )
        record = self._session.scalar(statement)

        return None if record is None else self._to_domain(record)
