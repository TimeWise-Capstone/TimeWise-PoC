from collections.abc import Sequence
from uuid import UUID

import pytest

from app.application.resources.embedding_ranking import (
    EmbeddingRankingStrategy,
)
from app.application.resources.hybrid_ranking import HybridRankingStrategy
from app.application.resources.ranking import KeywordRankingStrategy
from app.application.resources.recommend_resources import RecommendResources
from app.domain.resources.learning_resource import (
    LearningResource,
    ResourceFormat,
)
from app.domain.resources.recommendation import RecommendationRequest


STUDENT_ID = UUID("11111111-1111-4111-8111-111111111111")

CONCEPTS = (
    ("recursion", "recursive", "calls itself"),
    ("derivative", "rate of change", "calculus"),
    ("sql", "joins", "database"),
    ("java",),
)


class FakeEmbedder:
    def embed(self, texts: Sequence[str]) -> list[Sequence[float]]:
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
        difficulty=2,
        is_general=is_general,
    )


DERIVATIVES = resource(1, "Derivatives Explained", ("derivative",))
RECURSION = resource(2, "Recursion", ("recursion",), ResourceFormat.VIDEO)
RECURSIVE_SQL = resource(3, "Recursive Queries", ("recursive", "sql"))
GRAPHS = resource(4, "Graph Traversal", ("graphs",))
RECURSION_JAVA = resource(5, "Recursion in Java", ("recursion", "java"))
STUDY = resource(6, "Learning How to Learn", ("study skills",), is_general=True)


def hybrid() -> HybridRankingStrategy:
    return HybridRankingStrategy(EmbeddingRankingStrategy(FakeEmbedder()))


def test_keyword_only_match_still_counts() -> None:
    # The fake model knows nothing about graphs, but the topic tag matches.
    request = RecommendationRequest(topic="graphs")

    match = hybrid().score(request, GRAPHS, frozenset())

    assert match.score == pytest.approx(0.25)
    assert match.reasons == ("Matches your topic: graphs",)


def test_semantic_only_match_still_counts() -> None:
    request = RecommendationRequest(topic="rate of change")

    match = hybrid().score(request, DERIVATIVES, frozenset())

    assert match.score == pytest.approx(1.0)
    assert match.reasons == ("Closely related to your topic",)


def test_matching_on_both_scores_higher_than_either_alone() -> None:
    request = RecommendationRequest(topic="recursion")
    strategy = hybrid()
    semantic = EmbeddingRankingStrategy(FakeEmbedder())

    both = strategy.score(request, RECURSION, frozenset())
    semantic_only = semantic.score(request, RECURSION, frozenset())

    assert both.score > semantic_only.score
    assert both.reasons == (
        "Closely related to your topic",
        "Matches your topic: recursion",
    )


def test_no_match_on_either_scores_zero() -> None:
    request = RecommendationRequest(topic="photosynthesis")

    match = hybrid().score(request, RECURSION, frozenset())

    assert match.score == 0.0
    assert match.reasons == ()


def test_reasons_are_not_repeated() -> None:
    request = RecommendationRequest(
        topic="recursion",
        preferred_format=ResourceFormat.VIDEO,
        difficulty=2,
    )

    match = hybrid().score(request, RECURSION, frozenset())

    assert match.reasons.count("In your preferred format (video)") == 1
    assert match.reasons.count("Fits difficulty level 2") == 1


def test_specific_context_reason_replaces_general_one() -> None:
    request = RecommendationRequest(topic="recursion")

    match = hybrid().score(request, RECURSION_JAVA, frozenset({"java"}))

    assert "Related to your course or task: java" in match.reasons
    assert "Related to your course or task" not in match.reasons


def test_keyword_score_is_capped() -> None:
    class BigKeyword(KeywordRankingStrategy):
        def score(self, request, resource, context_terms):
            match = super().score(request, resource, context_terms)
            return type(match)(score=100.0, reasons=match.reasons)

    request = RecommendationRequest(topic="recursion")
    semantic = EmbeddingRankingStrategy(FakeEmbedder())
    capped = HybridRankingStrategy(semantic, BigKeyword())

    match = capped.score(request, RECURSION, frozenset())

    assert match.score == pytest.approx(
        semantic.score(request, RECURSION, frozenset()).score
        + HybridRankingStrategy.KEYWORD_WEIGHT
    )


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


def test_service_puts_exact_and_semantic_match_first() -> None:
    service = RecommendResources(
        FakeCatalog(RECURSIVE_SQL, GRAPHS, RECURSION, STUDY),
        NoContextReader(),
        hybrid(),
    )

    result = service.recommend(
        STUDENT_ID, RecommendationRequest(topic="recursion")
    )

    assert not result.fallback_used
    assert [item.resource.id for item in result.recommendations] == [
        RECURSION.id,
        RECURSIVE_SQL.id,
    ]


class CountingEmbedder(FakeEmbedder):
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed(self, texts: Sequence[str]) -> list[Sequence[float]]:
        self.calls.append(list(texts))
        return super().embed(texts)


def test_service_embeds_catalog_in_one_batch() -> None:
    embedder = CountingEmbedder()
    catalog = (RECURSIVE_SQL, GRAPHS, RECURSION, STUDY)
    service = RecommendResources(
        FakeCatalog(*catalog),
        NoContextReader(),
        HybridRankingStrategy(EmbeddingRankingStrategy(embedder)),
    )

    service.recommend(STUDENT_ID, RecommendationRequest(topic="recursion"))
    service.recommend(STUDENT_ID, RecommendationRequest(topic="graphs"))

    # One batch for the catalogue, then one call per new query.
    assert len(embedder.calls[0]) == len(catalog)
    assert embedder.calls[1:] == [["recursion"], ["graphs"]]
