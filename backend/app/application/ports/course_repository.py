
"""Application persistence contract for student-owned courses."""

from typing import Protocol
from uuid import UUID

from app.domain.academic.course import Course


class CourseRepository(Protocol):
    """Access academic courses within a student's ownership scope."""

    def get_for_student(
        self,
        student_id: UUID,
        course_id: UUID,
    ) -> Course | None:
        """Return a course only when owned by the student."""
        ...

    def list_for_student(
        self,
        student_id: UUID,
    ) -> tuple[Course, ...]:
        """Return the student's academic courses."""
        ...

    def save_for_student(
        self,
        student_id: UUID,
        course: Course,
    ) -> None:
        """Create or update a student-owned course.

        Implementations must reject attempts to overwrite
        a course belonging to another student.

        Transactions are committed by the caller.
        """
        ...
    
    def delete_for_student(
        self,
        student_id: UUID,
        course_id: UUID,
    ) -> None:
        """Delete a student-owned course.

        Transactions are committed by the caller.
        """
        ...

    def has_planning_tasks(
        self,
        student_id: UUID,
        course_id: UUID,
    ) -> bool:
        """Return True when FA2 academic tasks reference the course."""
        ...