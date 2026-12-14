"""
Live database integration tests for GeoFarmX.

These tests require a running PostgreSQL server,
valid application credentials and PostGIS.

Run explicitly with RUN_DATABASE_TESTS=1.
"""

import os
from uuid import uuid4

import pytest

from sqlalchemy import text

from app.core.config import settings
from app.db.connection import check_database_connection
from app.db.session import session_scope


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Live database integration tests are opt-in.",
)


def test_database_connection() -> None:
    """Verify the actual PostgreSQL connection."""

    result = check_database_connection()

    assert result["status"] == "connected"
    assert result["database_name"] == settings.database_name
    assert result["database_user"] == settings.database_user
    assert result["postgresql_version"]
    assert result["postgis_version"]


def test_database_session_query() -> None:
    """Verify SQL execution through a database session."""

    with session_scope() as session:

        result = session.execute(
            text("SELECT 1")
        ).scalar_one()

        assert result == 1


def test_postgis_spatial_query() -> None:
    """Verify a real PostGIS spatial function."""

    with session_scope() as session:

        result = session.execute(
            text(
                """
                SELECT ST_AsText(
                    ST_SetSRID(
                        ST_MakePoint(80.2707, 13.0827),
                        4326
                    )
                )
                """
            )
        ).scalar_one()

        assert result == "POINT(80.2707 13.0827)"


def test_database_transaction_rollback() -> None:
    """Verify that failed transactions discard changes."""

    table_name = f"geofarmx_test_{uuid4().hex}"

    # This identifier is generated internally from a UUID.
    # It is not accepted from user input.

    with pytest.raises(
        RuntimeError,
        match="Intentional rollback test",
    ):

        with session_scope() as session:

            session.execute(
                text(
                    f"CREATE TABLE public.{table_name} "
                    "(id INTEGER PRIMARY KEY)"
                )
            )

            session.execute(
                text(
                    f"INSERT INTO public.{table_name} "
                    "(id) VALUES (:id)"
                ),
                {"id": 1},
            )

            # Deliberately fail the transaction.
            raise RuntimeError(
                "Intentional rollback test"
            )

    # Verify that transaction rollback removed the table.
    with session_scope() as session:

        result = session.execute(
            text("SELECT to_regclass(:table_name)"),
            {"table_name": f"public.{table_name}"},
        ).scalar_one()

        assert result is None