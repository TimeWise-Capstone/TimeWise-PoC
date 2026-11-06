
"""SQLAlchemy writer for student-owned FA2 scheduling inputs."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.commitment import Commitment
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.availability import AvailabilityWindowRecord
from app.infrastructure.models.commitment import CommitmentRecord
from app.infrastructure.models.assessment import AssessmentRecord
from app.infrastructure.models.course import CourseRecord


class SqlAlchemySchedulingInputsWriter:
    """Persist FA2 scheduling inputs within a caller-managed transaction."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def save_task_for_student(
        self,
        student_id: UUID,
        task: AcademicTask,
    ) -> None:
        """Create or update a task while enforcing student ownership."""

        # A task may reference only a course owned by this student.
        owned_course = self._session.scalar(
            select(CourseRecord.id).where(
                CourseRecord.id == task.course_id,
                CourseRecord.student_id == student_id,
            )
        )

        if owned_course is None:
            raise ValueError(
                "Task course does not belong to the student."
            )

        # Any source assessment must belong to the task's course.
        if task.source_assessment_id is not None:
            owned_assessment = self._session.scalar(
                select(AssessmentRecord.id).where(
                    AssessmentRecord.id == task.source_assessment_id,
                    AssessmentRecord.course_id == task.course_id,
                    AssessmentRecord.confirmed.is_(True),
                )
            )

            if owned_assessment is None:
                raise ValueError(
                    "Source assessment must belong to the task course and be confirmed."
                )

        # Check whether this task already exists.
        record = self._session.get(
            AcademicTaskRecord,
            task.id,
        )

        if record is None:
            # Create a new student-owned academic task.
            record = AcademicTaskRecord(
                id=task.id,
                student_id=student_id,
                course_id=task.course_id,
                source_assessment_id=task.source_assessment_id,
                title=task.title,
                due_at=task.due_at,
                weight_percent=task.weight_percent,
                estimated_effort_minutes=task.estimated_effort_minutes,
                remaining_effort_minutes=task.remaining_effort_minutes,
                difficulty=task.difficulty,
            )

            self._session.add(record)

        else:
            # An existing task cannot be taken over by another student.
            if record.student_id != student_id:
                raise ValueError(
                    "Task cannot be saved for the specified student."
                )

            # Preserve the existing task-to-course ownership relationship.
            if record.course_id != task.course_id:
                raise ValueError(
                    "Cannot change a task's owning course."
                )

            # Update the task's scheduling information.
            record.source_assessment_id = task.source_assessment_id
            record.title = task.title
            record.due_at = task.due_at
            record.weight_percent = task.weight_percent
            record.estimated_effort_minutes = (
                task.estimated_effort_minutes
            )
            record.remaining_effort_minutes = (
                task.remaining_effort_minutes
            )
            record.difficulty = task.difficulty

        # Send changes to the database without committing.
        self._session.flush()

    def save_availability_for_student(
        self,
        student_id: UUID,
        availability: AvailabilityWindow,
    ) -> None:
        """Create or update a student-owned availability window."""

        if availability.student_id != student_id:
            raise ValueError(
                "Availability does not belong to the specified student."
            )

        record = self._session.get(
            AvailabilityWindowRecord,
            availability.id,
        )

        if record is None:
            record = AvailabilityWindowRecord(
                id=availability.id,
                student_id=student_id,
                start_at=availability.interval.start_at,
                end_at=availability.interval.end_at,
            )

            self._session.add(record)

        else:
            if record.student_id != student_id:
                raise ValueError(
                    "Cannot modify another student's availability."
                )

            record.start_at = availability.interval.start_at
            record.end_at = availability.interval.end_at

        self._session.flush()

    def save_commitment_for_student(
        self,
        student_id: UUID,
        commitment: Commitment,
    ) -> None:
        """Create or update a student-owned commitment."""

        if commitment.student_id != student_id:
            raise ValueError(
                "Commitment does not belong to the specified student."
            )

        record = self._session.get(
            CommitmentRecord,
            commitment.id,
        )

        if record is None:
            record = CommitmentRecord(
                id=commitment.id,
                student_id=student_id,
                title=commitment.title,
                start_at=commitment.interval.start_at,
                end_at=commitment.interval.end_at,
                confirmed=commitment.confirmed,
            )

            self._session.add(record)

        else:
            if record.student_id != student_id:
                raise ValueError(
                    "Cannot modify another student's commitment."
                )

            record.title = commitment.title
            record.start_at = commitment.interval.start_at
            record.end_at = commitment.interval.end_at
            record.confirmed = commitment.confirmed

        self._session.flush()
