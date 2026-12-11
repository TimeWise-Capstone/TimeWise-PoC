"""Validate historical generation evidence before FA2 recovery proposals."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

from app.domain.planning.study_allocator import TaskAllocation
from app.domain.planning.study_plan import StudyPlan


MINUTE = timedelta(minutes=1)


class RecoveryEvidenceError(ValueError):
    """Historical evidence is missing or inconsistent; review is required."""


@dataclass(frozen=True, slots=True)
class RecoveryGenerationEvidence:
    """Validated allocation evidence from one saved plan generation."""

    evaluated_at: datetime
    allocations: tuple[TaskAllocation, ...]


def parse_recovery_generation_snapshot(
    *,
    plan: StudyPlan,
    snapshot: dict | None,
) -> RecoveryGenerationEvidence:
    """Reconstruct allocations without altering or trusting current plan data.

    The caller must supply the immutable plan and snapshot from the same
    historical revision. Current task ownership and freshness are checked
    by the future recovery orchestration layer.
    """

    if not isinstance(plan, StudyPlan):
        raise TypeError("Expected a historical StudyPlan.")

    if not isinstance(snapshot, dict):
        raise RecoveryEvidenceError(
            "Historical generation snapshot is missing."
        )

    if type(snapshot.get("schema_version")) is not int or (
        snapshot["schema_version"] != 1
    ):
        raise RecoveryEvidenceError(
            "Unsupported historical generation snapshot version."
        )

    raw_time = snapshot.get("evaluated_at")

    if not isinstance(raw_time, str):
        raise RecoveryEvidenceError(
            "Historical evaluation timestamp is missing."
        )

    try:
        evaluated_at = datetime.fromisoformat(raw_time)
    except ValueError as exc:
        raise RecoveryEvidenceError(
            "Invalid historical evaluation timestamp."
        ) from exc

    if (
        evaluated_at.tzinfo is None
        or evaluated_at.utcoffset() is None
    ):
        raise RecoveryEvidenceError(
            "Historical evaluation timestamp must be timezone-aware."
        )

    evaluated_at = evaluated_at.astimezone(timezone.utc)

    entries = snapshot.get("allocations")

    if not isinstance(entries, list):
        raise RecoveryEvidenceError(
            "Historical generation allocations are missing."
        )

    allocations = []
    seen_tasks = set()

    expected_fields = {
        "task_id",
        "allocated_minutes",
        "unallocated_minutes",
    }

    for entry in entries:
        if (
            not isinstance(entry, dict)
            or set(entry) != expected_fields
        ):
            raise RecoveryEvidenceError(
                "Invalid historical generation allocation structure."
            )

        raw_task_id = entry["task_id"]

        if not isinstance(raw_task_id, str):
            raise RecoveryEvidenceError(
                "Historical allocation task ID must be a UUID string."
            )

        try:
            task_id = UUID(raw_task_id)
        except ValueError as exc:
            raise RecoveryEvidenceError(
                "Invalid historical allocation task ID."
            ) from exc

        if task_id in seen_tasks:
            raise RecoveryEvidenceError(
                "Duplicate historical generation allocation."
            )

        seen_tasks.add(task_id)

        allocated = entry["allocated_minutes"]
        unallocated = entry["unallocated_minutes"]

        if (
            type(allocated) is not int
            or type(unallocated) is not int
            or allocated < 0
            or unallocated < 0
        ):
            raise RecoveryEvidenceError(
                "Historical allocation minutes must be nonnegative integers."
            )

        allocations.append(
            TaskAllocation(
                task_id=task_id,
                allocated_minutes=allocated,
                unallocated_minutes=unallocated,
            )
        )

    # Calculate the actual archived block minutes per task.
    archived_minutes = defaultdict(int)

    for block in plan.blocks:
        minutes, remainder = divmod(block.duration, MINUTE)

        if minutes <= 0 or remainder:
            raise RecoveryEvidenceError(
                "Historical block duration must use positive whole minutes."
            )

        archived_minutes[block.task_id] += minutes

    # No historical block may be silently excluded from the snapshot.
    if not set(archived_minutes).issubset(seen_tasks):
        raise RecoveryEvidenceError(
            "Historical plan contains tasks absent from its allocation snapshot."
        )

    for allocation in allocations:
        actual = archived_minutes.get(allocation.task_id, 0)

        if actual != allocation.allocated_minutes:
            raise RecoveryEvidenceError(
                "Historical allocated minutes differ from archived blocks."
            )

    return RecoveryGenerationEvidence(
        evaluated_at=evaluated_at,
        allocations=tuple(allocations),
    )