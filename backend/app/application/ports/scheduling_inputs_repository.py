
"""Application contract for loading persistent FA2 scheduling inputs."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.commitment import Commitment


@dataclass(frozen=True, slots=True)
class SchedulingSnapshot:
    """Scheduling inputs belonging to one student."""

    tasks: tuple[AcademicTask, ...]
    availability: tuple[AvailabilityWindow, ...]
    commitments: tuple[Commitment, ...]


class SchedulingInputsRepository(Protocol):
    """Read student-scoped scheduling data without exposing SQLAlchemy."""

    def load_for_student(
        self,
        student_id: UUID,
    ) -> SchedulingSnapshot:
        """Return only the specified student's scheduling inputs."""
        ...
