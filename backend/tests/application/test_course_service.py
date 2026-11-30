"""Unit tests for FA1 course removal rules."""

from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.intake.assessment_service import CourseNotFound
from app.application.intake.course_service import (
    CourseHasPlanningData,
    CourseService,
)
from app.domain.academic.assessment import Assessment
from app.domain.academic.course import Course


STUDENT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
STUDENT_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
COURSE_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")


def make_assessment(confirmed: bool = False) -> Assessment:
    return Assessment(
        id=uuid4(),
        course_id=COURSE_ID,
        title="Midterm Exam",
        due_at=datetime(2026, 12, 4, 17, tzinfo=timezone.utc),
        weight_percent=Decimal("25"),
        estimated_effort_minutes=180,
        difficulty=3,
        confirmed=confirmed,
    )


class FakeCourseRepository:
    """Test-only repository; not persistent storage."""

    def __init__(self, has_tasks: bool = False) -> None:
        self.courses = {
            (STUDENT_A, COURSE_ID): Course(
                id=COURSE_ID,
                code="INFO49635",
                name="Capstone Project",
                term="Fall 2026",
            )
        }
        self.has_tasks = has_tasks
        self.deleted: list[UUID] = []

    def get_for_student(self, student_id, course_id):
        return self.courses.get((student_id, course_id))

    def has_planning_tasks(self, student_id, course_id):
        return self.has_tasks

    def delete_for_student(self, student_id, course_id):
        del self.courses[(student_id, course_id)]
        self.deleted.append(course_id)


class FakeAssessmentRepository:
    """Test-only repository; not persistent storage."""

    def __init__(self, assessments=()) -> None:
        self.items = list(assessments)
        self.deleted: list[UUID] = []

    def list_for_course(self, student_id, course_id):
        return [a for a in self.items if a.course_id == course_id]

    def delete_for_student(self, student_id, assessment_id):
        self.items = [a for a in self.items if a.id != assessment_id]
        self.deleted.append(assessment_id)


def test_removes_course_without_assessments() -> None:
    courses = FakeCourseRepository()
    assessments = FakeAssessmentRepository()

    removed = CourseService(courses, assessments).remove_course(
        STUDENT_A, COURSE_ID
    )

    assert removed == 0
    assert courses.deleted == [COURSE_ID]


def test_removes_draft_assessments_with_the_course() -> None:
    drafts = [make_assessment(), make_assessment()]
    courses = FakeCourseRepository()
    assessments = FakeAssessmentRepository(drafts)

    removed = CourseService(courses, assessments).remove_course(
        STUDENT_A, COURSE_ID
    )

    assert removed == 2
    assert sorted(assessments.deleted) == sorted(a.id for a in drafts)
    assert courses.deleted == [COURSE_ID]


def test_confirmed_assessment_blocks_removal() -> None:
    courses = FakeCourseRepository()
    assessments = FakeAssessmentRepository(
        [make_assessment(), make_assessment(confirmed=True)]
    )

    with pytest.raises(CourseHasPlanningData):
        CourseService(courses, assessments).remove_course(
            STUDENT_A, COURSE_ID
        )

    assert assessments.deleted == []
    assert courses.deleted == []


def test_planning_task_blocks_removal() -> None:
    courses = FakeCourseRepository(has_tasks=True)
    assessments = FakeAssessmentRepository()

    with pytest.raises(CourseHasPlanningData):
        CourseService(courses, assessments).remove_course(
            STUDENT_A, COURSE_ID
        )

    assert courses.deleted == []


def test_other_student_cannot_remove_course() -> None:
    courses = FakeCourseRepository()
    assessments = FakeAssessmentRepository([make_assessment()])

    with pytest.raises(CourseNotFound):
        CourseService(courses, assessments).remove_course(
            STUDENT_B, COURSE_ID
        )

    assert assessments.deleted == []
    assert courses.deleted == []