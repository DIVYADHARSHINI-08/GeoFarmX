
"""
GeoFarmX administrative boundary repository tests.
"""

import os

from unittest.mock import Mock
from uuid import uuid4

import pytest

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_engine

from app.repositories.administrative_boundary_repository import (
    AdministrativeBoundaryRepository,
)


def test_repository_disables_synthetic_by_default():

    session = Mock()

    session.execute.return_value \
        .mappings.return_value \
        .all.return_value = []

    repository = AdministrativeBoundaryRepository(
        session
    )

    result = repository.list_eligible_datasets(
        country_code="IN"
    )

    assert result == []

    parameters = session.execute.call_args.args[1]

    assert parameters == {
        "country_code": "IN",
        "allow_synthetic": False,
    }


def test_repository_explicit_synthetic_permission():

    session = Mock()

    session.execute.return_value \
        .mappings.return_value \
        .all.return_value = []

    repository = AdministrativeBoundaryRepository(
        session,
        allow_synthetic=True,
    )

    repository.list_eligible_datasets()

    parameters = session.execute.call_args.args[1]

    assert parameters == {
        "country_code": None,
        "allow_synthetic": True,
    }


def test_repository_passes_boundary_identifier():

    session = Mock()

    session.execute.return_value \
        .mappings.return_value \
        .all.return_value = []

    boundary_id = uuid4()

    repository = AdministrativeBoundaryRepository(
        session
    )

    result = repository.find_spatial_candidates(
        boundary_id,
        country_code="IN",
    )

    assert result == []

    parameters = session.execute.call_args.args[1]

    assert parameters == {
        "boundary_id": boundary_id,
        "country_code": "IN",
        "allow_synthetic": False,
    }


@pytest.fixture
def database_session():

    if os.getenv("RUN_DATABASE_TESTS") != "1":

        pytest.skip(
            "Database integration tests disabled."
        )

    engine = get_engine()

    assert engine.dialect.name == "postgresql"

    assert engine.url.host in (
        "localhost",
        "127.0.0.1",
        "::1",
    )

    with engine.connect() as connection:

        transaction = connection.begin()

        try:

            assert connection.scalar(
                text("SELECT current_database()")
            ) == "geofarmx"

            assert connection.scalar(
                text("SELECT current_user")
            ) == "geofarmx_app"

            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
            ) as session:

                yield session

        finally:

            if transaction.is_active:
                transaction.rollback()


def test_inactive_nwic_datasets_excluded(
    database_session,
):

    # Create the inactive scenario inside an isolated
    # transaction without changing persistent activation.

    database_session.execute(
        text("""
            UPDATE administrative_boundary_datasets

            SET is_active = FALSE

            WHERE country_code = 'IN'
              AND bundle_version = 'nwic_validation_v1'
              AND is_active
        """)
    )

    stored_count = (
        database_session.execute(
            text("""
                SELECT COUNT(*)

                FROM administrative_boundary_datasets

                WHERE country_code = 'IN'

                  AND bundle_version = (
                      'nwic_validation_v1'
                  )

                  AND NOT is_active
            """)
        ).scalar_one()
    )

    assert stored_count == 3

    repository = AdministrativeBoundaryRepository(
        database_session
    )

    eligible = repository.list_eligible_datasets(
        country_code="IN"
    )

    assert all(
        row["source_code"]
        != "nwic_india_administrative"
        for row in eligible
    )


def test_unknown_boundary_returns_no_candidates(
    database_session,
):

    repository = AdministrativeBoundaryRepository(
        database_session
    )

    result = repository.find_spatial_candidates(
        uuid4(),
        country_code="IN",
    )

    assert result == []
