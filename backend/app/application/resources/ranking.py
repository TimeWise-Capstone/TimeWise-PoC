"""Ranking strategies for FA4 learning-resource relevance.

Resource relevance is separate from FA2 task priority. The service
depends on the RankingStrategy interface, so an embedding-based
strategy can replace KeywordRankingStrategy without other changes.
"""

from dataclasses import dataclass
from typing import Protocol

from app.domain.resources.learning_resource import LearningResource
from app.domain.resources.recommendation import RecommendationRequest


@dataclass(frozen=True, slots=True)
class ResourceMatch:
    """How relevant a resource is to a request, and why."""

    score: float
    reasons: tuple[str, ...]


class RankingStrategy(Protocol):
    """Score one resource against one request."""

    def score(
        self,
        request: RecommendationRequest,
        resource: LearningResource,
        context_terms: frozenset[str],
    ) -> ResourceMatch:
        """Return a score of zero when the resource is not relevant."""
        ...


class KeywordRankingStrategy:
    """Transparent lexical matching on topics, text and preferences."""

    TOPIC_MATCH_WEIGHT = 3.0
    TEXT_MATCH_WEIGHT = 1.0
    CONTEXT_MATCH_WEIGHT = 0.5
    CONTEXT_MATCH_CAP = 1.5
    FORMAT_MATCH_WEIGHT = 1.5
    EXACT_DIFFICULTY_WEIGHT = 1.0
    NEAR_DIFFICULTY_WEIGHT = 0.5

    def score(
        self,
        request: RecommendationRequest,
        resource: LearningResource,
        context_terms: frozenset[str],
    ) -> ResourceMatch:
        keywords = request.keywords
        topic_hits = keywords & resource.topic_terms
        text_hits = (keywords & resource.text_terms) - topic_hits

        # A resource must match what the student typed before
        # preferences or course context can raise its score.
        if not topic_hits and not text_hits:
            return ResourceMatch(score=0.0, reasons=())

        score = (
            len(topic_hits) * self.TOPIC_MATCH_WEIGHT
            + len(text_hits) * self.TEXT_MATCH_WEIGHT
        )
        reasons = [
            "Matches your topic: "
            + ", ".join(sorted(topic_hits | text_hits))
        ]

        context_hits = context_terms & (
            resource.topic_terms | resource.text_terms
        )

        if context_hits:
            score += min(
                len(context_hits) * self.CONTEXT_MATCH_WEIGHT,
                self.CONTEXT_MATCH_CAP,
            )
            reasons.append(
                "Related to your course or task: "
                + ", ".join(sorted(context_hits))
            )

        if request.preferred_format is resource.format:
            score += self.FORMAT_MATCH_WEIGHT
            reasons.append(
                f"In your preferred format ({resource.format.value})"
            )

        if request.difficulty is not None:
            gap = abs(request.difficulty - resource.difficulty)

            if gap == 0:
                score += self.EXACT_DIFFICULTY_WEIGHT
                reasons.append(
                    f"Fits difficulty level {request.difficulty}"
                )
            elif gap == 1:
                score += self.NEAR_DIFFICULTY_WEIGHT
                reasons.append(
                    f"Close to difficulty level {request.difficulty}"
                )

        return ResourceMatch(score=round(score, 2), reasons=tuple(reasons))
