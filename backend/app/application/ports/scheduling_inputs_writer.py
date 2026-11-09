
"""Application contract for writing persistent FA2 scheduling inputs."""

from typing import Protocol
from uuid import UUID

from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.commitment import Commitment


class SchedulingInputsWriter(Protocol):
    """Persist student-owned scheduling inputs."""

    def save_task_for_student(
        self,
        student_id: UUID,
        task: AcademicTask,
    ) -> None:
        """Create or update a task within the student's ownership scope."""
        ...

    def save_availability_for_student(
        self,
        student_id: UUID,
        availability: AvailabilityWindow,
    ) -> None:
        """Create or update a student-owned availability window."""
        ...

    def save_commitment_for_student(
        self,
        student_id: UUID,
        commitment: Commitment,
    ) -> None:
        """Create or update a student-owned commitment."""
        ...
