"""Safety contracts for explicitly isolated PostgreSQL tests.

This module is test infrastructure only. It must never be imported
by the production application.

Set both the suite-specific test URL and TIMEWISE_DATABASE_URL
to the same dedicated loopback PostgreSQL test database.

The normal development database is deliberately not permitted.
"""

import os
from pathlib import Path

from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.engine import make_url


PROFILES = {
    "general": (
        "TIMEWISE_PG_TEST_DATABASE_URL",
        "timewise_pg_test",
        "timewise_pg_test",
    ),
    "fa2_recovery": (
        "TIMEWISE_FA2_RECOVERY_TEST_DATABASE_URL",
        "timewise_fa2_recovery_test",
        "timewise_fa2_test",
    ),
    "fa2_lock": (
        "TIMEWISE_FA2_LOCK_TEST_DATABASE_URL",
        "timewise_fa2_recovery_test",
        "timewise_fa2_test",
    ),
    "legacy": (
        "TIMEWISE_S23_TEST_DATABASE_URL",
        "timewise_s23_test",
        "timewise_s23_test",
    ),
}


def isolated_url_matches(url, profile):
    """Validate a configured target without opening a connection.

    Fail closed for missing configuration, remote hosts, the
    ordinary development port, query options or libpq overrides.
    Never include submitted URLs in an error message.
    """
    if profile not in PROFILES:
        return False

    variable, database, username = PROFILES[profile]

    explicit = os.environ.get(variable)
    application = os.environ.get("TIMEWISE_DATABASE_URL")

    if not explicit or not application:
        return False

    # Reject inherited libpq configuration. The connection must
    # be determined by the explicitly approved URL.
    if any(
        key.upper().startswith("PG")
        for key in os.environ
    ):
        return False

    try:
        actual = make_url(url)
        expected = make_url(explicit)
        application_url = make_url(application)

        return (
            actual == expected == application_url
            and actual.drivername == "postgresql+psycopg"
            and actual.host == "127.0.0.1"
            and actual.port is not None
            and 1024 <= actual.port <= 65535
            and actual.port != 5432
            and actual.database == database
            and actual.username == username
            and bool(actual.password)
            and not actual.query
        )

    except Exception:
        return False


def require_isolated_url(url, profile):
    """Reject an unapproved database URL before connecting."""
    if not isolated_url_matches(url, profile):
        raise RuntimeError(
            "Unsafe or missing isolated PostgreSQL test configuration."
        )


def expected_migration_head():
    """Resolve the single current head from tracked migrations."""
    migrations = (
        Path(__file__).resolve().parents[2] / "migrations"
    )

    heads = ScriptDirectory(str(migrations)).get_heads()

    if len(heads) != 1:
        raise RuntimeError(
            "Expected exactly one Alembic migration head."
        )

    return heads[0]


def require_isolated_database(engine, profile):
    """Verify target identity and empty student data before writes."""
    try:
        require_isolated_url(engine.url, profile)

        _, database, username = PROFILES[profile]

        with engine.connect() as connection:
            identity = connection.execute(
                text(
                    "SELECT current_database(), current_user, "
                    "session_user, current_schema()"
                )
            ).one()

            if tuple(identity) != (
                database, username, username, "public"
            ):
                raise RuntimeError(
                    "Unexpected PostgreSQL database identity."
                )

            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

            if revision != expected_migration_head():
                raise RuntimeError(
                    "Isolated PostgreSQL schema is not at current head."
                )

            students = connection.execute(
                text("SELECT COUNT(*) FROM students")
            ).scalar_one()

            if students != 0:
                raise RuntimeError(
                    "Isolated PostgreSQL database contains student data."
                )

    except BaseException:
        engine.dispose()
        raise
