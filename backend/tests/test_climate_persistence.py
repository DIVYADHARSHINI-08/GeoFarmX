import hashlib
import json

from datetime import date, datetime, timezone

from types import SimpleNamespace

from unittest.mock import MagicMock

from urllib.parse import parse_qs, urlparse

from uuid import uuid4

import pytest

from app.models.data_acquisition import DataAcquisition

from app.services.acquisition.asset_store import (
    AcquisitionAssetStore,
)

from app.services.climate.climate_persistence import (
    CANONICAL_UNITS,
    MODEL_SOURCES,
    ClimatePersistenceError,
    HistoricalClimatePersistenceService,
    daily_interval,
)

from app.services.climate.historical_climate_adapter import (
    MODEL_CONFIGURATIONS,
    acquire_historical_climate,
)

from app.services.source_registry.climate_catalogue import (
    HISTORICAL_ENDPOINT,
)


def fake_fetcher(url):

    parameters = parse_qs(

        urlparse(url).query

    )

    model = parameters["models"][0]

    variables = MODEL_CONFIGURATIONS[model]["variables"]

    daily = {

        "time": [

            "2025-07-01",

            "2025-07-02",

        ],

    }

    if model == "era5_land":

        daily.update({

            "temperature_2m_min": [20, 21],

            "temperature_2m_mean": [25, 26],

            "temperature_2m_max": [30, 31],

        })

    else:

        daily.update({

            "rain_sum": [0, 5],

            "precipitation_sum": [0, 5],

            "shortwave_radiation_sum": [15, 20],

            "wind_speed_10m_max": [10, 12],

        })

    return json.dumps({

        "latitude": 10.5,

        "longitude": 77.5,

        "utc_offset_seconds": 19800,

        "daily_units": variables,

        "daily": daily,

    }).encode("utf-8")


def fake_adapter(**kwargs):

    return acquire_historical_climate(

        **kwargs,

        fetcher=fake_fetcher,

    )


def make_service(tmp_path):

    session = MagicMock()

    session.in_transaction.return_value = True

    now = datetime.now(timezone.utc)

    session.scalar.return_value = now

    session.execute.return_value.mappings.return_value.one_or_none.return_value = {

        "latitude": 10.5,

        "longitude": 77.5,

        "geometry_bytes": b"test-geometry",

        "version": 1,

    }

    def assign_id(record):

        if isinstance(record, DataAcquisition):

            record.id = uuid4()

    session.add.side_effect = assign_id

    sources = {}

    variables = {}

    for model, code in MODEL_SOURCES.items():

        configuration = MODEL_CONFIGURATIONS[model]

        resolution = configuration["resolution_degrees"]

        source = SimpleNamespace(

            id=uuid4(),

            code=code,

            provider="ECMWF via Open-Meteo",

            dataset_version=None,

            is_enabled=True,

            access_status="available",

            license_status="permitted",

            license_identifier="CC BY 4.0",

            license_checked_at=now,

            attribution="ECMWF and Open-Meteo",

            category="climate",

            coverage_scope="global",

            access_method="api",

            endpoint_url=HISTORICAL_ENDPOINT,

            temporal_resolution="daily",

            native_spatial_resolution=f"{resolution:g} degree",

        )

        sources[code] = source

        variables[source.id] = [

            SimpleNamespace(

                id=uuid4(),

                code=variable_code,

                is_enabled=True,

                data_kind="numeric",

                evidence_type="reanalysis",

                native_unit=unit,

                canonical_unit=CANONICAL_UNITS[unit],

            )

            for variable_code, unit in (

                configuration["variables"].items()

            )

        ]

    service = HistoricalClimatePersistenceService(

        session,

        AcquisitionAssetStore(tmp_path),

        adapter=fake_adapter,

    )

    service.repository = MagicMock()

    service.repository.get_by_code.side_effect = (

        lambda code, **kwargs: sources.get(code)

    )

    service.repository.list_variables.side_effect = (

        lambda source_id: variables[source_id]

    )

    return service, session, sources, variables


def acquire(service, **overrides):

    arguments = {

        "boundary_id": uuid4(),

        "start_date": date(2025, 7, 1),

        "end_date": date(2025, 7, 2),

        "coordinate_sharing_confirmed": True,

    }

    arguments.update(overrides)

    return service.acquire(**arguments)


def observations_from(session):

    return session.add_all.call_args.args[0]


def test_successful_climate_persistence(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    result = acquire(service)

    assert result["status"] == "complete"

    assert result["observation_count"] == 14

    assert result["valid_observation_count"] == 14

    assert len(result["acquisitions"]) == 2

    assert all(

        item.status == "succeeded"

        for item in result["acquisitions"].values()

    )


def test_shared_acquisition_batch(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    result = acquire(service)

    assert all(

        item.request_parameters["climate_batch_id"]

        == result["batch_id"]

        for item in result["acquisitions"].values()

    )


def test_source_identity_preserved(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    result = acquire(service)

    observations = observations_from(session)

    for observation in observations:

        model = observation.processing_metadata["model"]

        assert observation.source_id == (

            sources[MODEL_SOURCES[model]].id

        )

        assert observation.acquisition_id == (

            result["acquisitions"][model].id

        )


def test_daily_local_time_interval():

    start, end = daily_interval(

        date(2025, 7, 1),

        "Asia/Kolkata",

    )

    assert start.isoformat() == "2025-06-30T18:30:00+00:00"

    assert end.isoformat() == "2025-07-01T18:30:00+00:00"


def test_historical_time_preserved(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    acquire(service)

    for observation in observations_from(session):

        assert observation.valid_from.year == 2025

        assert observation.temporal_kind == "observation"

        assert observation.issued_at is None


def test_original_asset_checksum(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    result = acquire(service)

    for item in result["acquisitions"].values():

        path = tmp_path / item.asset_reference

        raw = path.read_bytes()

        assert hashlib.sha256(raw).hexdigest() == item.payload_sha256

        document = json.loads(raw)

        original = document["data"]["original_payload_json"]

        expected = document["data"]["provenance"]["payload_sha256"]

        assert hashlib.sha256(

            original.encode("utf-8")

        ).hexdigest() == expected


def test_zero_rainfall_preserved(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    acquire(service)

    rainfall = [

        observation

        for observation in observations_from(session)

        if observation.variable_code_snapshot == "rain_sum"

    ]

    assert rainfall[0].numeric_value == 0

    assert rainfall[0].value_status == "present"


def test_source_spatial_resolution_preserved(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    acquire(service)

    for observation in observations_from(session):

        model = observation.processing_metadata["model"]

        expected = MODEL_CONFIGURATIONS[

            model

        ]["resolution_degrees"]

        assert observation.native_spatial_resolution == (

            f"{expected:g} degree"

        )

        assert observation.spatial_support == "grid_cell"

        assert observation.spatial_resolution_m is None


def test_consent_required(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    service.adapter = MagicMock()

    with pytest.raises(ClimatePersistenceError):

        acquire(

            service,

            coordinate_sharing_confirmed=False,

        )

    service.adapter.assert_not_called()

    session.add.assert_not_called()


def test_transaction_required(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    session.in_transaction.return_value = False

    with pytest.raises(ClimatePersistenceError):

        acquire(service)

    session.add.assert_not_called()


def test_disabled_source_rejected(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    sources[MODEL_SOURCES["era5"]].is_enabled = False

    service.adapter = MagicMock()

    with pytest.raises(ClimatePersistenceError):

        acquire(service)

    service.adapter.assert_not_called()

    session.add.assert_not_called()


def test_unapproved_licence_rejected(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    sources[MODEL_SOURCES["era5"]].license_status = "unknown"

    with pytest.raises(ClimatePersistenceError):

        acquire(service)

    session.add.assert_not_called()


def test_incorrect_variable_unit_rejected(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    source = sources[MODEL_SOURCES["era5_land"]]

    variables[source.id][0].native_unit = "K"

    with pytest.raises(ClimatePersistenceError):

        acquire(service)


def test_provider_failure_recorded(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    service.adapter = MagicMock(

        side_effect=RuntimeError("Provider failure")

    )

    result = acquire(service)

    assert result["status"] == "failed"

    assert result["observation_count"] == 0

    assert all(

        item.status == "failed"

        for item in result["acquisitions"].values()

    )

    session.add_all.assert_not_called()


def test_tampered_payload_rejected(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    def tampered(**kwargs):

        result = fake_adapter(**kwargs)

        result["models"]["era5"]["raw_json"] += " "

        return result

    service.adapter = tampered

    result = acquire(service)

    assert result["status"] == "failed"

    session.add_all.assert_not_called()


def test_modified_normalized_values_rejected(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    def tampered(**kwargs):

        result = fake_adapter(**kwargs)

        result["models"]["era5"]["daily"]["rain_sum"][0] = 99

        return result

    service.adapter = tampered

    result = acquire(service)

    assert result["status"] == "failed"

    session.add_all.assert_not_called()


def test_missing_climate_values_preserved(tmp_path):

    service, session, sources, variables = make_service(tmp_path)

    def incomplete_fetcher(url):

        payload = json.loads(fake_fetcher(url))

        if "rain_sum" in payload["daily"]:

            payload["daily"]["rain_sum"][0] = None

        return json.dumps(payload).encode("utf-8")

    def incomplete_adapter(**kwargs):

        return acquire_historical_climate(

            **kwargs,

            fetcher=incomplete_fetcher,

        )

    service.adapter = incomplete_adapter

    result = acquire(service)

    assert result["status"] == "partial"

    assert result["observation_count"] == 14

    assert result["valid_observation_count"] == 13

    assert result["missing_observation_count"] == 1

    missing = [

        observation

        for observation in observations_from(session)

        if observation.value_status == "missing"

    ]

    assert len(missing) == 1

    assert missing[0].numeric_value is None

    assert missing[0].missing_reason

    assert missing[0].quality_status == "poor"
