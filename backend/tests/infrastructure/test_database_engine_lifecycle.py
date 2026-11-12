"""No-PostgreSQL regression tests for pooled FastAPI database sessions."""

from concurrent.futures import ThreadPoolExecutor
from typing import Annotated

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.api.v1.persistent_planning import get_db_session
from app.infrastructure import database
from app.infrastructure.database import DatabaseEngineManager
from app.main import create_app


def test_engine_is_reused_and_disposed(monkeypatch):
    monkeypatch.setenv(
        "TIMEWISE_DATABASE_URL", "sqlite+pysqlite:///:memory:"
    )
    manager = DatabaseEngineManager()
    first = manager.get_engine()
    assert isinstance(first, Engine)
    assert first is manager.get_engine()

    manager.dispose()
    manager.dispose()  # Idempotent shutdown.
    second = manager.get_engine()
    try:
        assert second is not first
    finally:
        manager.dispose()


def test_engine_creation_is_thread_safe(monkeypatch):
    monkeypatch.setenv(
        "TIMEWISE_DATABASE_URL", "sqlite+pysqlite:///:memory:"
    )
    calls = []
    real_factory = database.create_database_engine

    def counted_factory():
        calls.append(1)
        return real_factory()

    monkeypatch.setattr(database, "create_database_engine", counted_factory)
    manager = DatabaseEngineManager()
    try:
        with ThreadPoolExecutor(max_workers=8) as executor:
            engines = list(executor.map(lambda _: manager.get_engine(), range(24)))
        assert len(calls) == 1
        assert all(engine is engines[0] for engine in engines)
    finally:
        manager.dispose()


def test_database_configuration_failure_can_be_retried(monkeypatch):
    monkeypatch.delenv("TIMEWISE_DATABASE_URL", raising=False)
    manager = DatabaseEngineManager()
    with pytest.raises(RuntimeError, match="TIMEWISE_DATABASE_URL"):
        manager.get_engine()

    monkeypatch.setenv(
        "TIMEWISE_DATABASE_URL", "sqlite+pysqlite:///:memory:"
    )
    try:
        assert manager.get_engine().url.drivername == "sqlite+pysqlite"
    finally:
        manager.dispose()


def test_fastapi_reuses_engine_but_not_request_sessions(monkeypatch):
    monkeypatch.setenv(
        "TIMEWISE_DATABASE_URL", "sqlite+pysqlite:///:memory:"
    )
    application = create_app()
    seen_sessions = []

    @application.get("/_test/database-ping")
    def database_ping(
        session: Annotated[Session, Depends(get_db_session)],
    ):
        seen_sessions.append(session)
        return {"value": session.execute(text("SELECT 1")).scalar_one()}

    manager = application.state.database_engine_manager
    with TestClient(application) as client:
        assert client.get("/_test/database-ping").json() == {"value": 1}
        engine = manager.get_engine()
        assert client.get("/_test/database-ping").json() == {"value": 1}
        assert engine is manager.get_engine()
        assert seen_sessions[0] is not seen_sessions[1]
        assert client.get("/api/v1/health").status_code == 200

    # The lifespan disposed the prior engine and can recreate it safely.
    recreated = manager.get_engine()
    try:
        assert recreated is not engine
    finally:
        manager.dispose()


def test_unconfigured_db_returns_503_without_breaking_health(monkeypatch):
    monkeypatch.delenv("TIMEWISE_DATABASE_URL", raising=False)
    application = create_app()

    @application.get("/_test/database-ping")
    def database_ping(
        session: Annotated[Session, Depends(get_db_session)],
    ):
        return {"ok": True}

    with TestClient(application) as client:
        assert client.get("/api/v1/health").status_code == 200
        response = client.get("/_test/database-ping")
        assert response.status_code == 503
        assert response.json()["detail"] == "Database is not configured."
