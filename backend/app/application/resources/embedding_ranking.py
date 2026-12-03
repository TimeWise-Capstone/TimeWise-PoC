"""Embedding-based ranking for FA4 learning-resource relevance.

Requests and resources are compared by meaning instead of exact
words, so a request for "rate of change" can match a resource tagged
"derivatives". The model sits behind the TextEmbedder port, so this
module imports no ML library.
"""

import math
from collections.abc import Iterable, Sequence
from uuid import UUID

from app.application.ports.text_embedder import TextEmbedder
from app.application.resources.ranking import ResourceMatch
from app.domain.resources.learning_resource import LearningResource
from app.domain.resources.recommendation import RecommendationRequest


Vector = tuple[float, ...]


def cosine_similarity(first: Sequence[float], second: Sequence[float]) -> float:
    """Similarity of two vectors: 1 means same direction, 0 unrelated."""

    if len(first) != len(second):
        raise ValueError("Vectors must have the same length")

    dot = sum(a * b for a, b in zip(first, second))
    first_norm = math.sqrt(sum(a * a for a in first))
    second_norm = math.sqrt(sum(b * b for b in second))

    if first_norm == 0 or second_norm == 0:
        return 0.0

    return dot / (first_norm * second_norm)


def request_text(request: RecommendationRequest) -> str:
    """The text that describes what the student is asking about."""

    if request.notes:
        return f"{request.topic}. {request.notes}"

    return request.topic


def resource_text(resource: LearningResource) -> str:
    """The text that describes what a resource covers."""

    return (
        f"{resource.title}. Topics: {', '.join(resource.topics)}. "
        f"{resource.description}"
    )


class EmbeddingRankingStrategy:
    """Rank resources by semantic similarity to the request.

    A resource must reach the similarity threshold on the request
    itself before course context, format or difficulty can raise its
    score, the same rule KeywordRankingStrategy follows.
    """

    # Measured on the seeded catalogue with all-MiniLM-L6-v2: real
    # matches scored 0.24 to 0.59, unrelated topics 0.10 to 0.17.
    DEFAULT_THRESHOLD = 0.2
    STRONG_MATCH = 0.6
    CONTEXT_WEIGHT = 0.1
    FORMAT_BONUS = 0.05
    EXACT_DIFFICULTY_BONUS = 0.05
    NEAR_DIFFICULTY_BONUS = 0.025
    QUERY_CACHE_SIZE = 64

    def __init__(
        self,
        embedder: TextEmbedder,
        threshold: float = DEFAULT_THRESHOLD,
    ) -> None:
        if not 0 < threshold < 1:
            raise ValueError("Threshold must be between 0 and 1")

        self._embedder = embedder
        self._threshold = threshold
        self._resource_vectors: dict[tuple[UUID, str], Vector] = {}
        self._query_vectors: dict[str, Vector] = {}

    def prepare(self, resources: Iterable[LearningResource]) -> None:
        """Embed every resource not cached yet, in one batch."""

        missing: dict[tuple[UUID, str], str] = {}

        for resource in resources:
            text = resource_text(resource)
            key = (resource.id, text)

            if key not in self._resource_vectors:
                missing[key] = text

        if not missing:
            return

        vectors = self._embedder.embed(list(missing.values()))

        for key, vector in zip(missing, vectors):
            self._resource_vectors[key] = tuple(vector)

    def score(
        self,
        request: RecommendationRequest,
        resource: LearningResource,
        context_terms: frozenset[str],
    ) -> ResourceMatch:
        resource_vector = self._resource_vector(resource)
        similarity = cosine_similarity(
            self._query_vector(request_text(request)),
            resource_vector,
        )

        if similarity < self._threshold:
            return ResourceMatch(score=0.0, reasons=())

        score = similarity
        reasons = [
            "Closely related to your topic"
            if similarity >= self.STRONG_MATCH
            else "Related to your topic"
        ]

        if context_terms:
            context_similarity = cosine_similarity(
                self._query_vector(" ".join(sorted(context_terms))),
                resource_vector,
            )

            if context_similarity >= self._threshold:
                score += self.CONTEXT_WEIGHT * context_similarity
                reasons.append("Related to your course or task")

        if request.preferred_format is resource.format:
            score += self.FORMAT_BONUS
            reasons.append(
                f"In your preferred format ({resource.format.value})"
            )

        if request.difficulty is not None:
            gap = abs(request.difficulty - resource.difficulty)

            if gap == 0:
                score += self.EXACT_DIFFICULTY_BONUS
                reasons.append(
                    f"Fits difficulty level {request.difficulty}"
                )
            elif gap == 1:
                score += self.NEAR_DIFFICULTY_BONUS
                reasons.append(
                    f"Close to difficulty level {request.difficulty}"
                )

        return ResourceMatch(score=round(score, 4), reasons=tuple(reasons))

    def _resource_vector(self, resource: LearningResource) -> Vector:
        key = (resource.id, resource_text(resource))

        if key not in self._resource_vectors:
            self.prepare((resource,))

        return self._resource_vectors[key]

    def _query_vector(self, text: str) -> Vector:
        if text not in self._query_vectors:
            if len(self._query_vectors) >= self.QUERY_CACHE_SIZE:
                oldest = next(iter(self._query_vectors))
                del self._query_vectors[oldest]

            self._query_vectors[text] = tuple(
                self._embedder.embed([text])[0]
            )

        return self._query_vectors[text]
