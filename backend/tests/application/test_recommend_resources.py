from datetime import datetime, timezone
from uuid import UUID

import pytest

from app.application.resources.errors import (
    ResourceNotFoundError,
    StudyContextNotFoundError,
)
from app.application.resources.ranking import KeywordRankingStrategy
from app.application.resources.recommend_resources import RecommendResources
from app.application.resources.record_feedback import RecordResourceFeedback
from app.domain.resources.learning_resource import (
    LearningResource,
    ResourceFormat,
)
from app.domain.resources.recommendation import RecommendationRequest
from app.domain.resources.resource_feedback import ResourceFeedback


STUDENT_ID = UUID("11111111-1111-4111-8111-111111111111")
OTHER_STUDENT_ID = UUID("99999999-9999-4999-8999-999999999999")
COURSE_ID = UUID("22222222-2222-4222-8222-222222222222")
TASK_ID = UUID("44444444-4444-4444-8444-444444444444")


def resource(
    number: int,
    title: str,
    topics: tuple[str, ...],
    fmt: ResourceFormat = ResourceFormat.ARTICLE,
    difficulty: int = 2,
    is_general: bool = False,
    description: str = "A study resource.",
) -> LearningResource:
    return LearningResource(
        id=UUID(int=number),
        title=title,
        url=f"https://example.edu/{number}",
        provider="Example",
        format=fmt,
        topics=topics,
        description=description,
        difficulty=difficulty,
        is_general=is_general,
    )


RECURSION_VIDEO = resource(
    1, "Recursion Explained", ("recursion",), ResourceFormat.VIDEO, 2
)
RECURSION_PRACTICE = resource(
    2, "Recursion Drills", ("recursion", "java"), ResourceFormat.PRACTICE, 3
)
SQL_ARTICLE = resource(3, "SQL Joins", ("sql", "joins", "databases"))
STUDY_SKILLS = resource(
    4, "Learning How to Learn", ("study skills",),
    ResourceFormat.COURSE, 1, is_general=True,
)
NOTE_TAKING = resource(
    5, "Effective Note Taking", ("note taking",),
    ResourceFormat.VIDEO, 1, is_general=True,
)


class FakeCatalog:
    def __init__(self, *resources: LearningResource) -> None:
        self._resources = resources

    def list_active(self) -> tuple[LearningResource, ...]:
        return self._resources

    def get(self, resource_id: UUID) -> LearningResource | None:
        return next(
            (item for item in self._resources if item.id == resource_id),
            None,
        )


class FakeContextReader:
    def course_context(self, student_id: UUID, course_id: UUID) -> str | None:
        if student_id == STUDENT_ID and course_id == COURSE_ID:
            return "PROG24178 Java Programming"
        return None

    def task_context(self, student_id: UUID, task_id: UUID) -> str | None:
        if student_id == STUDENT_ID and task_id == TASK_ID:
            return "Assignment 3 recursion"
        return None


class FakeFeedbackRepository:
    def __init__(self) -> None:
        self.saved: dict[tuple[UUID, UUID], ResourceFeedback] = {}

    def save_for_student(
        self, student_id: UUID, feedback: ResourceFeedback
    ) -> ResourceFeedback:
        self.saved[(student_id, feedback.resource_id)] = feedback
        return feedback

    def list_for_student(
        self, student_id: UUID
    ) -> tuple[ResourceFeedback, ...]:
        return tuple(
            item for (owner, _), item in self.saved.items()
            if owner == student_id
        )


def make_service(*resources: LearningResource, limit: int = 5) -> RecommendResources:
    catalog = FakeCatalog(
        *(resources or (
            RECURSION_VIDEO, RECURSION_PRACTICE, SQL_ARTICLE,
            STUDY_SKILLS, NOTE_TAKING,
        ))
    )
    return RecommendResources(
        catalog, FakeContextReader(), KeywordRankingStrategy(), limit
    )


def test_returns_only_matching_resources_with_reasons() -> None:
    result = make_service().recommend(
        STUDENT_ID, RecommendationRequest(topic="recursion")
    )

    titles = [item.resource.title for item in result.recommendations]

    assert result.fallback_used is False
    assert set(titles) == {"Recursion Explained", "Recursion Drills"}
    assert all(
        "Matches your topic: recursion" in item.reasons[0]
        for item in result.recommendations
    )


def test_preferred_format_ranks_first() -> None:
    result = make_service().recommend(
        STUDENT_ID,
        RecommendationRequest(
            topic="recursion", preferred_format=ResourceFormat.PRACTICE
        ),
    )

    top = result.recommendations[0]

    assert top.resource is RECURSION_PRACTICE
    assert "In your preferred format (practice)" in top.reasons


def test_difficulty_and_course_context_add_score() -> None:
    result = make_service().recommend(
        STUDENT_ID,
        RecommendationRequest(
            topic="recursion", course_id=COURSE_ID, difficulty=3
        ),
    )

    top = result.recommendations[0]

    assert top.resource is RECURSION_PRACTICE
    assert any("course or task: java" in reason for reason in top.reasons)
    assert "Fits difficulty level 3" in top.reasons


def test_context_alone_does_not_make_a_match() -> None:
    result = make_service().recommend(
        STUDENT_ID,
        RecommendationRequest(topic="quantum chemistry", task_id=TASK_ID),
    )

    assert result.fallback_used is True


def test_unmatched_topic_returns_labeled_general_fallback() -> None:
    result = make_service().recommend(
        STUDENT_ID,
        RecommendationRequest(
            topic="medieval poetry", preferred_format=ResourceFormat.VIDEO
        ),
    )

    assert result.fallback_used is True
    assert [item.resource for item in result.recommendations] == [
        NOTE_TAKING, STUDY_SKILLS,
    ]
    assert all(item.is_fallback for item in result.recommendations)
    assert "No close match" in result.recommendations[0].reasons[0]


def test_empty_catalog_gives_honest_empty_result() -> None:
    service = RecommendResources(
        FakeCatalog(), FakeContextReader(), KeywordRankingStrategy()
    )

    result = service.recommend(
        STUDENT_ID, RecommendationRequest(topic="recursion")
    )

    assert result.fallback_used is True
    assert result.recommendations == ()


def test_limit_caps_results() -> None:
    result = make_service(limit=1).recommend(
        STUDENT_ID, RecommendationRequest(topic="recursion")
    )

    assert len(result.recommendations) == 1


@pytest.mark.parametrize(
    "request_data",
    [{"course_id": COURSE_ID}, {"task_id": TASK_ID}],
)
def test_rejects_context_owned_by_another_student(request_data: dict) -> None:
    with pytest.raises(StudyContextNotFoundError):
        make_service().recommend(
            OTHER_STUDENT_ID,
            RecommendationRequest(topic="recursion", **request_data),
        )


def test_record_feedback_persists_for_student() -> None:
    repository = FakeFeedbackRepository()
    fixed_time = datetime(2026, 11, 12, 23, tzinfo=timezone.utc)
    use_case = RecordResourceFeedback(
        FakeCatalog(RECURSION_VIDEO), repository, clock=lambda: fixed_time
    )

    saved = use_case.record(
        STUDENT_ID, RECURSION_VIDEO.id, True, "recursion", "Clear example"
    )

    assert saved.recorded_at == fixed_time
    assert repository.list_for_student(STUDENT_ID) == (saved,)
    assert repository.list_for_student(OTHER_STUDENT_ID) == ()


def test_record_feedback_rejects_unknown_resource() -> None:
    use_case = RecordResourceFeedback(
        FakeCatalog(), FakeFeedbackRepository()
    )

    with pytest.raises(ResourceNotFoundError):
        use_case.record(STUDENT_ID, UUID(int=77), True, "recursion")


def test_fallback_sort_ignores_title_case() -> None:
    lowercase_first = resource(
        6, "freeCodeCamp Curriculum", ("web development",),
        ResourceFormat.PRACTICE, 1, is_general=True,
    )
    service = RecommendResources(
        FakeCatalog(lowercase_first, STUDY_SKILLS, NOTE_TAKING),
        FakeContextReader(),
        KeywordRankingStrategy(),
    )

    result = service.recommend(
        STUDENT_ID, RecommendationRequest(topic="medieval poetry")
    )

    assert [item.resource.title for item in result.recommendations] == [
        "Effective Note Taking", "freeCodeCamp Curriculum",
        "Learning How to Learn",
    ]
