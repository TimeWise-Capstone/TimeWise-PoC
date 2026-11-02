
from __future__ import annotations

from datetime import timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.priority import (
    FactorContribution,
    PriorityContext,
    PriorityExplanation,
    PriorityFactor,
)


PRIORITY_POLICY_VERSION = "m3-provisional-v1"


def score_task(
    task: AcademicTask,
    context: PriorityContext,
) -> PriorityExplanation:
    """Score a task using a deterministic, explainable 100-point policy."""

    if not isinstance(task, AcademicTask):
        raise TypeError("Expected an AcademicTask")

    if not isinstance(context, PriorityContext):
        raise TypeError("Expected a PriorityContext")

    if task.is_complete:
        return PriorityExplanation(
            task_id=task.id,
            context=context,
            contributions=(
                FactorContribution(
                    PriorityFactor.REMAINING_EFFORT,
                    Decimal("0"),
                    "Task is complete and requires no further study.",
                ),
            ),
        )

    now = context.evaluated_at.astimezone(timezone.utc)
    due = task.due_at.astimezone(timezone.utc)
    time_left = due - now

    # 1. Deadline urgency: 0–40 points.
    if time_left <= timedelta(0):
        deadline_points = Decimal("40")
        deadline_reason = (
            "Deadline has passed; recovery or overdue action is needed."
        )
    elif time_left <= timedelta(days=1):
        deadline_points = Decimal("35")
        deadline_reason = "Deadline is within 24 hours."
    elif time_left <= timedelta(days=3):
        deadline_points = Decimal("28")
        deadline_reason = "Deadline is within 3 days."
    elif time_left <= timedelta(days=7):
        deadline_points = Decimal("18")
        deadline_reason = "Deadline is within 7 days."
    else:
        deadline_points = Decimal("6")
        deadline_reason = "Deadline is more than 7 days away."

    # 2. Grade weight: 0–20 points.
    weight_points = task.weight_percent / Decimal("5")

    # 3. Remaining effort: 0–15 points.
    # One point per 40 minutes, capped at 600 minutes.
    effort_points = (
        Decimal(min(task.remaining_effort_minutes, 600))
        / Decimal("40")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    # 4. Difficulty: 2–10 points for an active task.
    difficulty_points = Decimal(task.difficulty * 2)

    # 5. Capacity pressure: 0–15 points.
    available = context.available_minutes_before_deadline
    required = task.remaining_effort_minutes
    shortfall = max(0, required - available)

    if shortfall > 0:
        capacity_points = Decimal("15")
        capacity_reason = (
            f"Insufficient study capacity: {shortfall} minutes "
            "cannot fit before the deadline."
        )
    elif available == required:
        capacity_points = Decimal("10")
        capacity_reason = (
            "Available capacity exactly matches the remaining effort."
        )
    elif available < required * 2:
        capacity_points = Decimal("5")
        capacity_reason = (
            "Study capacity is limited relative to remaining effort."
        )
    else:
        capacity_points = Decimal("0")
        capacity_reason = (
            "Available study capacity provides sufficient buffer."
        )

    contributions = (
        FactorContribution(
            PriorityFactor.DEADLINE,
            deadline_points,
            deadline_reason,
        ),
        FactorContribution(
            PriorityFactor.WEIGHT,
            weight_points,
            f"Assessment weight is {task.weight_percent}%.",
        ),
        FactorContribution(
            PriorityFactor.REMAINING_EFFORT,
            effort_points,
            f"{required} minutes of study effort remain.",
        ),
        FactorContribution(
            PriorityFactor.DIFFICULTY,
            difficulty_points,
            f"Student-reported difficulty is {task.difficulty}/5.",
        ),
        FactorContribution(
            PriorityFactor.CAPACITY,
            capacity_points,
            capacity_reason,
        ),
    )

    return PriorityExplanation(
        task_id=task.id,
        context=context,
        contributions=contributions,
    )
