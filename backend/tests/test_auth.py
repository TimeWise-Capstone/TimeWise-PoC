
"""Tests for the local TimeWise authentication boundary."""

from uuid import UUID

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.v1.auth import get_current_student_id
from app.api.v1.persistent_planning_schemas import (
    GeneratePersistentPlanRequest,
)


STUDENT_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
OTHER_STUDENT_ID = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
DEMO_TOKEN = "test-only-token-" + ("A" * 40)

AUTH_HEADERS = {
    "Authorization": f"Bearer {DEMO_TOKEN}",
}


@pytest.fixture
def client(monkeypatch):
    """Configure isolated, test-only development authentication."""

    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", DEMO_TOKEN)
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(STUDENT_ID))

    app = FastAPI()

    @app.get("/protected")
    def protected(
        student_id: UUID = Depends(get_current_student_id),
    ):
        return {"student_id": str(student_id)}

    with TestClient(app) as test_client:
        yield test_client


def test_missing_token_returns_401(client):
    response = client.get("/protected")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_invalid_token_returns_401(client):
    response = client.get(
        "/protected",
        headers={"Authorization": "Bearer incorrect-token"},
    )

    assert response.status_code == 401


def test_valid_token_returns_authenticated_student(client):
    response = client.get(
        "/protected",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200
    assert response.json() == {
        "student_id": str(STUDENT_ID)
    }


def test_client_cannot_override_student_identity(client):
    response = client.get(
        f"/protected?student_id={OTHER_STUDENT_ID}",
        headers={
            **AUTH_HEADERS,
            "X-Student-ID": str(OTHER_STUDENT_ID),
        },
    )

    assert response.status_code == 200
    assert response.json()["student_id"] == str(STUDENT_ID)


def test_production_environment_disables_demo_auth(
    client, monkeypatch
):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "production")

    response = client.get(
        "/protected",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 503


def test_incorrect_authentication_mode_is_rejected(
    client, monkeypatch
):
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "disabled")

    response = client.get(
        "/protected",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 503


def test_missing_demo_secret_is_rejected(client, monkeypatch):
    monkeypatch.delenv("TIMEWISE_DEMO_TOKEN")

    response = client.get(
        "/protected",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 503


def test_invalid_configured_student_id_is_rejected(
    client, monkeypatch
):
    monkeypatch.setenv(
        "TIMEWISE_DEMO_STUDENT_ID",
        "not-a-valid-uuid",
    )

    response = client.get(
        "/protected",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 503


def test_persistent_request_rejects_client_student_id():
    with pytest.raises(ValidationError):
        GeneratePersistentPlanRequest.model_validate({
            "evaluated_at": "2026-11-20T08:00:00Z",
            "student_id": str(OTHER_STUDENT_ID),
        })
