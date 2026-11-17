"""FA4 use case: record whether a recommended resource helped."""

from collections.abc import Callable
from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.application.ports.resource_catalog import ResourceCatalog
from app.application.ports.resource_feedback_repository import (
    ResourceFeedbackRepository,
)
from app.application.resources.errors import ResourceNotFoundError
from app.domain.resources.resource_feedback import ResourceFeedback


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class RecordResourceFeedback:
    """Validate and persist one feedback entry per student and resource."""

    def __init__(
        self,
        catalog: ResourceCatalog,
        repository: ResourceFeedbackRepository,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._catalog = catalog
        self._repository = repository
        self._clock = clock

    def record(
        self,
        student_id: UUID,
        resource_id: UUID,
        helpful: bool,
        topic: str,
        comment: str | None = None,
    ) -> ResourceFeedback:
        if self._catalog.get(resource_id) is None:
            raise ResourceNotFoundError("Resource not found.")

        feedback = ResourceFeedback(
            id=uuid4(),
            resource_id=resource_id,
            helpful=helpful,
            topic=topic,
            recorded_at=self._clock(),
            comment=comment,
        )

        return self._repository.save_for_student(student_id, feedback)
