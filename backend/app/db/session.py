"""
Database engine and session management for GeoFarmX.

Provides:
- SQLAlchemy engine configuration
- PostgreSQL connection pooling
- Reusable session factory
- Database session cleanup
- Transaction management
"""

from contextlib import contextmanager
from functools import lru_cache
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """
    Create and cache the SQLAlchemy database engine.

    Connections are established when first required,
    rather than immediately during module import.
    """

    return create_engine(
        settings.database_url,

        # Verify pooled connections before using them.
        pool_pre_ping=True,

        # Maximum number of retained pooled connections.
        pool_size=5,

        # Additional connections allowed during peak usage.
        max_overflow=5,

        # Maximum waiting time for a pooled connection.
        pool_timeout=10,

        # Recycle older connections.
        pool_recycle=1800,

        # Do not print raw SQL queries by default.
        echo=False,

        # Hide SQL parameter values in engine error messages.
        hide_parameters=True,

        # PostgreSQL connection establishment timeout.
        connect_args={
            "connect_timeout": 5,
        },
    )


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """
    Create and cache the SQLAlchemy session factory.
    """

    return sessionmaker(
        bind=get_engine(),
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """
    Provide a database session.

    Intended for FastAPI dependency injection.

    Write operations must explicitly commit changes.
    Uncommitted changes are discarded when the session closes.
    """

    session = get_session_factory()()

    try:
        yield session

    except Exception:
        session.rollback()
        raise

    finally:
        session.close()


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """
    Provide a transactional database session.

    Automatically commits successful operations,
    rolls back failed operations and closes the session.
    """

    with get_session_factory().begin() as session:
        yield session

def dispose_database() -> None:
    """
    Release cached database infrastructure.

    Disposes the existing SQLAlchemy connection pool
    and clears cached engine and session factory objects.

    Does not create a new engine if the database
    has not been used.
    """

    try:

        if get_engine.cache_info().currsize > 0:
            get_engine().dispose()

    finally:

        get_session_factory.cache_clear()
        get_engine.cache_clear()