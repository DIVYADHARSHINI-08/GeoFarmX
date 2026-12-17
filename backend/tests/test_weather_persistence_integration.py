import os

from datetime import datetime, timezone
from unittest.mock import Mock
from uuid import uuid4

import pytest

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.db.session import get_engine

from app.models.data_acquisition import DataAcquisition

from app.models.environmental_observation import (
    EnvironmentalObservation,
)

from app.repositories.source_registry_repository import (
    SourceRegistryRepository,
)

from app.services.acquisition.asset_store import (
    AcquisitionAssetStore,
)

from app.services.acquisition.open_meteo import (
    OpenMeteoAdapter,
    WeatherForecastBatch,
    WeatherObservation,
    WeatherAcquisitionError,
)

from app.services.acquisition.weather_persistence import (
    WeatherPersistenceService,
)


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Database tests disabled.",
)


def test_weather_persistence_and_rollback(tmp_path):

    engine = get_engine()

    acquisition_id = None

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

                source = repository.get_by_code(
                    "open_meteo_forecast",
                    for_update=True,
                )

                assert source is not None
                original_enabled = source.is_enabled

                source.access_status = "available"
                source.license_status = "permitted"

                source.license_checked_at = datetime.now(
                    timezone.utc
                )

                source.is_enabled = True

                session.flush()

                boundary_id = session.scalar(
                    text(
                        "SELECT id FROM field_boundaries "
                        "WHERE NOT ST_IsEmpty(geometry) "
                        "AND ST_IsValid(geometry) "
                        "AND ST_SRID(geometry) = 4326 "
                        "LIMIT 1"
                    )
                )

                assert boundary_id is not None, (
                    "Register a valid development field boundary first."
                )

                adapter = Mock(spec=OpenMeteoAdapter)

                adapter.noncommercial_access_confirmed = True

                def controlled_response(request):

                    return WeatherForecastBatch(
                        requested_latitude=request.latitude,
                        requested_longitude=request.longitude,
                        provider_latitude=request.latitude,
                        provider_longitude=request.longitude,
                        acquired_at=datetime.now(timezone.utc),
                        forecast_days=request.forecast_days,
                        observations=[
                            WeatherObservation(
                                variable_code="temperature_2m",
                                value=25.0,
                                native_unit="\u00b0C",
                                valid_at=datetime(
                                    2026, 1, 1,
                                    tzinfo=timezone.utc,
                                ),
                                missing=False,
                            )
                        ],
                    )

                adapter.fetch.side_effect = controlled_response

                service = WeatherPersistenceService(
                    session=session,
                    adapter=adapter,
                    asset_store=AcquisitionAssetStore(tmp_path),
                )

                acquisition = service.acquire(
                    boundary_id=boundary_id,
                    variables=["temperature_2m"],
                )

                acquisition_id = acquisition.id

                assert acquisition.status == "succeeded"
                assert acquisition.asset_reference
                assert len(acquisition.payload_sha256) == 64

                observation = session.scalar(
                    select(EnvironmentalObservation).where(
                        EnvironmentalObservation.acquisition_id
                        == acquisition.id
                    )
                )

                assert observation.numeric_value == 25.0
                assert observation.unit == "degC"
                assert observation.issued_at is None

                assert (
                    observation.processing_metadata[
                        "forecast_issue_time_status"
                    ]
                    == "not_provided"
                )

                with pytest.raises(IntegrityError):

                    with session.begin_nested():

                        observation.processing_metadata = {}

                        session.flush()

                assert observation.issued_at is None

        finally:

            transaction.rollback()

    with Session(engine) as session:

        count = session.scalar(
            select(func.count(DataAcquisition.id)).where(
                DataAcquisition.id == acquisition_id
            )
        )

        assert count == 0

        source = SourceRegistryRepository(
            session
        ).get_by_code("open_meteo_forecast")

        assert source.is_enabled == original_enabled


def test_disabled_weather_source_rejected(tmp_path):

    engine = get_engine()

    with Session(engine) as session:

        source = SourceRegistryRepository(session).get_by_code(
            "open_meteo_forecast",
            for_update=True,
        )
        assert source is not None
        source.is_enabled = False
        session.flush()

        adapter = Mock(spec=OpenMeteoAdapter)

        adapter.noncommercial_access_confirmed = True

        service = WeatherPersistenceService(
            session=session,
            adapter=adapter,
            asset_store=AcquisitionAssetStore(tmp_path),
        )

        with pytest.raises(
            WeatherAcquisitionError,
            match="not eligible",
        ):

            service.acquire(
                boundary_id=uuid4(),
            )

        adapter.fetch.assert_not_called()
