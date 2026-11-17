"""Errors raised by FA4 resource use cases."""


class StudyContextNotFoundError(LookupError):
    """The course or task is missing or belongs to another student."""


class ResourceNotFoundError(LookupError):
    """The resource is not in the active catalog."""
