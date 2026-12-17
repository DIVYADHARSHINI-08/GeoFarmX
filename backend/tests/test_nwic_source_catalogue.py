"""
NWIC administrative data source registration tests.
"""

import os

import pytest

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_engine

from app.models import DataSource, SourceVariable

from app.services.source_registry.catalogue import (
    build_catalogue,
)

from app.services.source_registry.seed import (
    validate_catalogue,
)


SOURCE_CODE = "nwic_india_administrative"

EXPECTED_VARIABLES = {
    "administrative_name",
    "state_code",
    "district_code",
    "source_object_id",
}


def test_nwic_candidate_exists():

    catalogue = build_catalogue()

    matches = [
        source
        for source in catalogue
        if source.source_code == SOURCE_CODE
    ]

    assert len(matches) == 1


def test_nwic_candidate_metadata():

    source = next(
        source
        for source in build_catalogue()
        if source.source_code == SOURCE_CODE
    )

    assert source.category.value == "administrative"
    assert source.access_method.value == "download"

    assert len(source.variables) == 4


def test_nwic_catalogue_mapping():

    catalogue = validate_catalogue()

    assert any(
        source.source_code == SOURCE_CODE
        for source in catalogue
    )


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Real database tests disabled.",
)
def test_nwic_registered_source():

    with Session(get_engine()) as session:

        sources = session.scalars(
            select(DataSource).where(
                DataSource.code == SOURCE_CODE
            )
        ).all()

        assert len(sources) == 1

        source = sources[0]

        assert source.country_code == "IN"

        assert source.coverage_scope == "country"

        assert source.category == "administrative"

        assert source.access_method == "download"

        # A registered source may remain inactive or
        # be enabled following documented verification.

        if source.is_enabled:

            assert source.access_status == "available"

            assert source.license_status == "permitted"

            assert source.license_identifier

            assert source.license_checked_at is not None


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Real database tests disabled.",
)
def test_nwic_registered_variables():

    with Session(get_engine()) as session:

        source = session.scalar(
            select(DataSource).where(
                DataSource.code == SOURCE_CODE
            )
        )

        assert source is not None

        variables = session.scalars(
            select(SourceVariable).where(
                SourceVariable.source_id == source.id
            )
        ).all()

        assert len(variables) == 4

        assert {
            variable.code
            for variable in variables
        } == EXPECTED_VARIABLES

        for variable in variables:

            assert variable.data_kind == "categorical"

            assert (
                variable.evidence_type
                == "administrative_record"
            )