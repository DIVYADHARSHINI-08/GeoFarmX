"""
GeoFarmX source registry and provenance tests.

Validates data source metadata, variable definitions,
acquisition lifecycle and relational integrity.
"""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from sqlalchemy import (
    Column,
    MetaData,
    Table,
    Uuid,
    create_engine,
    event,
)
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, configure_mappers
from sqlalchemy.schema import CreateTable

from app.db.base import Base

from app.models import (
    DataSource,
    SourceVariable,
    DataAcquisition,
)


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

    # Temporary reference table used only for
    # relational foreign key testing.
    # The actual PostGIS geometry model is not
    # created in SQLite.

    reference_metadata = MetaData()

    Table(
        "field_boundaries",
        reference_metadata,
        Column(
            "id",
            Uuid(as_uuid=True),
            primary_key=True,
        ),
    )

    try:
        reference_metadata.create_all(engine)

        Base.metadata.create_all(
            engine,
            tables=[
                DataSource.__table__,
                SourceVariable.__table__,
                DataAcquisition.__table__,
            ],
        )

        with Session(engine) as session:
            yield session

    finally:
        engine.dispose()


def create_test_source(
    db_session,
    **overrides,
):
    """Creates a synthetic dataset registry entry."""

    attributes = {
        "code": "synthetic_weather",
        "provider": "Synthetic Test Provider",
        "dataset_name": "Synthetic Weather Dataset",
        "dataset_version": "1.0",
        "category": "weather",
        "coverage_scope": "global",
        "access_method": "api",
        "temporal_resolution": "daily",
    }

    attributes.update(overrides)

    source = DataSource(**attributes)

    db_session.add(source)
    db_session.flush()

    return source


def create_test_variable(
    db_session,
    source,
):
    """Creates a synthetic temperature variable."""

    variable = SourceVariable(
        source=source,
        code="temperature_2m",
        display_name="Air Temperature",
        native_unit="degC",
        canonical_unit="degC",
        data_kind="numeric",
        evidence_type="gridded_model",
    )

    db_session.add(variable)
    db_session.flush()

    return variable


def successful_acquisition_attributes(source):
    """Returns valid synthetic acquisition metadata."""

    now = datetime.now(timezone.utc)

    return {
        "source": source,
        "status": "succeeded",
        "created_at": now,
        "started_at": now,
        "finished_at": now + timedelta(seconds=2),
        "source_code_snapshot": source.code,
        "provider_snapshot": source.provider,
        "dataset_version_snapshot": source.dataset_version,
        "request_parameters": {
            "aggregation": "daily",
        },
        "asset_reference": "synthetic/weather/test.json",
    }


def test_source_metadata_and_postgresql_ddl():
    """Verifies model registration and SQL generation."""

    configure_mappers()

    expected_tables = {
        "data_sources",
        "source_variables",
        "data_acquisitions",
    }

    assert expected_tables.issubset(
        Base.metadata.tables.keys()
    )

    ddl = str(
        CreateTable(
            DataAcquisition.__table__
        ).compile(
            dialect=postgresql.dialect()
        )
    ).upper()

    assert "JSONB" in ddl
    assert "UUID" in ddl
    assert "FOREIGN KEY" in ddl


def test_source_and_variable_relationship(db_session):
    """Verifies registry and variable association."""

    source = create_test_source(db_session)

    variable = create_test_variable(
        db_session,
        source,
    )

    assert source.id is not None
    assert variable.source_id == source.id
    assert variable in source.variables

    assert source.is_enabled is False
    assert source.access_status == "unknown"
    assert source.license_status == "unknown"


def test_duplicate_source_code_rejected(db_session):
    """Ensures registry source codes are unique."""

    create_test_source(db_session)

    with pytest.raises(IntegrityError):
        create_test_source(db_session)

    db_session.rollback()


def test_duplicate_variable_code_rejected(db_session):
    """Prevents duplicate variable codes per source."""

    source = create_test_source(db_session)

    create_test_variable(db_session, source)

    with pytest.raises(IntegrityError):
        create_test_variable(db_session, source)

    db_session.rollback()


def test_invalid_regional_coverage(db_session):
    """Rejects regional sources without region metadata."""

    with pytest.raises(IntegrityError):

        create_test_source(
            db_session,
            coverage_scope="regional",
            country_code="IN",
            region_name=None,
        )

    db_session.rollback()


def test_unverified_source_cannot_be_enabled(db_session):
    """Prevents activation of unverified sources."""

    with pytest.raises(IntegrityError):

        create_test_source(
            db_session,
            is_enabled=True,
        )

    db_session.rollback()


def test_verified_source_can_be_enabled(db_session):
    """Verifies activation eligibility constraints."""

    now = datetime.now(timezone.utc)

    source = create_test_source(
        db_session,
        access_status="available",
        license_status="permitted",
        license_identifier="Synthetic test permission",
        license_checked_at=now,
        last_verified_at=now,
        is_enabled=True,
    )

    assert source.is_enabled is True


def test_successful_acquisition(db_session):
    """Verifies successful acquisition metadata."""

    source = create_test_source(db_session)

    acquisition = DataAcquisition(
        **successful_acquisition_attributes(source)
    )

    db_session.add(acquisition)
    db_session.flush()

    assert acquisition.id is not None
    assert acquisition.source_id == source.id
    assert acquisition.status == "succeeded"

    assert (
        acquisition.dataset_version_snapshot
        == "1.0"
    )

    assert (
        acquisition.request_parameters["aggregation"]
        == "daily"
    )

    assert acquisition in source.acquisitions


@pytest.mark.parametrize(
    "invalid_case",
    [
        "failed_without_error",
        "success_without_asset",
        "finish_before_start",
    ],
)
def test_invalid_acquisition_rejected(
    db_session,
    invalid_case,
):
    """Verifies acquisition lifecycle constraints."""

    source = create_test_source(db_session)

    attributes = successful_acquisition_attributes(
        source
    )

    if invalid_case == "failed_without_error":

        attributes["status"] = "failed"
        attributes["error_code"] = None

    elif invalid_case == "success_without_asset":

        attributes["asset_reference"] = None

    elif invalid_case == "finish_before_start":

        attributes["finished_at"] = (
            attributes["started_at"]
            - timedelta(seconds=10)
        )

    acquisition = DataAcquisition(
        **attributes
    )

    db_session.add(acquisition)

    with pytest.raises(IntegrityError):
        db_session.flush()

    db_session.rollback()


def test_invalid_boundary_reference(db_session):
    """Rejects nonexistent field boundary references."""

    source = create_test_source(db_session)

    attributes = successful_acquisition_attributes(
        source
    )

    attributes["field_boundary_id"] = uuid4()

    acquisition = DataAcquisition(
        **attributes
    )

    db_session.add(acquisition)

    with pytest.raises(IntegrityError):
        db_session.flush()

    db_session.rollback()


def test_referenced_source_deletion_restricted(db_session):
    """Protects registry entries with dependent records."""

    source = create_test_source(db_session)

    create_test_variable(db_session, source)

    db_session.delete(source)

    with pytest.raises(IntegrityError):
        db_session.flush()

    db_session.rollback()