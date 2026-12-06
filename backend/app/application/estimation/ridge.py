"""Small ridge regression for one student's history, in plain numpy.

The model learns how far each task's log ratio sits from a prior (the
baseline), so with weak evidence it stays close to the baseline instead
of overreacting. One student has tens of tasks at most, so a closed-form
fit is instant and needs no ML framework.
"""

from collections.abc import Sequence

import numpy as np


DEFAULT_ALPHA = 2.0


class RidgeRegression:
    """Linear model with an L2 penalty on every weight, intercept included.

    Penalising the intercept too means a model with no signal predicts
    the prior exactly.
    """

    def __init__(self, alpha: float = DEFAULT_ALPHA) -> None:
        if alpha <= 0:
            raise ValueError("Alpha must be positive")

        self._alpha = alpha
        self._prior = 0.0
        self._mean: np.ndarray | None = None
        self._scale: np.ndarray | None = None
        self._weights: np.ndarray | None = None

    @property
    def is_fitted(self) -> bool:
        return self._weights is not None

    def fit(
        self,
        features: Sequence[Sequence[float]],
        targets: Sequence[float],
        prior: float = 0.0,
    ) -> "RidgeRegression":
        x = np.asarray(features, dtype=float)
        y = np.asarray(targets, dtype=float)

        if x.ndim != 2 or len(x) == 0 or len(x) != len(y):
            raise ValueError("Need one feature row per target")

        # Standardise so one penalty fits features on different scales.
        # A constant column (e.g. every task difficulty 3) gets scale 1.
        self._mean = x.mean(axis=0)
        scale = x.std(axis=0)
        self._scale = np.where(scale > 0, scale, 1.0)
        self._prior = float(prior)

        design = self._design(x)
        penalty = self._alpha * np.eye(design.shape[1])

        self._weights = np.linalg.solve(
            design.T @ design + penalty,
            design.T @ (y - self._prior),
        )

        return self

    def predict(self, features: Sequence[Sequence[float]]) -> np.ndarray:
        if not self.is_fitted:
            raise RuntimeError("Fit the model before predicting")

        x = np.asarray(features, dtype=float)

        return self._prior + self._design(x) @ self._weights

    def _design(self, x: np.ndarray) -> np.ndarray:
        scaled = (x - self._mean) / self._scale

        return np.hstack([np.ones((len(scaled), 1)), scaled])
