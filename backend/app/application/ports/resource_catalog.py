"""Application contract for reading the curated resource catalog."""

from typing import Protocol
from uuid import UUID

from app.domain.resources.learning_resource import LearningResource


class ResourceCatalog(Protocol):
    """Read-only access to active learning resources."""

    def list_active(self) -> tuple[LearningResource, ...]:
        """Return every resource that may be recommended."""
        ...

    def get(self, resource_id: UUID) -> LearningResource | None:
        """Return one active resource, or None when it does not exist."""
        ...
