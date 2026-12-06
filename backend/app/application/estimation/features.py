"""Model features for effort estimation.

Course is left out on purpose: one student has too few tasks per
course to learn a separate effect for each, so it would only add noise.
"""

import math
from datetime import datetime, timedelta

from app.domain.estimation.effort import EffortSample, EffortTask


FEATURE_NAMES = (
    "difficulty",
    "weight_percent",
    "log_estimated_minutes",
    "lead_days",
)

MAX_LEAD_DAYS = 30.0
DAY = timedelta(days=1)


def _features(
    difficulty: int,
    weight_percent,
    estimated_effort_minutes: int,
    lead_days: float,
) -> tuple[float, ...]:
    return (
        float(difficulty),
        float(weight_percent),
        math.log(estimated_effort_minutes),
        min(max(lead_days, 0.0), MAX_LEAD_DAYS),
    )


def sample_features(sample: EffortSample) -> tuple[float, ...]:
    return _features(
        sample.difficulty,
        sample.weight_percent,
        sample.estimated_effort_minutes,
        sample.lead_days,
    )


def task_features(task: EffortTask, now: datetime) -> tuple[float, ...]:
    """Lead days for a future task is half the time left, which is the
    average lead if the student spreads their sessions out evenly."""

    days_left = (task.due_at - now) / DAY

    return _features(
        task.difficulty,
        task.weight_percent,
        task.estimated_effort_minutes,
        days_left / 2,
    )
