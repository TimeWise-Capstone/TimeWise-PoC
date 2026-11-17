
"""API contracts for persistent student courses."""

from typing import Annotated
from uuid import UUID

from pydantic import StringConstraints

from app.api.v1.planning_schemas import ApiSchema


CourseCode = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=32,
    ),
]

CourseName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=200,
    ),
]

CourseTerm = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=40,
    ),
]


class SaveCourseRequest(ApiSchema):
    """Validated academic course information."""

    code: CourseCode
    name: CourseName
    term: CourseTerm


class CourseResponse(SaveCourseRequest):
    """A persisted course belonging to the authenticated student."""

    id: UUID
