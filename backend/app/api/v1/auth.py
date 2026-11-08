
"""Development authentication boundary for TimeWise.

Local PoC only. Replace with verified identity-provider
authentication before any public deployment.
"""

import os
import secrets
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)


bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized() -> NoReturn:
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Valid student authentication is required.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_student_id(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> UUID:
    """Derive student identity from a verified local demo token."""

    if credentials is None:
        _unauthorized()

    # Development authentication must be enabled explicitly.
    if (
        os.environ.get("TIMEWISE_ENVIRONMENT") != "development"
        or os.environ.get("TIMEWISE_AUTH_MODE") != "local-demo"
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Student authentication is not configured.",
        )

    expected_token = os.environ.get("TIMEWISE_DEMO_TOKEN")
    configured_student = os.environ.get(
        "TIMEWISE_DEMO_STUDENT_ID"
    )

    if (
        not expected_token
        or len(expected_token) < 32
        or not configured_student
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Local authentication configuration is incomplete.",
        )

    try:
        student_id = UUID(configured_student)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Configured student identity is invalid.",
        ) from exc

    if not secrets.compare_digest(
        credentials.credentials,
        expected_token,
    ):
        _unauthorized()

    return student_id
