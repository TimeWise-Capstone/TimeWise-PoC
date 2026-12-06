"""FA4 use case: Suggest Effort Estimate (F-09)."""

from datetime import datetime
from uuid import UUID

from app.application.estimation.errors import EffortTaskNotFoundError
from app.application.ports.effort_estimator import EffortEstimator
from app.application.ports.effort_history_reader import EffortHistoryReader
from app.domain.estimation.effort import EffortEstimate
from app.domain.estimation.history import build_samples


class EstimateEffort:
    """Load one student's history and suggest effort for one task."""

    def __init__(
        self,
        reader: EffortHistoryReader,
        estimator: EffortEstimator,
    ) -> None:
        self._reader = reader
        self._estimator = estimator

    def estimate(
        self,
        student_id: UUID,
        task_id: UUID,
        now: datetime,
    ) -> EffortEstimate:
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("Current time must include a timezone")

        task = self._reader.get_task(student_id, task_id)

        if task is None:
            raise EffortTaskNotFoundError("Task not found.")

        # The task itself is left out so its own sessions can't decide
        # its suggestion.
        history = build_samples(
            self._reader.list_session_rows(student_id, exclude_task_id=task_id)
        )

        return self._estimator.estimate(task, history, now)
