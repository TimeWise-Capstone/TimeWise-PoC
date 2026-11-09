
"""Domain model for a student's academic course."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Course:
    """Validated academic course information."""

    id: UUID
    code: str
    name: str
    term: str

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise ValueError("Course ID must be a UUID")

        limits = {
            "code": 32,
            "name": 200,
            "term": 40,
        }

        for field_name, max_length in limits.items():
            value = getattr(self, field_name)

            if not isinstance(value, str):
                raise ValueError(
                    f"Course {field_name} must be text"
                )

            cleaned = value.strip()

            if not cleaned or len(cleaned) > max_length:
                raise ValueError(
                    f"Course {field_name} must contain "
                    f"1 to {max_length} characters"
                )

            object.__setattr__(
                self,
                field_name,
                cleaned,
            )
