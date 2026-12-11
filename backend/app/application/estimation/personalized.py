"""Personal estimator: ridge model or baseline, chosen per student.

The ridge model is only trusted when it beats the baseline on the
student's own history, tested leave-one-out (predict each past task
from all the others). Otherwise the baseline answers, so the model can
never make a student's suggestions worse than the simple ratio.
"""

import math
from collections.abc import Sequence
from datetime import datetime

from app.application.estimation.baseline import (
    MIN_HISTORY,
    RatioBaselineEstimator,
    clamp_ratio,
    shrunk_ratio,
    to_minutes,
)
from app.application.estimation.features import sample_features, task_features
from app.application.estimation.pass_through import student_estimate
from app.application.estimation.ridge import DEFAULT_ALPHA, RidgeRegression
from app.domain.estimation.effort import (
    EffortEstimate,
    EffortSample,
    EffortTask,
    EstimateSource,
)


MIN_MODEL_HISTORY = 8

# The model must cut the baseline's error by at least this much.
REQUIRED_IMPROVEMENT = 0.02


def log_ratio(sample: EffortSample) -> float:
    return math.log(clamp_ratio(sample.ratio))


def fit_ridge(
    history: Sequence[EffortSample],
    alpha: float = DEFAULT_ALPHA,
) -> RidgeRegression:
    """Fit on log ratios around the baseline's log ratio."""

    return RidgeRegression(alpha).fit(
        [sample_features(sample) for sample in history],
        [log_ratio(sample) for sample in history],
        prior=math.log(shrunk_ratio(history)),
    )


def leave_one_out_errors(
    history: Sequence[EffortSample],
    alpha: float = DEFAULT_ALPHA,
) -> tuple[float, float]:
    """Mean absolute log-ratio error for (baseline, ridge)."""

    baseline_total = 0.0
    ridge_total = 0.0

    for index, held_out in enumerate(history):
        others = [*history[:index], *history[index + 1:]]
        actual = log_ratio(held_out)

        baseline_total += abs(math.log(shrunk_ratio(others)) - actual)

        predicted = fit_ridge(others, alpha).predict(
            [sample_features(held_out)]
        )[0]
        ridge_total += abs(predicted - actual)

    return baseline_total / len(history), ridge_total / len(history)


class PersonalizedEffortEstimator:
    """The estimator FA2 uses: student estimate, baseline or ridge."""

    def __init__(
        self,
        min_history: int = MIN_HISTORY,
        min_model_history: int = MIN_MODEL_HISTORY,
        alpha: float = DEFAULT_ALPHA,
    ) -> None:
        if min_model_history < max(min_history, 3):
            raise ValueError(
                "Model history must be at least the baseline history and 3"
            )

        self._baseline = RatioBaselineEstimator(min_history)
        self._min_history = min_history
        self._min_model_history = min_model_history
        self._alpha = alpha

    def estimate(
        self,
        task: EffortTask,
        history: Sequence[EffortSample],
        now: datetime,
    ) -> EffortEstimate:
        if len(history) < self._min_history:
            return student_estimate(task, len(history))

        if len(history) < self._min_model_history:
            return self._baseline.estimate(task, history, now)

        baseline_error, ridge_error = leave_one_out_errors(
            history,
            self._alpha,
        )

        if ridge_error > baseline_error * (1 - REQUIRED_IMPROVEMENT):
            return self._baseline.estimate(task, history, now)

        model = fit_ridge(history, self._alpha)
        predicted = model.predict([task_features(task, now)])[0]
        ratio = clamp_ratio(math.exp(predicted))
        percent = round(ratio * 100)

        return EffortEstimate(
            task_id=task.task_id,
            student_estimate_minutes=task.estimated_effort_minutes,
            suggested_minutes=to_minutes(task.estimated_effort_minutes, ratio),
            has_enough_history=True,
            source=EstimateSource.PERSONAL_MODEL,
            history_size=len(history),
            reason=(
                f"Based on your last {len(history)} tasks, tasks like this "
                f"one usually take you about {percent}% of the time you plan."
            ),
        )
