
"""Database engine and session factory for TimeWise."""

import os
from threading import Lock

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker


def create_database_engine(database_url: str | None = None) -> Engine:
    """Create a database engine without opening a connection yet."""
    url = (
        os.environ.get("TIMEWISE_DATABASE_URL")
        if database_url is None
        else database_url
    )

    if not url or not url.strip():
        raise RuntimeError(
            "TIMEWISE_DATABASE_URL must be configured."
        )

    return create_engine(url, pool_pre_ping=True)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a factory for short-lived database sessions."""
    return sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )


class DatabaseEngineManager:
    """Reuse one SQLAlchemy engine within one FastAPI application.

    The engine is created on the first database request, so routes such
    as /health do not require PostgreSQL to be configured at startup.
    Each FastAPI worker has its own application and connection pool.
    """

    def __init__(self) -> None:
        self._lock = Lock()
        self._engine: Engine | None = None

    def get_engine(self) -> Engine:
        """Return the lazily initialized, thread-safe shared engine."""
        with self._lock:
            if self._engine is None:
                self._engine = create_database_engine()
            return self._engine

    def dispose(self) -> None:
        """Close the pool on application shutdown; allow safe repeat calls."""
        with self._lock:
            if self._engine is not None:
                self._engine.dispose()
                self._engine = None
