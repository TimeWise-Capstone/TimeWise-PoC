
"""Database engine and session factory for TimeWise."""

import os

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
