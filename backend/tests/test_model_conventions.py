"""
Tests for GeoFarmX ORM model conventions.

Uses isolated test metadata and an in-memory database.
No permanent GeoFarmX database tables are modified.
"""

from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    MetaData,
    String,
    Uuid,
    create_engine,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
)
from sqlalchemy.schema import CreateTable

from app.db.base import Base, NAMING_CONVENTION
from app.models.mixins import (
    CreatedAtMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class ExampleBase(DeclarativeBase):
    """
    Isolated declarative base for testing.
    """

    metadata = MetaData(
        naming_convention=NAMING_CONVENTION
    )


class ExampleRecord(
    UUIDPrimaryKeyMixin,
    TimestampMixin,
    ExampleBase,
):
    """
    Temporary mutable ORM model.
    """

    __tablename__ = "example_records"

    __table_args__ = (
        CheckConstraint(
            "length(name) > 0",
            name="name_not_empty",
        ),
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        unique=True,
    )


class ExampleEvent(
    UUIDPrimaryKeyMixin,
    CreatedAtMixin,
    ExampleBase,
):
    """
    Temporary append-only ORM model.
    """

    __tablename__ = "example_events"


def test_base_naming_convention():
    """
    Verifies shared metadata and test isolation.
    """

    assert Base.metadata.naming_convention["pk"] == (
        "pk_%(table_name)s"
    )

    assert (
        ExampleRecord.__table__.metadata
        is not Base.metadata
    )


def test_uuid_primary_key():
    """
    Verifies UUID primary key configuration.
    """

    column = ExampleRecord.__table__.c.id

    assert column.primary_key is True
    assert column.nullable is False
    assert isinstance(column.type, Uuid)
    assert column.type.as_uuid is True
    assert column.default is not None
    assert column.default.is_callable


def test_timestamp_columns():
    """
    Verifies creation and modification timestamps.
    """

    created = ExampleRecord.__table__.c.created_at
    updated = ExampleRecord.__table__.c.updated_at

    assert created.nullable is False
    assert updated.nullable is False

    assert created.type.timezone is True
    assert updated.type.timezone is True

    assert created.server_default is not None
    assert updated.server_default is not None
    assert updated.onupdate is not None

    assert "created_at" in ExampleEvent.__table__.c
    assert "updated_at" not in ExampleEvent.__table__.c


def test_constraint_naming():
    """
    Verifies standardized database constraint names.
    """

    table = ExampleRecord.__table__

    constraint_names = {
        constraint.name
        for constraint in table.constraints
    }

    assert table.primary_key.name == (
        "pk_example_records"
    )

    assert "uq_example_records_name" in constraint_names

    assert (
        "ck_example_records_name_not_empty"
        in constraint_names
    )


def test_postgresql_ddl_compatibility():
    """
    Verifies PostgreSQL-compatible SQL generation.
    """

    statement = CreateTable(
        ExampleRecord.__table__
    )

    ddl = str(
        statement.compile(
            dialect=postgresql.dialect()
        )
    ).upper()

    assert "UUID" in ddl
    assert "TIMESTAMP WITH TIME ZONE" in ddl
    assert "PRIMARY KEY (ID)" in ddl


def test_model_insert_and_generated_values():
    """
    Verifies automatic UUID and timestamp generation
    using an isolated in-memory SQLite database.
    """

    engine = create_engine(
        "sqlite+pysqlite:///:memory:"
    )

    try:
        ExampleBase.metadata.create_all(engine)

        with Session(engine) as session:
            first = ExampleRecord(name="First record")
            second = ExampleRecord(name="Second record")

            session.add_all([first, second])
            session.flush()

            assert isinstance(first.id, UUID)
            assert isinstance(second.id, UUID)

            assert first.id != second.id

            assert first.created_at is not None
            assert first.updated_at is not None

            assert second.created_at is not None
            assert second.updated_at is not None

            session.rollback()

    finally:
        engine.dispose()