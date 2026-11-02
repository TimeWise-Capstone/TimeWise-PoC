
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import timedelta, timezone
from uuid import UUID

from app.domain.planning.study_block import StudyBlock


@dataclass(frozen=True, slots=True)
class StudyPlan:
    """A student's collection of nonoverlapping study blocks."""

    id: UUID
    student_id: UUID
    blocks: tuple[StudyBlock, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("Study plan ID must be a UUID")

        if not isinstance(self.student_id, UUID):
            raise ValueError("Student ID must be a UUID")

        if not isinstance(self.blocks, tuple):
            raise ValueError("Study blocks must be a tuple")

        if not all(isinstance(block, StudyBlock) for block in self.blocks):
            raise ValueError("All plan entries must be StudyBlock instances")

        if any(block.student_id != self.student_id for block in self.blocks):
            raise ValueError("Study block belongs to another student")

        identifiers = [block.id for block in self.blocks]

        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Duplicate StudyBlock IDs are not allowed")

        ordered = tuple(
            sorted(
                self.blocks,
                key=lambda block: (
                    block.interval.start_at.astimezone(timezone.utc),
                    block.id.int,
                ),
            )
        )

        for previous, current in zip(ordered, ordered[1:]):
            if previous.interval.overlaps(current.interval):
                raise ValueError("Study blocks must not overlap")

        object.__setattr__(self, "blocks", ordered)

    @property
    def total_duration(self) -> timedelta:
        """Total study time represented by the plan."""
        return sum(
            (block.duration for block in self.blocks),
            timedelta(),
        )

    def with_block(self, block: StudyBlock) -> StudyPlan:
        """Return a new plan containing an additional study block."""
        return replace(
            self,
            blocks=(*self.blocks, block),
        )
