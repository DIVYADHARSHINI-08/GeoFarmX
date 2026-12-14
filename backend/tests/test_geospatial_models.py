"""
GeoFarmX geospatial ORM model tests.

Verifies relational mapping, spatial data types,
constraints, spatial indexes and SQL generation.

Optional live PostGIS tests validate actual
geometry processing without creating tables.
"""

import os

import pytest

from geoalchemy2 import Geometry

from sqlalchemy import text
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateIndex, CreateTable

from app.db.base import Base
from app.db.session import get_engine
from app.models import Farm, Field, FieldBoundary, User


def test_geospatial_model_metadata():
    """Verifies registration of spatial entities."""

    expected_tables = {
        "farms",
        "fields",
        "field_boundaries",
    }

    assert expected_tables.issubset(
        Base.metadata.tables.keys()
    )


def test_geospatial_relationships():
    """Verifies bidirectional entity relationships."""

    configure_mappers()

    assert "farms" in User.__mapper__.relationships

    assert "owner" in Farm.__mapper__.relationships
    assert "fields" in Farm.__mapper__.relationships

    assert "farm" in Field.__mapper__.relationships
    assert "boundaries" in Field.__mapper__.relationships

    assert "field" in (
        FieldBoundary.__mapper__.relationships
    )


def test_field_boundary_geometry_configuration():
    """Verifies MultiPolygon and CRS configuration."""

    column = FieldBoundary.__table__.c.geometry

    assert isinstance(column.type, Geometry)

    assert column.type.geometry_type == "MULTIPOLYGON"
    assert column.type.srid == 4326
    assert column.type.dimension == 2

    assert column.nullable is False


def test_field_boundary_constraints():
    """Verifies required boundary constraints."""

    table = FieldBoundary.__table__

    names = {
        constraint.name
        for constraint in table.constraints
    }

    expected_constraints = {
        "uq_field_boundaries_field_id_version",
        "ck_field_boundaries_positive_version",
        "ck_field_boundaries_valid_geometry",
        "ck_field_boundaries_non_empty_geometry",
        "ck_field_boundaries_positive_area",
        "ck_field_boundaries_valid_source",
    }

    assert expected_constraints.issubset(names)


def test_postgresql_spatial_ddl():
    """Verifies PostgreSQL and PostGIS SQL generation."""

    ddl = str(
        CreateTable(
            FieldBoundary.__table__
        ).compile(
            dialect=postgresql.dialect()
        )
    ).upper()

    assert "GEOMETRY(MULTIPOLYGON,4326)" in ddl
    assert "ST_ISVALID(GEOMETRY)" in ddl
    assert "ST_ISEMPTY(GEOMETRY)" in ddl
    assert "ST_AREA" in ddl
    assert "GENERATED ALWAYS AS" in ddl
    assert "STORED" in ddl


def test_spatial_gist_index():
    """Verifies spatial index configuration."""

    table = FieldBoundary.__table__

    index = next(
        index
        for index in table.indexes
        if index.name == (
            "ix_field_boundaries_geometry"
        )
    )

    assert (
        index.dialect_options["postgresql"]["using"]
        == "gist"
    )

    ddl = str(
        CreateIndex(index).compile(
            dialect=postgresql.dialect()
        )
    ).upper()

    assert "USING GIST" in ddl
    assert "(GEOMETRY)" in ddl


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Live PostGIS integration tests disabled",
)
def test_live_postgis_geometry_processing():
    """
    Validates actual PostGIS geometry calculations
    using a synthetic agricultural boundary.
    """

    wkt = (
        "MULTIPOLYGON((("
        "80.270 13.080,"
        "80.271 13.080,"
        "80.271 13.081,"
        "80.270 13.081,"
        "80.270 13.080"
        ")))"
    )

    query = text(
        """
        WITH boundary AS (
            SELECT ST_GeomFromText(
                :wkt,
                4326
            ) AS geom
        )
        SELECT
            ST_IsValid(geom) AS is_valid,
            ST_IsEmpty(geom) AS is_empty,
            ST_SRID(geom) AS srid,
            ST_GeometryType(geom) AS geometry_type,
            ST_Area(
                CAST(geom AS geography)
            ) AS area_m2
        FROM boundary
        """
    )

    engine = get_engine()

    with engine.connect() as connection:

        result = connection.execute(
            query,
            {"wkt": wkt},
        ).mappings().one()

        assert result["is_valid"] is True
        assert result["is_empty"] is False
        assert result["srid"] == 4326

        assert (
            result["geometry_type"]
            == "ST_MultiPolygon"
        )

        assert 11000 < result["area_m2"] < 13000