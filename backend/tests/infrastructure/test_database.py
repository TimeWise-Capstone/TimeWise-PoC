
"""Tests for TimeWise database configuration and sessions."""

import pytest
from sqlalchemy import text

from app.infrastructure.database import (
    create_database_engine,
    create_session_factory,
)


def test_database_url_is_required(monkeypatch):
    monkeypatch.delenv("TIMEWISE_DATABASE_URL", raising=False)

    with pytest.raises(RuntimeError, match="TIMEWISE_DATABASE_URL"):
        create_database_engine()


def test_engine_uses_environment_configuration(monkeypatch):
    monkeypatch.setenv(
        "TIMEWISE_DATABASE_URL",
        "sqlite+pysqlite:///:memory:",
    )

    engine = create_database_engine()

    try:
        assert engine.url.drivername == "sqlite+pysqlite"
    finally:
        engine.dispose()


def test_explicit_url_overrides_environment(monkeypatch):
    monkeypatch.setenv(
        "TIMEWISE_DATABASE_URL",
        "invalid-database-url",
    )

    engine = create_database_engine(
        "sqlite+pysqlite:///:memory:"
    )

    try:
        assert engine.url.drivername == "sqlite+pysqlite"
    finally:
        engine.dispose()


def test_session_factory_executes_database_query():
    engine = create_database_engine(
        "sqlite+pysqlite:///:memory:"
    )
    factory = create_session_factory(engine)

    try:
        with factory() as session:
            result = session.execute(text("SELECT 1"))
            assert result.scalar_one() == 1
    finally:
        engine.dispose()
