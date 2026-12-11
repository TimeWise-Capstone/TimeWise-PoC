"""Hybrid ranking: semantic similarity blended with keyword matching.

The embedding model catches paraphrases ("recursive functions" vs
"Recursion"), while keyword matching keeps exact topic hits that a
small model can underrate. A resource counts as a match if either
strategy matches it. Keyword scores run on a larger scale, so they are
scaled down before being added to the similarity score.
"""

from collections.abc import Iterable

from app.application.resources.embedding_ranking import (
    EmbeddingRankingStrategy,
)
from app.application.resources.ranking import (
    KeywordRankingStrategy,
    ResourceMatch,
)
from app.domain.resources.learning_resource import LearningResource
from app.domain.resources.recommendation import RecommendationRequest


class HybridRankingStrategy:
    """Score = semantic similarity + scaled keyword score."""

    # Two topic-tag hits (2 x 3.0) count as a full keyword match.
    KEYWORD_SCALE = 6.0
    KEYWORD_WEIGHT = 0.5

    def __init__(
        self,
        embedding: EmbeddingRankingStrategy,
        keyword: KeywordRankingStrategy | None = None,
    ) -> None:
        self._embedding = embedding
        self._keyword = keyword or KeywordRankingStrategy()

    def prepare(self, resources: Iterable[LearningResource]) -> None:
        """Embed the catalogue in one batch before scoring."""

        self._embedding.prepare(resources)

    def score(
        self,
        request: RecommendationRequest,
        resource: LearningResource,
        context_terms: frozenset[str],
    ) -> ResourceMatch:
        semantic = self._embedding.score(request, resource, context_terms)
        keyword = self._keyword.score(request, resource, context_terms)

        if semantic.score == 0 and keyword.score == 0:
            return ResourceMatch(score=0.0, reasons=())

        keyword_part = self.KEYWORD_WEIGHT * min(
            keyword.score / self.KEYWORD_SCALE,
            1.0,
        )

        return ResourceMatch(
            score=round(semantic.score + keyword_part, 4),
            reasons=_merge_reasons(semantic.reasons, keyword.reasons),
        )


def _merge_reasons(
    semantic: tuple[str, ...],
    keyword: tuple[str, ...],
) -> tuple[str, ...]:
    """Semantic topic reason first, then keyword reasons, no repeats.

    Reasons are compared by the text before any colon, so the keyword
    version ("Related to your course or task: java") replaces the
    more general semantic one.
    """

    merged: list[str] = []
    seen: set[str] = set()

    for reason in (*semantic[:1], *keyword, *semantic[1:]):
        key = reason.split(":", 1)[0]

        if key not in seen:
            seen.add(key)
            merged.append(reason)

    return tuple(merged)
