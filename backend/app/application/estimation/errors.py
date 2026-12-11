"""Errors raised by FA4 effort estimation use cases."""


class EffortTaskNotFoundError(LookupError):
    """The task is missing or belongs to another student."""
