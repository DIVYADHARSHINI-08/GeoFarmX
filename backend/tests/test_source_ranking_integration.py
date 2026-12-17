"""
GeoFarmX PostgreSQL dataset ranking integration tests.

Connects the real registry, Source Discovery Engine
and Dataset Ranking Engine.

Synthetic comparison sources are transaction-local.
"""

import os

from datetime import datetime, timezone
from uuid import uuid4

import pytest

from sqlalchemy import func, select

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

from app.schemas.source_ranking import (
    SourceRankingRequest,
)

from app.services.source_registry.discovery_service import (
    SourceDiscoveryService,
)

from app.services.source_registry.ranking_service import (
    SourceRankingService,
)


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Real database integration tests disabled.",
)


def make_location():

    return LocationResponse(
        farm_id=uuid4(),
        field_id=uuid4(),
        boundary_id=uuid4(),
        boundary_version=1,
        area_m2=10000,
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


def test_real_catalogue_ranking():

    engine = get_engine()

    with Session(engine) as session:

        repository = SourceRegistryRepository(
            session
        )

        discovery = SourceDiscoveryService(
            repository
        ).discover(
            location=make_location(),
            request=SourceDiscoveryRequest(
                variable_codes=[
                    "temperature_2m",
                    "soil_ph",
                    "administrative_name",
                ],
            ),
        )

        ranking = SourceRankingService().rank(
            discovery=discovery,
            request=SourceRankingRequest(),
        )

        eligible_ids = {
            source.source_id
            for source in discovery.eligible_sources
        }

        for group in ranking.variable_rankings:

            for source in group.ranked_sources:

                assert source.source_id in eligible_ids

                assert (
                    source.source_code
                    != "nwic_india_administrative"
                )

        assert not (
            ranking.provider_availability_confirmed
        )


def test_transactional_real_database_ranking():

    engine = get_engine()

    suffix = uuid4().hex

    variable_code = f"qa_rank_var_{suffix}"

    fine_code = f"qa_rank_fine_{suffix}"

    coarse_code = f"qa_rank_coarse_{suffix}"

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

                for code, resolution in [
                    (fine_code, 100),
                    (coarse_code, 1000),
                ]:

                    source = repository.add_source(
                        {
                            "code": code,
                            "provider": "Synthetic Ranking Test",
                            "dataset_name": "Test Ranking Dataset",
                            "category": "weather",
                            "coverage_scope": "global",
                            "spatial_resolution_m": resolution,
                            "temporal_resolution": "hourly",
                            "access_method": "api",
                            "access_status": "available",
                            "license_status": "permitted",
                            "license_identifier": "TEST-ONLY",
                            "license_checked_at": datetime.now(
                                timezone.utc
                            ),
                            "priority": 10,
                            "is_enabled": True,
                        }
                    )

                    repository.add_variables(
                        source.id,
                        [
                            {
                                "code": variable_code,
                                "display_name": "Test temperature",
                                "data_kind": "numeric",
                                "evidence_type": "model_prediction",
                                "native_unit": "degC",
                                "canonical_unit": "degC",
                                "is_enabled": True,
                            }
                        ],
                    )

                discovery = SourceDiscoveryService(
                    repository
                ).discover(
                    location=make_location(),
                    request=SourceDiscoveryRequest(
                        variable_codes=[
                            variable_code,
                        ],
                    ),
                )

                ranking = SourceRankingService().rank(
                    discovery=discovery,
                    request=SourceRankingRequest(
                        requirements={
                            "preferred_spatial_resolution_m": 100,
                            "preferred_temporal_resolution_hours": 1,
                        },
                    ),
                )

                candidates = (
                    ranking.variable_rankings[0]
                    .ranked_sources
                )

                assert len(candidates) == 2

                assert candidates[0].source_code == fine_code

                assert candidates[1].source_code == coarse_code

                assert (
                    candidates[0].score_lower_bound
                    > candidates[1].score_lower_bound
                )

        finally:

            transaction.rollback()

    with Session(engine) as session:

        remaining = session.scalar(
            select(
                func.count(DataSource.id)
            ).where(
                DataSource.code.in_(
                    [fine_code, coarse_code]
                )
            )
        )

        assert remaining == 0