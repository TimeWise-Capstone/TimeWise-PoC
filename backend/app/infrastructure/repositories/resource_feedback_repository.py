"""SQLAlchemy persistence for student-owned FA4 feedback."""

from datetime import timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.resources.resource_feedback import ResourceFeedback
from app.infrastructure.models.resource_feedback import ResourceFeedbackRecord


class SqlAlchemyResourceFeedbackRepository:
    """Upsert feedback inside a caller-managed transaction."""

    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _to_domain(record: ResourceFeedbackRecord) -> ResourceFeedback:
        recorded_at = record.recorded_at

        # Times are always written in UTC; some drivers (SQLite)
        # return them without tzinfo.
        if recorded_at.tzinfo is None:
            recorded_at = recorded_at.replace(tzinfo=timezone.utc)

        return ResourceFeedback(
            id=record.id,
            resource_id=record.resource_id,
            helpful=record.helpful,
            topic=record.topic,
            recorded_at=recorded_at,
            comment=record.comment,
        )

    def save_for_student(
        self,
        student_id: UUID,
        feedback: ResourceFeedback,
    ) -> ResourceFeedback:
        statement = select(ResourceFeedbackRecord).where(
            ResourceFeedbackRecord.student_id == student_id,
            ResourceFeedbackRecord.resource_id == feedback.resource_id,
        )
        record = self._session.scalar(statement)

        if record is None:
            record = ResourceFeedbackRecord(
                id=feedback.id,
                student_id=student_id,
                resource_id=feedback.resource_id,
            )
            self._session.add(record)

        # A retry or a changed opinion updates the existing entry.
        record.helpful = feedback.helpful
        record.topic = feedback.topic
        record.comment = feedback.comment
        record.recorded_at = feedback.recorded_at

        # The repository must not commit independently.
        self._session.flush()

        return self._to_domain(record)

    def list_for_student(
        self,
        student_id: UUID,
    ) -> tuple[ResourceFeedback, ...]:
        statement = (
            select(ResourceFeedbackRecord)
            .where(ResourceFeedbackRecord.student_id == student_id)
            .order_by(
                ResourceFeedbackRecord.recorded_at.desc(),
                ResourceFeedbackRecord.id,
            )
        )

        return tuple(
            self._to_domain(record)
            for record in self._session.scalars(statement).all()
        )
