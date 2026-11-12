"""PoC demonstration route must never be exposed in non-local environments."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

DEMO_ROUTE = "/api/v1/demo/planning/generate"


@pytest.mark.parametrize(
    ("environment", "auth_mode", "expected_registered"),
    [
        ("development", "local-demo", True),
        ("production", "oidc", False),
        ("staging", "oidc", False),
        ("production", "local-demo", False),
        ("development", "oidc", False),
        (None, None, False),
        ("", "", False),
    ],
)
def test_demo_route_registered_only_for_local_demo(
    monkeypatch, environment, auth_mode, expected_registered
):
    for name, value in (
        ("TIMEWISE_ENVIRONMENT", environment),
        ("TIMEWISE_AUTH_MODE", auth_mode),
    ):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)

    with TestClient(create_app()) as client:
        openapi_paths = client.get("/openapi.json").json()["paths"]
        assert (DEMO_ROUTE in openapi_paths) is expected_registered
        if not expected_registered:
            # Even a well-formed request cannot reach an unmounted route.
            assert client.post(DEMO_ROUTE, json={}).status_code == 404
        # Health remains available independent of auth config.
        assert client.get("/api/v1/health").status_code == 200
