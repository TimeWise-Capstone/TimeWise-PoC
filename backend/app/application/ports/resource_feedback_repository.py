"""Application contract for persisting student resource feedback."""

from typing import Protocol
from uuid import UUID

from app.domain.resources.resource_feedback import ResourceFeedback


class ResourceFeedbackRepository(Protocol):
    """Store feedback within a student's ownership scope."""

    def save_for_student(
        self,
        student_id: UUID,
        feedback: ResourceFeedback,
    ) -> ResourceFeedback:
        """Create or replace the student's feedback for one resource.

        A student keeps one feedback entry per resource, so a retried
        request updates the same entry instead of adding a duplicate.
        Transactions are committed by the caller.
        """
        ...

    def list_for_student(
        self,
        student_id: UUID,
    ) -> tuple[ResourceFeedback, ...]:
        """Return only the student's saved feedback."""
        ...
