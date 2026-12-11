"""Baseline estimator: the student's own actual/planned ratio.

With little history the ratio is pulled toward 1.0 (the student's own
estimate), so a couple of odd tasks can't swing the suggestion.
"""

from collections.abc import Sequence
from datetime import datetime

from app.application.estimation.pass_through import student_estimate
from app.domain.estimation.effort import (
    EffortEstimate,
    EffortSample,
    EffortTask,
    EstimateSource,
)


MIN_HISTORY = 3
PRIOR_TASKS = 3
MIN_RATIO = 0.5
MAX_RATIO = 2.0


def clamp_ratio(ratio: float) -> float:
    return min(max(ratio, MIN_RATIO), MAX_RATIO)


def to_minutes(estimate_minutes: int, ratio: float) -> int:
    """Scale the student's estimate, rounded to 5 minutes (at least 5)."""

    return max(5, 5 * round(estimate_minutes * ratio / 5))


def shrunk_ratio(history: Sequence[EffortSample]) -> float:
    """Average task ratio, blended with PRIOR_TASKS imaginary tasks
    that went exactly as planned."""

    total = sum(sample.ratio for sample in history)

    return clamp_ratio((total + PRIOR_TASKS) / (len(history) + PRIOR_TASKS))


def describe_ratio(ratio: float, history_size: int) -> str:
    percent = round(ratio * 100)

    return (
        f"Based on your last {history_size} tasks, you usually spend "
        f"about {percent}% of the time you plan."
    )


class RatioBaselineEstimator:
    """Simple, explainable, and the bar any model has to beat."""

    def __init__(self, min_history: int = MIN_HISTORY) -> None:
        if min_history < 1:
            raise ValueError("Minimum history must be at least 1")

        self._min_history = min_history

    def estimate(
        self,
        task: EffortTask,
        history: Sequence[EffortSample],
        now: datetime,
    ) -> EffortEstimate:
        if len(history) < self._min_history:
            return student_estimate(task, len(history))

        ratio = shrunk_ratio(history)

        return EffortEstimate(
            task_id=task.task_id,
            student_estimate_minutes=task.estimated_effort_minutes,
            suggested_minutes=to_minutes(task.estimated_effort_minutes, ratio),
            has_enough_history=True,
            source=EstimateSource.BASELINE,
            history_size=len(history),
            reason=describe_ratio(ratio, len(history)),
        )
