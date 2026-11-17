
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.intake.assessment_service import (
    AssessmentNotFound,
    AssessmentService,
)
from app.domain.academic.assessment import Assessment


STUDENT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
STUDENT_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
COURSE_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")


def make_assessment(
    confirmed: bool = False,
) -> Assessment:
    return Assessment(
        id=uuid4(),
        course_id=COURSE_ID,
        title="Midterm Exam",
        due_at=datetime(
            2026, 11, 15, 17, tzinfo=timezone.utc
        ),
        weight_percent=Decimal("25"),
        estimated_effort_minutes=180,
        difficulty=3,
        confirmed=confirmed,
    )


class FakeAssessmentRepository:
    """Test-only repository; not persistent storage."""

    def __init__(self) -> None:
        self.items: dict[tuple[UUID, UUID], Assessment] = {}
        self.save_count = 0

    def add(
        self,
        student_id: UUID,
        assessment: Assessment,
    ) -> None:
        self.items[(student_id, assessment.id)] = assessment

    def get_for_student(
        self,
        student_id: UUID,
        assessment_id: UUID,
    ) -> Assessment | None:
        return self.items.get((student_id, assessment_id))

    def save_for_student(
        self,
        student_id: UUID,
        assessment: Assessment,
    ) -> None:
        key = (student_id, assessment.id)

        if key not in self.items:
            raise AssertionError("Unowned assessment save")

        self.items[key] = assessment
        self.save_count += 1

    def list_for_student(
        self,
        student_id: UUID,
    ) -> list[Assessment]:
        return [
            assessment
            for (owner_id, _), assessment in self.items.items()
            if owner_id == student_id
        ]


def test_student_can_confirm_own_assessment() -> None:
    repository = FakeAssessmentRepository()
    assessment = make_assessment()
    repository.add(STUDENT_A, assessment)

    service = AssessmentService(repository)
    confirmed = service.confirm_assessment(
        STUDENT_A, assessment.id
    )

    assert confirmed.confirmed is True
    assert assessment.confirmed is False
    assert repository.save_count == 1
    assert repository.get_for_student(
        STUDENT_A, assessment.id
    ) == confirmed


def test_student_edit_persists_through_repository() -> None:
    repository = FakeAssessmentRepository()
    assessment = make_assessment()
    repository.add(STUDENT_A, assessment)
    edited_input = replace(
        assessment,
        title="Updated Midterm Exam",
        weight_percent=Decimal("35"),
        difficulty=4,
    )

    result = AssessmentService(repository).update_assessment(
        STUDENT_A, edited_input
    )

    assert result.title == "Updated Midterm Exam"
    assert repository.save_count == 1
    assert repository.get_for_student(STUDENT_A, assessment.id) == result
    assert result.confirmed is False


def test_confirmation_is_idempotent() -> None:
    repository = FakeAssessmentRepository()
    assessment = make_assessment()
    repository.add(STUDENT_A, assessment)

    service = AssessmentService(repository)
    service.confirm_assessment(STUDENT_A, assessment.id)
    service.confirm_assessment(STUDENT_A, assessment.id)

    assert repository.save_count == 1


def test_student_cannot_confirm_another_students_assessment() -> None:
    repository = FakeAssessmentRepository()
    assessment = make_assessment()
    repository.add(STUDENT_A, assessment)

    service = AssessmentService(repository)

    with pytest.raises(AssessmentNotFound):
        service.confirm_assessment(STUDENT_B, assessment.id)

    assert repository.save_count == 0


def test_unknown_assessment_is_rejected() -> None:
    service = AssessmentService(FakeAssessmentRepository())

    with pytest.raises(AssessmentNotFound):
        service.confirm_assessment(STUDENT_A, uuid4())


def test_planning_receives_only_confirmed_student_data() -> None:
    repository = FakeAssessmentRepository()

    approved = make_assessment(confirmed=True)
    draft = make_assessment(confirmed=False)
    other_student = make_assessment(confirmed=True)

    repository.add(STUDENT_A, approved)
    repository.add(STUDENT_A, draft)
    repository.add(STUDENT_B, other_student)

    service = AssessmentService(repository)

    planning_inputs = service.confirmed_for_planning(
        STUDENT_A
    )

    assert planning_inputs == (approved,)
    assert draft not in planning_inputs
    assert other_student not in planning_inputs
