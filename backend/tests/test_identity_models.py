"""
Automated tests for GeoFarmX identity models.

Uses a temporary SQLite database with foreign key
enforcement enabled.

No production database tables are modified.
"""

from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest

from sqlalchemy import create_engine, event, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, configure_mappers
from sqlalchemy.schema import CreateTable

from app.db.base import Base
from app.models import AuthSession, Role, User


@pytest.fixture
def db_session():
    """Creates an isolated temporary test database."""

    engine = create_engine(
        "sqlite+pysqlite:///:memory:"
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(
        dbapi_connection,
        connection_record,
    ):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    tables = [
        Role.__table__,
        User.__table__,
        AuthSession.__table__,
    ]

    try:
        Base.metadata.create_all(
            engine,
            tables=tables,
        )

        with Session(engine) as session:
            yield session

    finally:
        engine.dispose()


def create_test_user(db_session):
    """Creates a synthetic farmer account."""

    role = Role(
        code="farmer",
        name="Farmer",
        description="Agricultural field management",
    )

    user = User(
        full_name="Test Farmer",
        email="farmer@example.com",
        password_hash="TEST_ONLY_NOT_A_REAL_PASSWORD_HASH",
        role=role,
    )

    db_session.add(user)
    db_session.flush()

    return user


def create_test_session(db_session, user):
    """Creates a synthetic authentication session."""

    now = datetime.now(timezone.utc)

    auth_session = AuthSession(
        user=user,
        token_hash="a" * 64,
        created_at=now,
        expires_at=now + timedelta(days=1),
    )

    db_session.add(auth_session)
    db_session.flush()

    return auth_session


def test_identity_model_metadata():
    """Verifies model registration and relationships."""

    configure_mappers()

    expected_tables = {
        "roles",
        "users",
        "auth_sessions",
    }

    assert expected_tables.issubset(
        Base.metadata.tables.keys()
    )

    assert "role" in User.__mapper__.relationships
    assert "users" in Role.__mapper__.relationships

    assert (
        "auth_sessions"
        in User.__mapper__.relationships
    )

    assert "user" in AuthSession.__mapper__.relationships


def test_postgresql_ddl_compatibility():
    """Verifies PostgreSQL-specific SQL compilation."""

    for model in [Role, User, AuthSession]:

        ddl = str(
            CreateTable(
                model.__table__
            ).compile(
                dialect=postgresql.dialect()
            )
        ).upper()

        assert "UUID" in ddl
        assert "TIMESTAMP WITH TIME ZONE" in ddl
        assert "PRIMARY KEY" in ddl


def test_user_role_and_session_relationships(db_session):
    """Verifies successful related entity creation."""

    user = create_test_user(db_session)

    auth_session = create_test_session(
        db_session,
        user,
    )

    assert isinstance(user.id, UUID)
    assert isinstance(user.role.id, UUID)

    assert user.role.code == "farmer"
    assert user.role_id == user.role.id

    assert user.is_active is True
    assert user.email_verified_at is None

    assert auth_session.user_id == user.id
    assert auth_session.user == user

    assert auth_session in user.auth_sessions


def test_duplicate_email_rejected(db_session):
    """Ensures duplicate user emails are rejected."""

    user = create_test_user(db_session)

    duplicate_user = User(
        full_name="Duplicate User",
        email=user.email,
        password_hash="TEST_ONLY_HASH",
        role_id=user.role_id,
    )

    db_session.add(duplicate_user)

    with pytest.raises(IntegrityError):
        db_session.flush()

    db_session.rollback()


def test_non_normalized_email_rejected(db_session):
    """Ensures stored emails must be normalized."""

    user = create_test_user(db_session)

    invalid_user = User(
        full_name="Invalid Email User",
        email="UPPERCASE@example.com",
        password_hash="TEST_ONLY_HASH",
        role_id=user.role_id,
    )

    db_session.add(invalid_user)

    with pytest.raises(IntegrityError):
        db_session.flush()

    db_session.rollback()


def test_invalid_session_expiration(db_session):
    """Rejects expiration before session creation."""

    user = create_test_user(db_session)

    now = datetime.now(timezone.utc)

    invalid_session = AuthSession(
        user_id=user.id,
        token_hash="b" * 64,
        created_at=now,
        expires_at=now - timedelta(hours=1),
    )

    db_session.add(invalid_session)

    with pytest.raises(IntegrityError):
        db_session.flush()

    db_session.rollback()


def test_duplicate_token_hash_rejected(db_session):
    """Ensures stored session digests are unique."""

    user = create_test_user(db_session)

    first_session = create_test_session(
        db_session,
        user,
    )

    now = datetime.now(timezone.utc)

    duplicate_session = AuthSession(
        user_id=user.id,
        token_hash=first_session.token_hash,
        created_at=now,
        expires_at=now + timedelta(days=1),
    )

    db_session.add(duplicate_session)

    with pytest.raises(IntegrityError):
        db_session.flush()

    db_session.rollback()


def test_user_deletion_cascades_sessions(db_session):
    """Verifies database-level session cleanup."""

    user = create_test_user(db_session)

    auth_session = create_test_session(
        db_session,
        user,
    )

    session_id = auth_session.id

    db_session.execute(
        User.__table__.delete().where(
            User.__table__.c.id == user.id
        )
    )

    remaining_session = db_session.execute(
        select(AuthSession.id).where(
            AuthSession.id == session_id
        )
    ).scalar_one_or_none()

    assert remaining_session is None


def test_assigned_role_deletion_restricted(db_session):
    """Prevents deletion of roles assigned to users."""

    user = create_test_user(db_session)

    db_session.delete(user.role)

    with pytest.raises(IntegrityError):
        db_session.flush()

    db_session.rollback()