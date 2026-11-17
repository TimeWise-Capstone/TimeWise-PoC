"""Application contract for reading course/task text used by FA4."""

from typing import Protocol
from uuid import UUID


class StudyContextReader(Protocol):
    """Read-only, student-scoped context from FA1/FA2 data."""

    def course_context(
        self,
        student_id: UUID,
        course_id: UUID,
    ) -> str | None:
        """Return searchable course text, or None if not owned."""
        ...

    def task_context(
        self,
        student_id: UUID,
        task_id: UUID,
    ) -> str | None:
        """Return searchable task text, or None if not owned."""
        ...
