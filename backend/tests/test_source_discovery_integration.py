"""
GeoFarmX PostgreSQL Source Discovery integration tests.

Uses the real Source Registry database.

Synthetic test sources are created inside
isolated transactions and are never persisted.
"""

import os

from datetime import datetime, timezone
from uuid import uuid4

import pytest

from sqlalchemy import func, select, text

from sqlalchemy.orm import Session

from app.db.session import get_engine

from app.models.data_source import DataSource

from app.repositories.source_registry_repository import (
    SourceRegistryRepository,
)

from app.schemas.location import LocationResponse

from app.schemas.source_discovery import (
    SourceDiscoveryRequest,
)

from app.services.source_registry.discovery_service import (
    SourceDiscoveryService,
)


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Real database integration tests disabled.",
)


def make_test_location():
    """
    Controlled location response for registry
    integration testing.

    Does not represent an actual registered field.
    """

    return LocationResponse(
        farm_id=uuid4(),
        field_id=uuid4(),
        boundary_id=uuid4(),
        boundary_version=1,
        srid=4326,
        area_m2=10000.0,
        centroid={
            "longitude": 77.7,
            "latitude": 8.7,
        },
        representative_point={
            "longitude": 77.7,
            "latitude": 8.7,
        },
        bounding_box={
            "west": 77.699,
            "south": 8.699,
            "east": 77.701,
            "north": 8.701,
        },
        administrative_context={
            "status": "not_configured",
            "reason": "no_eligible_datasets",
        },
    )


def create_test_source(
    repository,
    *,
    code,
    variable_code,
    enabled=True,
    variable_enabled=True,
    coverage_scope="global",
    country_code=None,
):
    """
    Create a controlled source using the
    actual repository and database models.
    """

    source = repository.add_source(
        {
            "code": code,
            "provider": "Synthetic Integration Test",
            "dataset_name": "Synthetic Discovery Dataset",
            "dataset_version": "test-v1",
            "category": "weather",
            "coverage_scope": coverage_scope,
            "country_code": country_code,
            "access_method": "api",
            "access_status": "available",
            "license_status": "permitted",
            "license_identifier": "TEST-ONLY",
            "license_checked_at": datetime.now(
                timezone.utc
            ),
            "last_verified_at": datetime.now(
                timezone.utc
            ),
            "priority": 10,
            "is_enabled": enabled,
            "quality_notes": (
                "Synthetic transaction-only test data."
            ),
        }
    )

    repository.add_variables(
        source.id,
        [
            {
                "code": variable_code,
                "display_name": "Synthetic test variable",
                "provider_variable_name": variable_code,
                "native_unit": "degC",
                "canonical_unit": "degC",
                "data_kind": "numeric",
                "evidence_type": "model_prediction",
                "is_enabled": variable_enabled,
            }
        ],
    )

    return source


def test_real_registry_connection():

    engine = get_engine()

    with engine.connect() as connection:

        assert engine.dialect.name == "postgresql"

        assert connection.scalar(
            text("SELECT current_database()")
        ) == "geofarmx"

        assert connection.scalar(
            text("SELECT current_user")
        ) == "geofarmx_app"


def test_real_registry_repository():

    engine = get_engine()

    with Session(engine) as session:

        repository = SourceRegistryRepository(
            session
        )

        sources = (
            repository.list_sources_with_variables()
        )

        expected_count = session.scalar(
            select(
                func.count(DataSource.id)
            )
        )

        assert len(sources) == expected_count

        assert len(sources) == len(
            {
                source.id
                for source in sources
            }
        )

        for source in sources:

            assert all(
                variable.source_id == source.id
                for variable in source.variables
            )


def test_disabled_nwic_source_remains_excluded():

    engine = get_engine()

    with Session(engine) as session:

        repository = SourceRegistryRepository(
            session
        )

        source = repository.get_by_code(
            "nwic_india_administrative"
        )

        assert source is not None

        # Simulate a disabled source within this
        # uncommitted session only.

        source.is_enabled = False

        session.flush()

        assert source.is_enabled is False

        variables = repository.list_variables(
            source.id
        )

        assert len(variables) > 0

        service = SourceDiscoveryService(
            repository
        )

        response = service.discover(
            location=make_test_location(),
            request=SourceDiscoveryRequest(
                variable_codes=[
                    variables[0].code,
                ],
            ),
        )

        excluded = [
            result
            for result in response.excluded_sources
            if result.source_code
            == "nwic_india_administrative"
        ]

        assert len(excluded) == 1

        assert "source_disabled" in (
            excluded[0].exclusion_reasons
        )

        assert all(
            result.source_code
            != "nwic_india_administrative"
            for result in response.eligible_sources
        )

        # Restore the real source state.

        session.rollback()


def test_transactional_discovery_and_isolation():

    engine = get_engine()

    suffix = uuid4().hex

    eligible_code = (
        f"qa_discovery_global_{suffix}"
    )

    disabled_code = (
        f"qa_discovery_disabled_{suffix}"
    )

    disabled_variable_code = (
        f"qa_discovery_variable_{suffix}"
    )

    country_code = (
        f"qa_discovery_country_{suffix}"
    )

    temperature_code = (
        f"qa_temperature_{suffix}"
    )

    missing_code = (
        f"qa_missing_{suffix}"
    )

    created_codes = [
        eligible_code,
        disabled_code,
        disabled_variable_code,
        country_code,
    ]

    with engine.connect() as connection:

        transaction = connection.begin()

        try:

            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
            ) as session:

                repository = SourceRegistryRepository(
                    session
                )

                create_test_source(
                    repository,
                    code=eligible_code,
                    variable_code=temperature_code,
                )

                create_test_source(
                    repository,
                    code=disabled_code,
                    variable_code=temperature_code,
                    enabled=False,
                )

                create_test_source(
                    repository,
                    code=disabled_variable_code,
                    variable_code=temperature_code,
                    variable_enabled=False,
                )

                create_test_source(
                    repository,
                    code=country_code,
                    variable_code=temperature_code,
                    coverage_scope="country",
                    country_code="IN",
                )

                service = SourceDiscoveryService(
                    repository
                )

                response = service.discover(
                    location=make_test_location(),
                    request=SourceDiscoveryRequest(
                        variable_codes=[
                            temperature_code,
                            missing_code,
                        ],
                    ),
                )

                eligible = {
                    item.source_code: item
                    for item in response.eligible_sources
                }

                excluded = {
                    item.source_code: item
                    for item in response.excluded_sources
                }

                assert eligible_code in eligible

                assert disabled_code in excluded

                assert (
                    "source_disabled"
                    in excluded[
                        disabled_code
                    ].exclusion_reasons
                )

                assert disabled_variable_code in excluded

                assert (
                    "no_matching_variables"
                    in excluded[
                        disabled_variable_code
                    ].exclusion_reasons
                )

                assert country_code in excluded

                assert (
                    "coverage_unverified"
                    in excluded[
                        country_code
                    ].exclusion_reasons
                )

                assert temperature_code in (
                    response.available_variable_codes
                )

                assert missing_code in (
                    response.unavailable_variable_codes
                )

                assert not (
                    response.provider_availability_confirmed
                )

        finally:

            transaction.rollback()

    # Verify isolation using a separate
    # database connection after rollback.

    with Session(engine) as session:

        remaining_count = session.scalar(
            select(
                func.count(DataSource.id)
            ).where(
                DataSource.code.in_(created_codes)
            )
        )

        assert remaining_count == 0


def test_unknown_variables_remain_unavailable():

    unknown_code = (
        f"qa_unknown_{uuid4().hex}"
    )

    engine = get_engine()

    with Session(engine) as session:

        service = SourceDiscoveryService(
            SourceRegistryRepository(
                session
            )
        )

        response = service.discover(
            location=make_test_location(),
            request=SourceDiscoveryRequest(
                variable_codes=[
                    unknown_code,
                ],
            ),
        )

        assert response.eligible_sources == []

        assert response.available_variable_codes == []

        assert response.unavailable_variable_codes == [
            unknown_code
        ]