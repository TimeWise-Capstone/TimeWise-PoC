from collections.abc import Sequence
from uuid import UUID

import pytest

from app.application.resources.embedding_ranking import (
    EmbeddingRankingStrategy,
    cosine_similarity,
)
from app.application.resources.ranking import KeywordRankingStrategy
from app.application.resources.recommend_resources import RecommendResources
from app.domain.resources.learning_resource import (
    LearningResource,
    ResourceFormat,
)
from app.domain.resources.recommendation import RecommendationRequest


STUDENT_ID = UUID("11111111-1111-4111-8111-111111111111")

# Each group of phrases is one "meaning". The fake embedder puts texts
# that mention the same group in the same direction, which is what a
# real sentence-embedding model does for related phrases.
CONCEPTS = (
    ("recursion", "recursive", "calls itself"),
    ("derivative", "rate of change", "calculus"),
    ("sql", "joins", "database"),
    ("study skills", "note taking"),
    ("java",),
)


class FakeEmbedder:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed(self, texts: Sequence[str]) -> list[Sequence[float]]:
        self.calls.append(list(texts))
        return [
            [
                float(any(phrase in text.lower() for phrase in group))
                for group in CONCEPTS
            ]
            for text in texts
        ]


def resource(
    number: int,
    title: str,
    topics: tuple[str, ...],
    fmt: ResourceFormat = ResourceFormat.ARTICLE,
    difficulty: int = 2,
    is_general: bool = False,
) -> LearningResource:
    return LearningResource(
        id=UUID(int=number),
        title=title,
        url=f"https://example.edu/{number}",
        provider="Example",
        format=fmt,
        topics=topics,
        description="A study resource.",
        difficulty=difficulty,
        is_general=is_general,
    )


DERIVATIVES = resource(1, "Derivatives Explained", ("derivative",))
RECURSION_JAVA = resource(
    2, "Recursion in Java", ("recursion", "java"), ResourceFormat.VIDEO, 3
)
SQL_ARTICLE = resource(3, "SQL Joins", ("sql",))
MIXED = resource(4, "Recursive Queries", ("recursion", "sql"))
BROAD = resource(6, "Recursive SQL in Java", ("recursion", "sql", "java"))
STUDY_SKILLS = resource(
    5, "Learning How to Learn", ("study skills",), is_general=True
)


def test_cosine_similarity_basics() -> None:
    assert cosine_similarity((1.0, 0.0), (2.0, 0.0)) == pytest.approx(1.0)
    assert cosine_similarity((1.0, 0.0), (0.0, 1.0)) == pytest.approx(0.0)
    assert cosine_similarity((0.0, 0.0), (1.0, 0.0)) == 0.0


def test_cosine_similarity_rejects_different_lengths() -> None:
    with pytest.raises(ValueError):
        cosine_similarity((1.0,), (1.0, 0.0))


@pytest.mark.parametrize("threshold", [0, 1, -0.5, 1.5])
def test_rejects_threshold_outside_zero_to_one(threshold: float) -> None:
    with pytest.raises(ValueError):
        EmbeddingRankingStrategy(FakeEmbedder(), threshold=threshold)


def test_matches_by_meaning_when_no_words_are_shared() -> None:
    request = RecommendationRequest(topic="rate of change")
    strategy = EmbeddingRankingStrategy(FakeEmbedder())

    match = strategy.score(request, DERIVATIVES, frozenset())
    keyword_match = KeywordRankingStrategy().score(
        request, DERIVATIVES, frozenset()
    )

    assert match.score == pytest.approx(1.0)
    assert match.reasons == ("Closely related to your topic",)
    assert keyword_match.score == 0.0


def test_unrelated_resource_scores_zero() -> None:
    request = RecommendationRequest(topic="rate of change")
    strategy = EmbeddingRankingStrategy(FakeEmbedder())

    match = strategy.score(request, SQL_ARTICLE, frozenset())

    assert match.score == 0.0
    assert match.reasons == ()


def test_threshold_filters_partial_matches() -> None:
    request = RecommendationRequest(topic="recursion")

    loose = EmbeddingRankingStrategy(FakeEmbedder(), threshold=0.3)
    strict = EmbeddingRankingStrategy(FakeEmbedder(), threshold=0.8)

    # BROAD covers recursion, SQL and Java, so its similarity to a
    # recursion request is about 0.58: a match, but not a strong one.
    match = loose.score(request, BROAD, frozenset())

    assert match.score == pytest.approx(0.5774, abs=1e-4)
    assert match.reasons == ("Related to your topic",)
    assert strict.score(request, BROAD, frozenset()).score == 0.0


def test_format_and_difficulty_add_small_bonuses() -> None:
    plain = RecommendationRequest(topic="recursion")
    preferred = RecommendationRequest(
        topic="recursion",
        preferred_format=ResourceFormat.VIDEO,
        difficulty=3,
    )
    strategy = EmbeddingRankingStrategy(FakeEmbedder())

    base = strategy.score(plain, RECURSION_JAVA, frozenset()).score
    boosted = strategy.score(preferred, RECURSION_JAVA, frozenset())

    assert boosted.score == pytest.approx(
        base
        + EmbeddingRankingStrategy.FORMAT_BONUS
        + EmbeddingRankingStrategy.EXACT_DIFFICULTY_BONUS
    )
    assert "In your preferred format (video)" in boosted.reasons
    assert "Fits difficulty level 3" in boosted.reasons


def test_course_context_adds_score() -> None:
    request = RecommendationRequest(topic="recursion")
    strategy = EmbeddingRankingStrategy(FakeEmbedder())

    without = strategy.score(request, RECURSION_JAVA, frozenset())
    with_context = strategy.score(
        request, RECURSION_JAVA, frozenset({"java"})
    )

    assert with_context.score > without.score
    assert "Related to your course or task" in with_context.reasons


def test_context_alone_does_not_make_a_match() -> None:
    request = RecommendationRequest(topic="rate of change")
    strategy = EmbeddingRankingStrategy(FakeEmbedder())

    match = strategy.score(request, RECURSION_JAVA, frozenset({"java"}))

    assert match.score == 0.0


def test_prepare_embeds_catalog_in_one_batch_and_caches() -> None:
    embedder = FakeEmbedder()
    strategy = EmbeddingRankingStrategy(embedder)
    catalog = (DERIVATIVES, RECURSION_JAVA, SQL_ARTICLE)

    strategy.prepare(catalog)
    strategy.prepare(catalog)

    assert len(embedder.calls) == 1
    assert len(embedder.calls[0]) == 3


def test_query_is_embedded_once_per_request() -> None:
    embedder = FakeEmbedder()
    strategy = EmbeddingRankingStrategy(embedder)
    catalog = (DERIVATIVES, RECURSION_JAVA, SQL_ARTICLE)
    strategy.prepare(catalog)
    request = RecommendationRequest(topic="recursion")

    for item in catalog:
        strategy.score(request, item, frozenset())

    assert embedder.calls[1:] == [["recursion"]]


def test_edited_resource_is_embedded_again() -> None:
    embedder = FakeEmbedder()
    strategy = EmbeddingRankingStrategy(embedder)
    strategy.prepare((SQL_ARTICLE,))
    edited = resource(3, "SQL Joins and Calculus", ("sql",))

    strategy.prepare((edited,))

    assert len(embedder.calls) == 2


class FakeCatalog:
    def __init__(self, *resources: LearningResource) -> None:
        self._resources = resources

    def list_active(self) -> tuple[LearningResource, ...]:
        return self._resources

    def get(self, resource_id: UUID) -> LearningResource | None:
        return None


class NoContextReader:
    def course_context(self, student_id: UUID, course_id: UUID) -> None:
        return None

    def task_context(self, student_id: UUID, task_id: UUID) -> None:
        return None


def test_service_ranks_by_meaning_and_falls_back_when_nothing_matches() -> None:
    service = RecommendResources(
        FakeCatalog(DERIVATIVES, MIXED, RECURSION_JAVA, STUDY_SKILLS),
        NoContextReader(),
        EmbeddingRankingStrategy(FakeEmbedder()),
    )

    ranked = service.recommend(
        STUDENT_ID, RecommendationRequest(topic="recursive functions")
    )
    unmatched = service.recommend(
        STUDENT_ID, RecommendationRequest(topic="organic chemistry")
    )

    assert not ranked.fallback_used
    assert [item.resource.id for item in ranked.recommendations] == [
        RECURSION_JAVA.id,
        MIXED.id,
    ]
    assert unmatched.fallback_used
    assert [item.resource.id for item in unmatched.recommendations] == [
        STUDY_SKILLS.id
    ]
