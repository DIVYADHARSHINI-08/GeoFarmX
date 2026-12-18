from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from pydantic import ValidationError

from app.api.v1 import climate_intelligence as api


BOUNDARY_ID = uuid4()
FARM_ID = uuid4()
FIELD_ID = uuid4()
USER_ID = uuid4()
BATCH_ID = uuid4()

NOW = datetime(
    2025, 2, 1,
    tzinfo=timezone.utc,
)


def valid_request():

    return {
        "start_date": "2025-01-01",
        "end_date": "2025-01-31",
        "timezone": "Asia/Kolkata",
        "provider_coordinate_sharing_confirmed": True,
    }


def make_acquisitions(status="succeeded"):

    records = []

    for model, source in api.MODEL_SOURCES.items():

        records.append(
            SimpleNamespace(
                id=uuid4(),
                source_id=uuid4(),
                field_boundary_id=BOUNDARY_ID,
                source_code_snapshot=source,
                provider_snapshot="Synthetic climate provider",
                dataset_version_snapshot=None,
                license_identifier_snapshot="CC BY 4.0",
                attribution_snapshot="Synthetic test attribution",
                status=status,
                started_at=NOW,
                finished_at=NOW,
                created_at=NOW,
                payload_sha256="a" * 64,
                asset_reference="private/climate.json",
                error_code=None,
                request_parameters={
                    "climate_batch_id": str(BATCH_ID),
                    "model": model,
                    "start_date": "2025-01-01",
                    "end_date": "2025-01-31",
                    "timezone": "Asia/Kolkata",
                    "boundary_version": 1,
                    "geometry_sha256": "c" * 64,
                    "latitude": 10.5,
                    "longitude": 77.5,
                },
            )
        )

    return records


def make_observations(acquisitions):

    observations = []

    for acquisition in acquisitions:

        model = acquisition.request_parameters["model"]

        configuration = api.MODEL_CONFIGURATIONS[
            model
        ]

        for variable, native_unit in (
            configuration["variables"].items()
        ):

            for day_number in range(1, 32):

                day = date(
                    2025,
                    1,
                    day_number,
                ).isoformat()

                valid_from, valid_to = (
                    api.daily_interval(
                        day,
                        "Asia/Kolkata",
                    )
                )

                value = {

                    "temperature_2m_min": 20.0,

                    "temperature_2m_mean": 25.0,

                    "temperature_2m_max": 30.0,

                    "rain_sum": 0.0,

                    "precipitation_sum": 0.0,

                    "shortwave_radiation_sum": 15.0,

                    "wind_speed_10m_max": 10.0,

                }[variable]

                observations.append(
                    SimpleNamespace(
                        id=uuid4(),
                        acquisition_id=acquisition.id,
                        source_id=acquisition.source_id,
                        field_boundary_id=BOUNDARY_ID,
                        variable_code_snapshot=variable,
                        native_unit=native_unit,
                        unit=api.CANONICAL_UNITS[
                            native_unit
                        ],
                        numeric_value=value,
                        data_kind="numeric",
                        value_status="present",
                        evidence_type="reanalysis",
                        spatial_support="grid_cell",
                        temporal_kind="observation",
                        valid_from=valid_from,
                        valid_to=valid_to,
                        processing_metadata={
                            "climate_batch_id": str(BATCH_ID),
                            "model": model,
                            "local_date": day,
                            "timezone": "Asia/Kolkata",
                            "boundary_version": 1,
                            "geometry_sha256": "c" * 64,
                            "asset_sha256": "a" * 64,
                            "original_payload_sha256": "b" * 64,
                            "nominal_resolution_degrees": (
                                configuration[
                                    "resolution_degrees"
                                ]
                            ),
                            "returned_latitude": 10.5,
                        },
                    )
                )

    return observations


def query_result(rows):

    result = MagicMock()

    result.all.return_value = rows

    return result


@pytest.fixture
def context(monkeypatch):

    app = FastAPI()

    app.include_router(
        api.router,
        prefix=(
            "/farms/{farm_id}/fields/{field_id}/location"
        ),
    )

    session = MagicMock()

    session.scalar.return_value = BOUNDARY_ID

    location_service = MagicMock()

    location_service.get_location.return_value = (
        SimpleNamespace(
            boundary_id=BOUNDARY_ID
        )
    )

    monkeypatch.setattr(
        api,
        "LocationService",
        lambda session: location_service,
    )

    app.dependency_overrides[
        api.get_auth_db
    ] = lambda: session

    app.dependency_overrides[
        api.require_farmer
    ] = lambda: SimpleNamespace(
        id=USER_ID
    )

    acquisitions = make_acquisitions()

    observations = make_observations(
        acquisitions
    )

    endpoint = (
        f"/farms/{FARM_ID}/fields/{FIELD_ID}"
        "/location/intelligence/climate/acquisitions"
    )

    with TestClient(app) as client:

        yield SimpleNamespace(
            app=app,
            client=client,
            session=session,
            endpoint=endpoint,
            location_service=location_service,
            acquisitions=acquisitions,
            observations=observations,
        )


def prepare_read(context):

    context.session.scalars.side_effect = [
        query_result(context.acquisitions),
        query_result(context.observations),
    ]


def test_valid_request():

    request = api.ClimateAcquisitionRequest(
        **valid_request()
    )

    assert request.timezone == "Asia/Kolkata"


@pytest.mark.parametrize(
    "consent",
    [False, "true", 1, None],
)
def test_invalid_consent_rejected(consent):

    body = valid_request()

    body[
        "provider_coordinate_sharing_confirmed"
    ] = consent

    with pytest.raises(ValidationError):

        api.ClimateAcquisitionRequest(**body)


def test_invalid_date_range_rejected():

    body = valid_request()

    body["end_date"] = "2027-12-31"

    with pytest.raises(ValidationError):

        api.ClimateAcquisitionRequest(**body)


def test_dates_must_be_iso_format():

    body = valid_request()

    body["start_date"] = "20250101"

    with pytest.raises(ValidationError):

        api.ClimateAcquisitionRequest(**body)


def test_external_coordinates_rejected():

    body = valid_request()

    body["latitude"] = 10.5

    with pytest.raises(ValidationError):

        api.ClimateAcquisitionRequest(**body)


def test_acquisition_history(context):

    context.session.scalars.side_effect = [
        query_result([str(BATCH_ID)]),
        query_result(context.acquisitions),
    ]

    response = context.client.get(
        context.endpoint
    )

    assert response.status_code == 200

    result = response.json()

    assert len(result) == 1

    assert result[0]["batch_id"] == str(
        BATCH_ID
    )

    assert len(result[0]["sources"]) == 2

    assert "asset_reference" not in response.text

    assert "latitude" not in response.text

    context.session.commit.assert_not_called()


def test_empty_acquisition_history(context):

    context.session.scalars.return_value = (
        query_result([])
    )

    response = context.client.get(
        context.endpoint
    )

    assert response.status_code == 200

    assert response.json() == []


def test_daily_climate_observations(context):

    prepare_read(context)

    response = context.client.get(
        context.endpoint
        + f"/{BATCH_ID}/observations"
    )

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "complete"

    assert result["daily_record_count"] == 31

    assert result["observation_count"] == 217

    assert result["valid_observation_count"] == 217

    assert (
        result["daily_records"][0]["values"]["rain_sum"]
        == 0.0
    )

    assert "returned_latitude" not in response.text

    assert "asset_reference" not in response.text

    context.session.commit.assert_not_called()


def test_monthly_climate_summary(context):

    prepare_read(context)

    response = context.client.get(
        context.endpoint
        + f"/{BATCH_ID}/summary"
    )

    assert response.status_code == 200

    result = response.json()

    monthly = result["monthly"][0]

    assert monthly["status"] == "complete"

    assert (
        monthly["metrics"][
            "total_rainfall_mm"
        ]["value"] == 0.0
    )

    assert (
        monthly["metrics"][
            "mean_temperature_c"
        ]["value"] == 25.0
    )

    annual = result["annual"][0]

    assert (
        annual["metrics"][
            "total_rainfall_mm"
        ]["value"] is None
    )


def test_missing_observation_withheld(context):

    observation = next(
        item
        for item in context.observations
        if item.variable_code_snapshot == "rain_sum"
    )

    observation.numeric_value = None

    observation.value_status = "missing"

    prepare_read(context)

    response = context.client.get(
        context.endpoint
        + f"/{BATCH_ID}/summary"
    )

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "partial"

    assert result["missing_observation_count"] == 1

    assert (
        result["monthly"][0]["metrics"][
            "total_rainfall_mm"
        ]["value"] is None
    )


def test_duplicate_observation_rejected(context):

    context.observations[-1] = (
        context.observations[0]
    )

    prepare_read(context)

    response = context.client.get(
        context.endpoint
        + f"/{BATCH_ID}/summary"
    )

    assert response.status_code == 503


def test_invalid_observation_checksum(context):

    context.observations[0].processing_metadata[
        "asset_sha256"
    ] = "d" * 64

    prepare_read(context)

    response = context.client.get(
        context.endpoint
        + f"/{BATCH_ID}/observations"
    )

    assert response.status_code == 503


def test_observation_unit_mismatch(context):

    context.observations[0].unit = "invalid"

    prepare_read(context)

    response = context.client.get(
        context.endpoint
        + f"/{BATCH_ID}/summary"
    )

    assert response.status_code == 503


def test_unknown_batch_rejected(context):

    context.session.scalars.return_value = (
        query_result([])
    )

    response = context.client.get(
        context.endpoint
        + f"/{uuid4()}/summary"
    )

    assert response.status_code == 404


def test_failed_batch_has_no_summary(context):

    for acquisition in context.acquisitions:

        acquisition.status = "failed"

    context.session.scalars.return_value = (
        query_result(context.acquisitions)
    )

    response = context.client.get(
        context.endpoint
        + f"/{BATCH_ID}/summary"
    )

    assert response.status_code == 409


def test_existing_batch_reused(
    context,
    monkeypatch,
):

    service = MagicMock()

    monkeypatch.setattr(
        api,
        "HistoricalClimatePersistenceService",
        service,
    )

    context.session.scalars.return_value = (
        query_result(context.acquisitions)
    )

    response = context.client.post(
        context.endpoint,
        json=valid_request(),
    )

    assert response.status_code == 200

    assert (
        response.json()["batch_id"]
        == str(BATCH_ID)
    )

    service.assert_not_called()

    context.session.rollback.assert_called_once()


def test_successful_new_acquisition(
    context,
    monkeypatch,
):

    service = MagicMock()

    service.acquire.return_value = {
        "batch_id": str(BATCH_ID),
        "status": "complete",
        "acquisitions": {
            item.request_parameters["model"]: item
            for item in context.acquisitions
        },
    }

    monkeypatch.setattr(
        api,
        "HistoricalClimatePersistenceService",
        lambda **kwargs: service,
    )

    context.session.scalars.return_value = (
        query_result([])
    )

    response = context.client.post(
        context.endpoint,
        json=valid_request(),
    )

    assert response.status_code == 201

    service.acquire.assert_called_once()

    assert (
        service.acquire.call_args.kwargs[
            "boundary_id"
        ] == BOUNDARY_ID
    )

    context.session.commit.assert_called_once()


def test_source_governance_rejection(
    context,
    monkeypatch,
):

    service = MagicMock()

    service.acquire.side_effect = (
        api.ClimatePersistenceError(
            "Source is disabled."
        )
    )

    monkeypatch.setattr(
        api,
        "HistoricalClimatePersistenceService",
        lambda **kwargs: service,
    )

    context.session.scalars.return_value = (
        query_result([])
    )

    response = context.client.post(
        context.endpoint,
        json=valid_request(),
    )

    assert response.status_code == 409

    context.session.rollback.assert_called_once()

    context.session.commit.assert_not_called()


def test_unauthenticated_access_rejected(context):

    del context.app.dependency_overrides[
        api.require_farmer
    ]

    response = context.client.get(
        context.endpoint
    )

    assert response.status_code == 401


def test_unauthorized_field_rejected(context):

    context.location_service.get_location.side_effect = (
        api.LocationNotFoundError(
            "Field does not belong to this user."
        )
    )

    response = context.client.get(
        context.endpoint
    )

    assert response.status_code == 404

    context.session.scalars.assert_not_called()


def test_invalid_boundary_version(context):

    response = context.client.get(
        context.endpoint,
        params={"boundary_version": 0},
    )

    assert response.status_code == 422


def test_quality_limitations_preserved(context):

    prepare_read(context)

    response = context.client.get(
        context.endpoint
        + f"/{BATCH_ID}/summary"
    )

    assert response.status_code == 200

    limitations = response.json()["limitations"]

    assert any(
        "not establish a long-term climate normal"
        in item
        for item in limitations
    )
