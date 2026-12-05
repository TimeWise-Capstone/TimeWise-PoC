"""Student account status and explicit self-registration.

GET  /api/v1/account  -> 200 if the caller has a TimeWise account,
                         403 "Student account is not provisioned." otherwise.
POST /api/v1/account  -> 201 when a new account is created, 200 when the
                         caller already has one (idempotent).

Self-registration is only available in OIDC mode and only when the operator
sets TIMEWISE_SELF_REGISTRATION=enabled. In local-demo mode the demo student
is preconfigured, so POST simply confirms it.
"""

import logging
import os
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.v1.auth import (
    bearer_scheme,
    current_auth_mode,
    get_current_student_id,
    verify_oidc_identity,
)
from app.infrastructure.repositories.student_registration_repository import (
    SqlAlchemyStudentRegistrationRepository,
)


logger = logging.getLogger("timewise.account")

router = APIRouter(prefix="/api/v1/account", tags=["Account"])


class AccountStatus(BaseModel):
    registered: bool
    created: bool = False


def self_registration_enabled() -> bool:
    return os.environ.get("TIMEWISE_SELF_REGISTRATION") == "enabled"


@router.get("", response_model=AccountStatus)
def get_account(
    _student_id: Annotated[UUID, Depends(get_current_student_id)],
) -> AccountStatus:
    """Resolving the student is the whole check; unregistered callers get 403."""
    return AccountStatus(registered=True)


@router.post(
    "",
    response_model=AccountStatus,
    responses={201: {"model": AccountStatus}},
)
def create_account(
    request: Request,
    response: Response,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer_scheme)
    ],
) -> AccountStatus:
    mode = current_auth_mode()

    if mode == "local-demo":
        # Validates the demo token; the demo student already exists.
        get_current_student_id(credentials, request)
        return AccountStatus(registered=True, created=False)

    if mode != "oidc":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Student authentication is not configured.",
        )

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Valid student authentication is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    identity = verify_oidc_identity(request, credentials.credentials)

    if not self_registration_enabled():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-registration is disabled. Contact your TimeWise administrator.",
        )

    try:
        engine = request.app.state.database_engine_manager.get_engine()
        with Session(engine) as session:
            result = SqlAlchemyStudentRegistrationRepository(session).register(
                identity
            )
    except (AttributeError, RuntimeError, SQLAlchemyError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Student identity storage is unavailable.",
        ) from exc

    if result.created:
        logger.info(
            "account self-registered student_id=%s issuer=%s",
            result.student_id,
            identity.issuer,
        )
        response.status_code = status.HTTP_201_CREATED

    return AccountStatus(registered=True, created=result.created)
