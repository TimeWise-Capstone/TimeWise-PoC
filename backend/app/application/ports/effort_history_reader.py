"""Application contract for reading one student's effort history."""

from typing import Protocol
from uuid import UUID

from app.domain.estimation.effort import EffortTask
from app.domain.estimation.history import SessionHistoryRow


class EffortHistoryReader(Protocol):
    """Read-only, student-scoped. Never returns another student's data."""

    def get_task(
        self,
        student_id: UUID,
        task_id: UUID,
    ) -> EffortTask | None:
        """Return the task, or None if missing or not owned."""
        ...

    def list_session_rows(
        self,
        student_id: UUID,
        exclude_task_id: UUID | None = None,
    ) -> tuple[SessionHistoryRow, ...]:
        """Return every reported session on the student's own tasks,
        leaving out exclude_task_id."""
        ...
