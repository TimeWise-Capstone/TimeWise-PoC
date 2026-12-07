"""Offline regression tests for the PostgreSQL safety guard."""

import os

import pytest

from tests.infrastructure._postgres_test_safety import (
    PROFILES,
    isolated_url_matches,
    require_isolated_database,
)


@pytest.fixture
def clean_database_environment(monkeypatch):
    for key in list(os.environ):
        if (
            key.upper().startswith("PG")
            or key == "TIMEWISE_DATABASE_URL"
            or key in {
                profile[0]
                for profile in PROFILES.values()
            }
        ):
            monkeypatch.delenv(key, raising=False)


@pytest.mark.parametrize("profile", sorted(PROFILES))
def test_accepts_explicit_dedicated_test_url(
    monkeypatch,
    clean_database_environment,
    profile,
):
    variable, database, username = PROFILES[profile]

    url = (
        f"postgresql+psycopg://{username}:synthetic-password"
        f"@127.0.0.1:55450/{database}"
    )

    monkeypatch.setenv(variable, url)
    monkeypatch.setenv("TIMEWISE_DATABASE_URL", url)

    assert isolated_url_matches(url, profile)


@pytest.mark.parametrize(
    "variation",
    [
        "remote-host",
        "development-port",
        "development-database",
        "wrong-username",
        "missing-password",
        "missing-explicit-url",
        "application-url-mismatch",
        "query-override",
        "libpq-host-override",
        "wrong-driver",
        "unknown-profile",
    ],
)
def test_rejects_unsafe_configuration(
    monkeypatch,
    clean_database_environment,
    variation,
):
    profile = "general"

    variable, database, username = PROFILES[profile]

    url = (
        f"postgresql+psycopg://{username}:synthetic-password"
        f"@127.0.0.1:55450/{database}"
    )

    if variation == "remote-host":
        url = url.replace("127.0.0.1", "192.0.2.1")

    elif variation == "development-port":
        url = url.replace(":55450/", ":5432/")

    elif variation == "development-database":
        url = url.replace(
            "/timewise_pg_test", "/timewise_dev"
        )

    elif variation == "wrong-username":
        url = url.replace(
            "://timewise_pg_test:", "://timewise_dev:"
        )

    elif variation == "missing-password":
        url = url.replace(":synthetic-password", "")

    elif variation == "query-override":
        url += "?host=192.0.2.1"

    elif variation == "wrong-driver":
        url = url.replace(
            "postgresql+psycopg", "postgresql+psycopg2"
        )

    monkeypatch.setenv(variable, url)
    monkeypatch.setenv("TIMEWISE_DATABASE_URL", url)

    if variation == "missing-explicit-url":
        monkeypatch.delenv(variable)

    elif variation == "application-url-mismatch":
        monkeypatch.setenv(
            "TIMEWISE_DATABASE_URL",
            url.replace(":55450/", ":55451/"),
        )

    elif variation == "libpq-host-override":
        monkeypatch.setenv("PGHOSTADDR", "192.0.2.1")

    elif variation == "unknown-profile":
        profile = "unknown"

    assert not isolated_url_matches(url, profile)


def test_invalid_target_never_opens_database_connection(
    clean_database_environment,
):
    class ForbiddenEngine:
        url = (
            "postgresql+psycopg://timewise_dev:synthetic"
            "@127.0.0.1:5432/timewise_dev"
        )

        disposed = False

        def connect(self):
            pytest.fail(
                "Unsafe target attempted a database connection."
            )

        def dispose(self):
            self.disposed = True

    engine = ForbiddenEngine()

    with pytest.raises(
        RuntimeError,
        match="Unsafe or missing isolated PostgreSQL",
    ):
        require_isolated_database(engine, "general")

    assert engine.disposed
