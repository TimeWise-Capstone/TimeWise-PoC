"""Port for suggesting how long a task will really take (F-09).

FA2 depends on this interface, not on a specific model, so the
estimator can be swapped or retrained without changing FA2 code.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from app.domain.estimation.effort import (
    EffortEstimate,
    EffortSample,
    EffortTask,
)


class EffortEstimator(Protocol):
    """Suggest effort for one task from one student's own history."""

    def estimate(
        self,
        task: EffortTask,
        history: Sequence[EffortSample],
        now: datetime,
    ) -> EffortEstimate:
        """Return a suggestion. history must belong to the same student
        and must not include the task itself."""
        ...
