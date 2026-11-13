"""Domain model for a curated, source-backed learning resource."""

import re
from dataclasses import dataclass
from enum import Enum
from urllib.parse import urlparse
from uuid import UUID


_TOKEN_PATTERN = re.compile(r"[a-z0-9+#]+")

_STOP_WORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "for",
        "from", "help", "how", "i", "in", "into", "is", "it", "me",
        "my", "need", "of", "on", "or", "the", "to", "understand",
        "what", "with",
    }
)


def tokenize(text: str) -> frozenset[str]:
    """Split free text into lowercase search terms without stop words."""

    return frozenset(
        token
        for token in _TOKEN_PATTERN.findall(text.lower())
        if token not in _STOP_WORDS
    )


class ResourceFormat(str, Enum):
    """Delivery format of a learning resource."""

    VIDEO = "video"
    ARTICLE = "article"
    PRACTICE = "practice"
    COURSE = "course"
    DOCUMENTATION = "documentation"


@dataclass(frozen=True, slots=True)
class LearningResource:
    """A real, publicly reachable resource a student can study from."""

    id: UUID
    title: str
    url: str
    provider: str
    format: ResourceFormat
    topics: tuple[str, ...]
    description: str
    difficulty: int
    is_general: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("Resource ID must be a UUID")

        for field_name, max_length in {
            "title": 200,
            "provider": 100,
            "description": 500,
        }.items():
            value = getattr(self, field_name)

            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Resource {field_name} is required")

            if len(value.strip()) > max_length:
                raise ValueError(
                    f"Resource {field_name} must be at most "
                    f"{max_length} characters"
                )

            object.__setattr__(self, field_name, value.strip())

        parsed = urlparse(self.url)

        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("Resource URL must be an https link")

        if not isinstance(self.format, ResourceFormat):
            raise ValueError("Resource format is not supported")

        cleaned_topics = tuple(
            dict.fromkeys(
                topic.strip().lower()
                for topic in self.topics
                if isinstance(topic, str) and topic.strip()
            )
        )

        if not cleaned_topics:
            raise ValueError("Resource needs at least one topic")

        object.__setattr__(self, "topics", cleaned_topics)

        if not isinstance(self.difficulty, int) or not 1 <= self.difficulty <= 5:
            raise ValueError("Resource difficulty must be 1 to 5")

    @property
    def topic_terms(self) -> frozenset[str]:
        """Search terms taken from the resource's topic tags."""

        terms: set[str] = set()

        for topic in self.topics:
            terms |= tokenize(topic)

        return frozenset(terms)

    @property
    def text_terms(self) -> frozenset[str]:
        """Search terms taken from the title and description."""

        return tokenize(f"{self.title} {self.description}")
