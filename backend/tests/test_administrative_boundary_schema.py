import os
import pytest

from sqlalchemy import inspect, text

from app.db.session import get_engine

from app.models import (
    AdministrativeBoundary,
    AdministrativeBoundaryDataset,
)


def test_administrative_dataset_model():

    assert (
        AdministrativeBoundaryDataset.__tablename__
        == "administrative_boundary_datasets"
    )


def test_administrative_boundary_model():

    assert (
        AdministrativeBoundary.__tablename__
        == "administrative_boundaries"
    )


def test_administrative_geometry_configuration():

    geometry = (
        AdministrativeBoundary.__table__
        .columns.geometry.type
    )

    assert geometry.geometry_type == "MULTIPOLYGON"

    assert geometry.srid == 4326

    assert geometry.dimension == 2


def test_administrative_spatial_index():

    indexes = {
        index.name: index
        for index in
        AdministrativeBoundary.__table__.indexes
    }

    assert (
        "ix_admin_boundaries_geometry"
        in indexes
    )

    index = indexes[
        "ix_admin_boundaries_geometry"
    ]

    assert (
        index.dialect_options["postgresql"]["using"]
        == "gist"
    )


def test_active_dataset_unique_index():

    indexes = {
        index.name: index
        for index in
        AdministrativeBoundaryDataset.__table__.indexes
    }

    index = indexes[
        "uq_admin_dataset_active_scope"
    ]

    assert index.unique is True

    assert (
        index.dialect_options["postgresql"]["where"]
        is not None
    )


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Real database integration tests disabled.",
)
def test_database_administrative_tables():

    engine = get_engine()

    assert engine.dialect.name == "postgresql"

    with engine.connect() as connection:

        assert connection.scalar(
            text("SELECT current_database()")
        ) == "geofarmx"

        inspector = inspect(connection)

        tables = inspector.get_table_names()

        assert (
            "administrative_boundary_datasets"
            in tables
        )

        assert (
            "administrative_boundaries"
            in tables
        )

        result = connection.execute(
            text(
                """
                SELECT
                    srid,
                    type,
                    coord_dimension
                FROM geometry_columns
                WHERE f_table_schema = 'public'
                  AND f_table_name =
                      'administrative_boundaries'
                  AND f_geometry_column = 'geometry'
                """
            )
        ).mappings().one()

        assert result["srid"] == 4326

        assert result["type"] == "MULTIPOLYGON"

        assert result["coord_dimension"] == 2

        indexes = connection.execute(
            text(
                """
                SELECT indexdef
                FROM pg_indexes
                WHERE schemaname = 'public'
                  AND tablename =
                      'administrative_boundaries'
                """
            )
        ).scalars().all()

        assert any(
            "using gist (geometry)"
            in definition.lower()
            for definition in indexes
        )