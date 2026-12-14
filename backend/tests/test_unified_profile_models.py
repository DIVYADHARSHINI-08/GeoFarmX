"""
GeoFarmX environmental observation and
Unified Farm Profile model tests.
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
    EnvironmentalObservation,
    UnifiedFarmProfile,
    ProfileObservation,
)


@pytest.fixture
def db_context():
    """Creates an isolated relational test database."""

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

    reference_metadata = MetaData()

    boundary_table = Table(
        "field_boundaries",
        reference_metadata,
        Column(
            "id",
            Uuid(as_uuid=True),
            primary_key=True,
        ),
    )

    boundary_a = uuid4()
    boundary_b = uuid4()

    try:
        reference_metadata.create_all(engine)

        with engine.begin() as connection:

            connection.execute(
                boundary_table.insert(),
                [
                    {"id": boundary_a},
                    {"id": boundary_b},
                ],
            )

        Base.metadata.create_all(
            engine,
            tables=[
                DataSource.__table__,
                SourceVariable.__table__,
                DataAcquisition.__table__,
                EnvironmentalObservation.__table__,
                UnifiedFarmProfile.__table__,
                ProfileObservation.__table__,
            ],
        )

        with Session(engine) as session:
            yield session, boundary_a, boundary_b

    finally:
        engine.dispose()


def create_source_context(
    session,
    boundary_id,
    code="synthetic_weather",
):
    """Creates synthetic source and acquisition records."""

    source = DataSource(
        code=code,
        provider="Synthetic Test Provider",
        dataset_name="Synthetic Weather Dataset",
        dataset_version="1.0",
        category="weather",
        coverage_scope="global",
        access_method="api",
    )

    variable = SourceVariable(
        source=source,
        code="precipitation",
        display_name="Precipitation",
        native_unit="mm",
        canonical_unit="mm",
        data_kind="numeric",
        evidence_type="gridded_model",
    )

    now = datetime.now(timezone.utc)

    acquisition = DataAcquisition(
        source=source,
        field_boundary_id=boundary_id,
        status="succeeded",
        created_at=now,
        started_at=now,
        finished_at=now,
        source_code_snapshot=source.code,
        provider_snapshot=source.provider,
        dataset_version_snapshot="1.0",
        asset_reference="synthetic/weather.json",
        request_parameters={},
    )

    session.add_all(
        [source, variable, acquisition]
    )

    session.flush()

    return source, variable, acquisition


def create_observation(
    session,
    boundary_id,
    source_context,
    **overrides,
):
    """Creates a synthetic normalized observation."""

    source, variable, acquisition = source_context

    now = datetime.now(timezone.utc)

    attributes = {
        "field_boundary_id": boundary_id,
        "source_id": source.id,
        "source_variable_id": variable.id,
        "acquisition_id": acquisition.id,
        "variable_code_snapshot": variable.code,
        "data_kind": "numeric",
        "numeric_value": 12.5,
        "native_unit": "mm",
        "unit": "mm",
        "value_status": "present",
        "evidence_type": "gridded_model",
        "temporal_kind": "observation",
        "valid_from": now - timedelta(days=1),
        "valid_to": now,
        "spatial_support": "grid_cell",
        "quality_status": "good",
        "processing_version": "test-1.0",
    }

    attributes.update(overrides)

    observation = EnvironmentalObservation(
        **attributes
    )

    session.add(observation)
    session.flush()

    return observation


def create_profile(
    session,
    boundary_id,
    version=1,
):
    """Creates a synthetic field intelligence profile."""

    profile = UnifiedFarmProfile(
        field_boundary_id=boundary_id,
        version=version,
        as_of=datetime.now(timezone.utc),
        schema_version="1.0",
        generation_version="test-1.0",
        status="draft",
        location_context={"country_code": "IN"},
        agricultural_context={},
        environmental_summary={},
        quality_summary={},
    )

    session.add(profile)
    session.flush()

    return profile


def test_metadata_and_postgresql_ddl():
    """Verifies model registration and SQL generation."""

    configure_mappers()

    expected_tables = {
        "environmental_observations",
        "unified_farm_profiles",
        "profile_observations",
    }

    assert expected_tables.issubset(
        Base.metadata.tables.keys()
    )

    ddl = str(
        CreateTable(
            EnvironmentalObservation.__table__
        ).compile(
            dialect=postgresql.dialect()
        )
    ).upper()

    assert "JSONB" in ddl
    assert "UUID" in ddl
    assert "FOREIGN KEY" in ddl


def test_zero_is_valid_observation(db_context):
    """Ensures zero is not interpreted as missing data."""

    session, boundary_a, boundary_b = db_context

    context = create_source_context(
        session,
        boundary_a,
    )

    observation = create_observation(
        session,
        boundary_a,
        context,
        numeric_value=0.0,
    )

    assert observation.numeric_value == 0.0
    assert observation.value_status == "present"


def test_missing_observation(db_context):
    """Verifies explicit missing information."""

    session, boundary_a, boundary_b = db_context

    context = create_source_context(
        session,
        boundary_a,
    )

    observation = create_observation(
        session,
        boundary_a,
        context,
        value_status="missing",
        numeric_value=None,
        missing_reason="No usable provider data",
    )

    assert observation.numeric_value is None
    assert observation.value_status == "missing"


@pytest.mark.parametrize(
    "invalid_attributes",
    [
        {
            "value_status": "missing",
            "numeric_value": 12.5,
            "missing_reason": "Unavailable",
        },
        {
            "value_status": "present",
            "numeric_value": None,
        },
        {
            "valid_pixel_fraction": 1.5,
        },
        {
            "temporal_kind": "forecast",
            "issued_at": None,
        },
    ],
    ids=[
        "missing_with_numeric_value",
        "present_without_value",
        "invalid_pixel_fraction",
        "forecast_without_issue_time",
    ],
)
def test_invalid_observation_rejected(
    db_context,
    invalid_attributes,
):
    """Verifies invalid observation rejection."""

    session, boundary_a, boundary_b = db_context

    context = create_source_context(
        session,
        boundary_a,
    )

    with pytest.raises(IntegrityError):

        create_observation(
            session,
            boundary_a,
            context,
            **invalid_attributes,
        )

    session.rollback()


def test_cross_source_variable_rejected(db_context):
    """Prevents mismatched variable and source references."""

    session, boundary_a, boundary_b = db_context

    context_a = create_source_context(
        session,
        boundary_a,
        code="synthetic_source_a",
    )

    context_b = create_source_context(
        session,
        boundary_a,
        code="synthetic_source_b",
    )

    with pytest.raises(IntegrityError):

        create_observation(
            session,
            boundary_a,
            context_a,
            source_variable_id=context_b[1].id,
        )

    session.rollback()


def test_cross_boundary_acquisition_rejected(db_context):
    """Prevents cross-field acquisition references."""

    session, boundary_a, boundary_b = db_context

    context = create_source_context(
        session,
        boundary_a,
    )

    with pytest.raises(IntegrityError):

        create_observation(
            session,
            boundary_b,
            context,
        )

    session.rollback()


def test_profile_evidence_association(db_context):
    """Verifies consistent profile evidence references."""

    session, boundary_a, boundary_b = db_context

    context = create_source_context(
        session,
        boundary_a,
    )

    observation = create_observation(
        session,
        boundary_a,
        context,
    )

    profile = create_profile(
        session,
        boundary_a,
    )

    link = ProfileObservation(
        profile_id=profile.id,
        observation_id=observation.id,
        field_boundary_id=boundary_a,
        evidence_role="primary",
    )

    session.add(link)
    session.flush()

    assert link.id is not None
    assert link.profile_id == profile.id
    assert link.observation_id == observation.id


def test_cross_boundary_profile_link_rejected(db_context):
    """Rejects evidence belonging to another boundary."""

    session, boundary_a, boundary_b = db_context

    context = create_source_context(
        session,
        boundary_a,
    )

    observation = create_observation(
        session,
        boundary_a,
        context,
    )

    profile = create_profile(
        session,
        boundary_b,
    )

    link = ProfileObservation(
        profile_id=profile.id,
        observation_id=observation.id,
        field_boundary_id=boundary_b,
    )

    session.add(link)

    with pytest.raises(IntegrityError):
        session.flush()

    session.rollback()


def test_duplicate_profile_version_rejected(db_context):
    """Prevents duplicate versions for one boundary."""

    session, boundary_a, boundary_b = db_context

    create_profile(
        session,
        boundary_a,
        version=1,
    )

    with pytest.raises(IntegrityError):

        create_profile(
            session,
            boundary_a,
            version=1,
        )

    session.rollback()