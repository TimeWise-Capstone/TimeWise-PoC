
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from app.application.intake.assessment_service import AssessmentService
from app.application.planning.assessment_inputs import PlanningInputService
from app.domain.academic.assessment import Assessment


STUDENT_A = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
STUDENT_B = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
COURSE_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")


def make_assessment(confirmed: bool = False) -> Assessment:
    return Assessment(
        id=uuid4(),
        course_id=COURSE_ID,
        title="Midterm Exam",
        due_at=datetime(2026, 11, 15, 17, tzinfo=timezone.utc),
        weight_percent=Decimal("25"),
        estimated_effort_minutes=180,
        difficulty=3,
        confirmed=confirmed,
    )


class FakeRepository:
    def __init__(self) -> None:
        self.items: dict[tuple[UUID, UUID], Assessment] = {}

    def add(self, student_id: UUID, assessment: Assessment) -> None:
        self.items[(student_id, assessment.id)] = assessment

    def get_for_student(
        self, student_id: UUID, assessment_id: UUID
    ) -> Assessment | None:
        return self.items.get((student_id, assessment_id))

    def save_for_student(
        self, student_id: UUID, assessment: Assessment
    ) -> None:
        key = (student_id, assessment.id)
        if key not in self.items:
            raise ValueError("Assessment is not owned by student")
        self.items[key] = assessment

    def list_for_student(self, student_id: UUID) -> list[Assessment]:
        return [
            assessment
            for (owner, _), assessment in self.items.items()
            if owner == student_id
        ]


def test_only_confirmed_student_data_enters_planning() -> None:
    repository = FakeRepository()

    approved = make_assessment(confirmed=True)
    draft = make_assessment()
    other = make_assessment(confirmed=True)

    repository.add(STUDENT_A, approved)
    repository.add(STUDENT_A, draft)
    repository.add(STUDENT_B, other)

    planner = PlanningInputService(AssessmentService(repository))
    result = planner.for_student(STUDENT_A)

    assert len(result) == 1
    assert result[0].id == approved.id
    assert result[0].weight_percent == Decimal("25")
    assert result[0].estimated_effort_minutes == 180


def test_confirmation_makes_assessment_available_to_fa2() -> None:
    repository = FakeRepository()
    assessment = make_assessment()
    repository.add(STUDENT_A, assessment)

    fa1_service = AssessmentService(repository)
    fa2_inputs = PlanningInputService(fa1_service)

    assert fa2_inputs.for_student(STUDENT_A) == ()

    fa1_service.confirm_assessment(STUDENT_A, assessment.id)

    result = fa2_inputs.for_student(STUDENT_A)

    assert len(result) == 1
    assert result[0].id == assessment.id
    assert result[0].title == "Midterm Exam"
    assert not hasattr(result[0], "confirmed")


def test_student_without_assessments_gets_empty_inputs() -> None:
    planner = PlanningInputService(AssessmentService(FakeRepository()))

    assert planner.for_student(STUDENT_A) == ()


def test_fa2_defensively_excludes_unconfirmed_data() -> None:
    class FaultyReader:
        def confirmed_for_planning(self, student_id: UUID):
            return (make_assessment(confirmed=False),)

    planner = PlanningInputService(FaultyReader())

    assert planner.for_student(STUDENT_A) == ()
