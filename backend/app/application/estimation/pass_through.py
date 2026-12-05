"""Default estimator: return the student's own estimate unchanged."""

from collections.abc import Sequence
from datetime import datetime

from app.domain.estimation.effort import (
    EffortEstimate,
    EffortSample,
    EffortTask,
    EstimateSource,
)


NOT_ENOUGH_HISTORY = (
    "Not enough study history yet, so this is your own estimate."
)


def student_estimate(
    task: EffortTask,
    history_size: int,
    reason: str = NOT_ENOUGH_HISTORY,
) -> EffortEstimate:
    """The cold-start answer, shared by every estimator."""

    return EffortEstimate(
        task_id=task.task_id,
        student_estimate_minutes=task.estimated_effort_minutes,
        suggested_minutes=task.estimated_effort_minutes,
        has_enough_history=False,
        source=EstimateSource.STUDENT_ESTIMATE,
        history_size=history_size,
        reason=reason,
    )


class PassThroughEffortEstimator:
    """Ships first so FA2 can integrate before any model exists."""

    def estimate(
        self,
        task: EffortTask,
        history: Sequence[EffortSample],
        now: datetime,
    ) -> EffortEstimate:
        return student_estimate(task, len(history))
