
"""Common TimeWise student authentication for local demo and OIDC mode."""

import os
import secrets
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.infrastructure.repositories.external_identity_repository import (
    SqlAlchemyExternalIdentityRepository,
)
from app.security.oidc_tokens import (
    AuthenticationConfigurationError,
    InvalidAccessToken,
)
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


def _authentication_unavailable() -> NoReturn:
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Student authentication is not configured.",
    )


def _get_registered_oidc_student_id(request: Request, token: str) -> UUID:
    """Verify access token before resolving a trusted, existing student link."""
    try:
        verifier_manager = request.app.state.oidc_verifier_manager
        verifier = verifier_manager.get_verifier()
    except (AttributeError, AuthenticationConfigurationError):
        _authentication_unavailable()

    try:
        verified_identity = verifier.verify(token)
    except InvalidAccessToken:
        _unauthorized()

    try:
        engine = request.app.state.database_engine_manager.get_engine()
        with Session(engine) as session:
            student_id = SqlAlchemyExternalIdentityRepository(
                session
            ).resolve_student_id(verified_identity)
    except (AttributeError, RuntimeError, SQLAlchemyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Student identity storage is unavailable.",
        ) from exc

    if student_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student account is not provisioned.",
        )
    return student_id


def get_current_student_id(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    request: Request,
) -> UUID:
    """Return only the internal student UUID, never client-provided identity."""
    if credentials is None:
        _unauthorized()

    environment = os.environ.get("TIMEWISE_ENVIRONMENT")
    mode = os.environ.get("TIMEWISE_AUTH_MODE")

    if environment in {"production", "staging"} and mode == "oidc":
        return _get_registered_oidc_student_id(request, credentials.credentials)

    if environment != "development" or mode != "local-demo":
        _authentication_unavailable()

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
