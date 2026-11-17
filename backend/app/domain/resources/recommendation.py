"""Domain models for a resource request and its recommendations."""

from dataclasses import dataclass
from uuid import UUID

from app.domain.resources.learning_resource import (
    LearningResource,
    ResourceFormat,
    tokenize,
)


@dataclass(frozen=True, slots=True)
class RecommendationRequest:
    """What the student is struggling with and how they like to learn."""

    topic: str
    course_id: UUID | None = None
    task_id: UUID | None = None
    difficulty: int | None = None
    preferred_format: ResourceFormat | None = None
    notes: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.topic, str):
            raise ValueError("Topic must be text")

        topic = self.topic.strip()

        if not 2 <= len(topic) <= 200:
            raise ValueError("Topic must contain 2 to 200 characters")

        if not tokenize(topic):
            raise ValueError("Topic must contain a searchable word")

        object.__setattr__(self, "topic", topic)

        if self.difficulty is not None and (
            not isinstance(self.difficulty, int)
            or not 1 <= self.difficulty <= 5
        ):
            raise ValueError("Difficulty must be 1 to 5")

        if self.notes is not None:
            notes = self.notes.strip()

            if len(notes) > 500:
                raise ValueError("Notes must be at most 500 characters")

            object.__setattr__(self, "notes", notes or None)

    @property
    def keywords(self) -> frozenset[str]:
        """Search terms from the topic the student typed."""

        return tokenize(self.topic)


@dataclass(frozen=True, slots=True)
class Recommendation:
    """A ranked resource with the reasons it was chosen."""

    resource: LearningResource
    score: float
    reasons: tuple[str, ...]
    is_fallback: bool = False


@dataclass(frozen=True, slots=True)
class RecommendationResult:
    """Ranked recommendations for one request."""

    topic: str
    recommendations: tuple[Recommendation, ...]
    fallback_used: bool
