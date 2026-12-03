"""FA4 use case: Request Learning Resources."""

from uuid import UUID

from app.application.ports.resource_catalog import ResourceCatalog
from app.application.ports.study_context_reader import StudyContextReader
from app.application.resources.errors import StudyContextNotFoundError
from app.application.resources.ranking import RankingStrategy
from app.domain.resources.learning_resource import (
    LearningResource,
    tokenize,
)
from app.domain.resources.recommendation import (
    Recommendation,
    RecommendationRequest,
    RecommendationResult,
)


class RecommendResources:
    """Rank catalog resources for a student, with a labeled fallback."""

    def __init__(
        self,
        catalog: ResourceCatalog,
        context_reader: StudyContextReader,
        strategy: RankingStrategy,
        limit: int = 5,
    ) -> None:
        if limit < 1:
            raise ValueError("Limit must be at least 1")

        self._catalog = catalog
        self._context_reader = context_reader
        self._strategy = strategy
        self._limit = limit

    def recommend(
        self,
        student_id: UUID,
        request: RecommendationRequest,
    ) -> RecommendationResult:
        context_terms = self._load_context_terms(student_id, request)
        resources = self._catalog.list_active()

        # Strategies with a prepare step (embeddings) process the whole
        # catalogue in one batch instead of one resource at a time.
        prepare = getattr(self._strategy, "prepare", None)

        if prepare is not None:
            prepare(resources)

        ranked: list[Recommendation] = []

        for resource in resources:
            match = self._strategy.score(request, resource, context_terms)

            if match.score > 0:
                ranked.append(
                    Recommendation(
                        resource=resource,
                        score=match.score,
                        reasons=match.reasons,
                    )
                )

        if ranked:
            ranked.sort(
                key=lambda item: (-item.score, item.resource.title.casefold())
            )

            return RecommendationResult(
                topic=request.topic,
                recommendations=tuple(ranked[: self._limit]),
                fallback_used=False,
            )

        return RecommendationResult(
            topic=request.topic,
            recommendations=self._fallback(request, resources),
            fallback_used=True,
        )

    def _load_context_terms(
        self,
        student_id: UUID,
        request: RecommendationRequest,
    ) -> frozenset[str]:
        """Read course/task text, rejecting IDs the student does not own."""

        text_parts: list[str] = []

        if request.course_id is not None:
            course_text = self._context_reader.course_context(
                student_id,
                request.course_id,
            )

            if course_text is None:
                raise StudyContextNotFoundError("Course not found.")

            text_parts.append(course_text)

        if request.task_id is not None:
            task_text = self._context_reader.task_context(
                student_id,
                request.task_id,
            )

            if task_text is None:
                raise StudyContextNotFoundError("Task not found.")

            text_parts.append(task_text)

        return tokenize(" ".join(text_parts))

    def _fallback(
        self,
        request: RecommendationRequest,
        resources: tuple[LearningResource, ...],
    ) -> tuple[Recommendation, ...]:
        """General study resources, clearly marked as not personalized."""

        general = [resource for resource in resources if resource.is_general]
        general.sort(
            key=lambda resource: (
                resource.format is not request.preferred_format,
                resource.title.casefold(),
            )
        )
        reason = (
            f'No close match for "{request.topic}". '
            "This is a general study resource."
        )

        return tuple(
            Recommendation(
                resource=resource,
                score=0.0,
                reasons=(reason,),
                is_fallback=True,
            )
            for resource in general[: self._limit]
        )
