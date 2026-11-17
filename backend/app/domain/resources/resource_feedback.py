"""Domain model for a student's feedback on a recommended resource."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ResourceFeedback:
    """Whether a recommended resource actually helped the student."""

    id: UUID
    resource_id: UUID
    helpful: bool
    topic: str
    recorded_at: datetime
    comment: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID) or not isinstance(
            self.resource_id, UUID
        ):
            raise ValueError("Feedback IDs must be UUIDs")

        if not isinstance(self.helpful, bool):
            raise ValueError("Helpful must be true or false")

        topic = self.topic.strip() if isinstance(self.topic, str) else ""

        if not 2 <= len(topic) <= 200:
            raise ValueError("Topic must contain 2 to 200 characters")

        object.__setattr__(self, "topic", topic)

        if (
            not isinstance(self.recorded_at, datetime)
            or self.recorded_at.tzinfo is None
        ):
            raise ValueError("Feedback time must be timezone-aware")

        if self.comment is not None:
            comment = self.comment.strip()

            if len(comment) > 500:
                raise ValueError("Comment must be at most 500 characters")

            object.__setattr__(self, "comment", comment or None)
