"""
GeoFarmX agricultural ORM model tests.

Validates crop, growing season and cultivation
records using an isolated relational test database.
"""

from datetime import date

import pytest

from sqlalchemy import create_engine, event
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, configure_mappers
from sqlalchemy.schema import CreateTable

from app.db.base import Base

from app.models import (
    Role,
    User,
    Farm,
    Field,
    Crop,
    GrowingSeason,
    CultivationRecord,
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

    # Only ordinary relational tables are created.
    # PostGIS-dependent FieldBoundary is excluded.

    tables = [
        Role.__table__,
        User.__table__,
        Farm.__table__,
        Field.__table__,
        Crop.__table__,
        GrowingSeason.__table__,
        CultivationRecord.__table__,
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


def create_agricultural_context(db_session):
    """Creates synthetic agricultural test records."""

    role = Role(
        code="farmer",
        name="Farmer",
    )

    user = User(
        full_name="Test Farmer",
        email="farmer@example.com",
        password_hash="TEST_ONLY_HASH",
        role=role,
    )

    farm = Farm(
        owner=user,
        name="Test Farm",
    )

    field = Field(
        farm=farm,
        name="Field A",
    )

    crop = Crop(
        code="rice",
        common_name="Rice",
        scientific_name="Oryza sativa",
        category="Cereal",
    )

    season = GrowingSeason(
        field=field,
        name="Test Growing Season",
        start_date=date(2025, 7, 1),
        end_date=date(2025, 11, 30),
    )

    db_session.add_all(
        [role, user, farm, field, crop, season]
    )

    db_session.flush()

    return field, crop, season


def test_agricultural_metadata_and_ddl():
    """Verifies model registration and SQL compilation."""

    configure_mappers()

    expected_tables = {
        "crops",
        "growing_seasons",
        "cultivation_records",
    }

    assert expected_tables.issubset(
        Base.metadata.tables.keys()
    )

    ddl = str(
        CreateTable(
            CultivationRecord.__table__
        ).compile(
            dialect=postgresql.dialect()
        )
    ).upper()

    assert "UUID" in ddl
    assert "DATE" in ddl
    assert "FOREIGN KEY" in ddl
    assert "CHECK" in ddl


def test_cultivation_relationships(db_session):
    """Verifies valid crop cultivation records."""

    field, crop, season = create_agricultural_context(
        db_session
    )

    record = CultivationRecord(
        season=season,
        crop=crop,
        variety="Synthetic Test Variety",
        status="active",
        planted_on=date(2025, 7, 15),
        expected_harvest_on=date(2025, 11, 15),
        irrigation_method="surface",
        growth_stage="vegetative",
        growth_stage_observed_on=date(2025, 8, 15),
    )

    db_session.add(record)
    db_session.flush()

    assert record.id is not None
    assert record.crop.code == "rice"
    assert record.season.field.id == field.id

    assert record in season.cultivation_records
    assert record in crop.cultivation_records

    assert record.status == "active"
    assert record.harvested_on is None


def test_invalid_season_date_range(db_session):
    """Rejects a season ending before it starts."""

    field, crop, season = create_agricultural_context(
        db_session
    )

    invalid_season = GrowingSeason(
        field=field,
        name="Invalid Season",
        start_date=date(2025, 11, 1),
        end_date=date(2025, 7, 1),
    )

    db_session.add(invalid_season)

    with pytest.raises(IntegrityError):
        db_session.flush()

    db_session.rollback()


def test_duplicate_crop_code_rejected(db_session):
    """Ensures crop codes are unique."""

    create_agricultural_context(db_session)

    duplicate = Crop(
        code="rice",
        common_name="Duplicate Rice",
    )

    db_session.add(duplicate)

    with pytest.raises(IntegrityError):
        db_session.flush()

    db_session.rollback()


@pytest.mark.parametrize(
    "invalid_attributes",
    [
        {
            "status": "active",
            "planted_on": None,
        },
        {
            "status": "harvested",
            "planted_on": date(2025, 8, 1),
            "harvested_on": date(2025, 7, 1),
        },
        {
            "irrigation_method": "invalid_method",
        },
        {
            "growth_stage": "vegetative",
            "growth_stage_observed_on": None,
        },
    ],
    ids=[
        "active_without_planting",
        "harvest_before_planting",
        "invalid_irrigation",
        "incomplete_growth_observation",
    ],
)
def test_invalid_cultivation_record(
    db_session,
    invalid_attributes,
):
    """Verifies agricultural integrity constraints."""

    field, crop, season = create_agricultural_context(
        db_session
    )

    attributes = {
        "season": season,
        "crop": crop,
        "status": "active",
        "planted_on": date(2025, 7, 15),
        "irrigation_method": "surface",
    }

    attributes.update(invalid_attributes)

    record = CultivationRecord(
        **attributes
    )

    db_session.add(record)

    with pytest.raises(IntegrityError):
        db_session.flush()

    db_session.rollback()


def test_season_deletion_restricted(db_session):
    """Protects seasons containing cultivation history."""

    field, crop, season = create_agricultural_context(
        db_session
    )

    record = CultivationRecord(
        season=season,
        crop=crop,
        status="planned",
    )

    db_session.add(record)
    db_session.flush()

    assert record.irrigation_method == "unknown"

    db_session.delete(season)

    with pytest.raises(IntegrityError):
        db_session.flush()

    db_session.rollback()