"""
GeoFarmX database dependency tests.

These tests verify that the required database and
geospatial libraries are installed and usable.

No live database connection is required.
"""

from importlib.metadata import version

import pytest

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from geoalchemy2 import Geometry
from alembic import command


@pytest.mark.parametrize(
    "package_name",
    [
        "SQLAlchemy",
        "psycopg",
        "psycopg-binary",
        "GeoAlchemy2",
        "alembic",
    ],
)
def test_database_package_is_installed(
    package_name: str,
) -> None:
    """Verify that each required package is installed."""

    installed_version = version(package_name)

    assert installed_version


def test_postgresql_driver_configuration() -> None:
    """Verify SQLAlchemy can load the Psycopg 3 driver."""

    database_url = URL.create(
        drivername="postgresql+psycopg",
        username="geofarmx_app",
        host="localhost",
        port=5432,
        database="geofarmx",
    )

    engine = create_engine(database_url)

    try:
        assert engine.dialect.name == "postgresql"
        assert engine.dialect.driver == "psycopg"

    finally:
        engine.dispose()


def test_spatial_geometry_configuration() -> None:
    """Verify GeoAlchemy2 polygon configuration."""

    geometry = Geometry(
        geometry_type="POLYGON",
        srid=4326,
        spatial_index=True,
    )

    assert geometry.geometry_type == "POLYGON"
    assert geometry.srid == 4326
    assert geometry.spatial_index is True


def test_alembic_migration_commands() -> None:
    """Verify Alembic migration commands are available."""

    assert callable(command.upgrade)
    assert callable(command.downgrade)
    assert callable(command.revision)