"""Satellite Intelligence API tests."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from pydantic import ValidationError

from app.api.v1 import satellite_intelligence as api


NOW = datetime(
    2025, 2, 21, 5, 26,
    tzinfo=timezone.utc,
)

BOUNDARY_ID = uuid4()

FARM_ID = uuid4()

FIELD_ID = uuid4()


def make_acquisition(status="succeeded"):

    return SimpleNamespace(
        id=uuid4(),
        source_id=uuid4(),
        field_boundary_id=BOUNDARY_ID,
        source_code_snapshot="sentinel2_l2a",
        provider_snapshot="Synthetic test provider",
        dataset_version_snapshot="sentinel-2-c1-l2a",
        license_identifier_snapshot="Test licence",
        attribution_snapshot=(
            "Contains modified Copernicus "
            "Sentinel data [Year]"
        ),
        status=status,
        request_parameters={
            "start_date": "2025-02-21",
            "end_date": "2025-02-22",
        },
        started_at=NOW,
        finished_at=NOW,
        payload_sha256="a" * 64,
        error_code=None,
    )


def make_observation(publishable=True):

    return SimpleNamespace(
        id=uuid4(),
        variable_code_snapshot="ndvi",
        numeric_value=0.8,
        unit="1",
        value_status=(
            "present" if publishable else "missing"
        ),
        missing_reason=(
            None
            if publishable
            else "Insufficient coverage"
        ),
        evidence_type="derived_indicator",
        temporal_kind="observation",
        spatial_support="field_aggregate",
        spatial_resolution_m=10.0,
        valid_from=NOW,
        valid_to=NOW,
        valid_pixel_fraction=(
            1.0 if publishable else 0.1
        ),
        quality_status=(
            "warning" if publishable else "poor"
        ),
        quality_flags=["satellite_derived_indicator"],
        uncertainty_note="Synthetic test fixture",
        processing_version="ndvi_processing_v1",
        processing_metadata={
            "publishable": publishable,
            "scene_id": "synthetic_scene",
            "collection": "sentinel-2-c1-l2a",
            "summary": {
                "minimum": 0.8,
                "maximum": 0.8,
                "mean": 0.8,
                "median": 0.8,
                "standard_deviation": 0.0,
                "p10": 0.8,
                "p90": 0.8,
            },
            "ndvi_asset": {
                "asset_reference": "internal.npy",
            },
            "search_truncated": True,
        },
    )


@pytest.fixture
def api_client():

    app = FastAPI()

    session = MagicMock()

    app.include_router(
        api.router,
        prefix=(
            "/farms/{farm_id}/fields/{field_id}/location"
        ),
    )

    app.dependency_overrides[
        api.get_auth_db
    ] = lambda: session

    app.dependency_overrides[
        api.get_authorized_boundary
    ] = lambda: BOUNDARY_ID

    base_url = (
        f"/farms/{FARM_ID}/fields/{FIELD_ID}"
        "/location/intelligence/satellite"
    )

    with TestClient(app) as client:

        yield client, session, base_url


def valid_request():

    return {
        "start_date": "2025-02-21",
        "end_date": "2025-02-22",
        "provider_coordinate_sharing_confirmed": True,
    }


def test_valid_request():

    request = api.SatelliteAcquisitionRequest(
        **valid_request()
    )

    assert request.start_date == "2025-02-21"


def test_consent_required():

    request = valid_request()

    del request[
        "provider_coordinate_sharing_confirmed"
    ]

    with pytest.raises(ValidationError):

        api.SatelliteAcquisitionRequest(
            **request
        )


@pytest.mark.parametrize(
    "consent",
    [False, 1, "true"],
)
def test_invalid_consent_rejected(consent):

    request = valid_request()

    request[
        "provider_coordinate_sharing_confirmed"
    ] = consent

    with pytest.raises(ValidationError):

        api.SatelliteAcquisitionRequest(
            **request
        )


def test_invalid_date_range():

    request = valid_request()

    request["end_date"] = "2025-01-01"

    with pytest.raises(ValidationError):

        api.SatelliteAcquisitionRequest(
            **request
        )


def test_untrusted_coordinates_rejected():

    request = valid_request()

    request["latitude"] = 10.5

    request["longitude"] = 77.5

    with pytest.raises(ValidationError):

        api.SatelliteAcquisitionRequest(
            **request
        )


def test_acquisition_history(api_client):

    client, session, base_url = api_client

    acquisition = make_acquisition()

    session.scalars.return_value.all.return_value = [
        acquisition
    ]

    response = client.get(
        f"{base_url}/acquisitions"
    )

    assert response.status_code == 200

    assert response.json()[0]["id"] == str(
        acquisition.id
    )

    parameters = session.scalars.call_args.args[
        0
    ].compile().params

    assert BOUNDARY_ID in parameters.values()

    assert "sentinel2_l2a" in parameters.values()


def test_successful_acquisition(
    api_client,
    monkeypatch,
):

    client, session, base_url = api_client

    service = MagicMock()

    service.acquire.return_value = make_acquisition()

    monkeypatch.setattr(
        api,
        "SatellitePersistenceService",
        lambda **kwargs: service,
    )

    response = client.post(
        f"{base_url}/acquisitions",
        json=valid_request(),
    )

    assert response.status_code == 201

    assert response.json()["status"] == "succeeded"

    session.commit.assert_called_once()

    assert service.acquire.call_args.kwargs[
        "boundary_id"
    ] == BOUNDARY_ID


def test_acquisition_error_rollback(
    api_client,
    monkeypatch,
):

    client, session, base_url = api_client

    service = MagicMock()

    service.acquire.side_effect = (
        api.SatellitePersistenceError(
            "Disabled source"
        )
    )

    monkeypatch.setattr(
        api,
        "SatellitePersistenceService",
        lambda **kwargs: service,
    )

    response = client.post(
        f"{base_url}/acquisitions",
        json=valid_request(),
    )

    assert response.status_code == 409

    session.rollback.assert_called_once()

    session.commit.assert_not_called()


def test_observation_endpoint(api_client):

    client, session, base_url = api_client

    acquisition = make_acquisition()

    session.scalar.return_value = acquisition

    session.scalars.return_value.all.return_value = [
        make_observation()
    ]

    response = client.get(
        f"{base_url}/acquisitions/"
        f"{acquisition.id}/observations"
    )

    assert response.status_code == 200

    data = response.json()[0]

    assert data["numeric_value"] == 0.8

    assert data["summary"]["mean"] == 0.8

    assert data["publishable"] is True

    assert data["ndvi_map_available"] is True

    assert data["search_truncated"] is True

    assert data["attribution"].endswith("2025")

    assert "ndvi_asset" not in data

    assert "processing_metadata" not in data


def test_unknown_acquisition_rejected(api_client):

    client, session, base_url = api_client

    session.scalar.return_value = None

    acquisition_id = uuid4()

    response = client.get(
        f"{base_url}/acquisitions/"
        f"{acquisition_id}/observations"
    )

    assert response.status_code == 404

    parameters = session.scalar.call_args.args[
        0
    ].compile().params

    assert BOUNDARY_ID in parameters.values()

    assert acquisition_id in parameters.values()

    assert "sentinel2_l2a" in parameters.values()


def test_nonpublishable_ndvi_withheld():

    observation = make_observation(
        publishable=False
    )

    acquisition = make_acquisition(
        status="no_data"
    )

    response = api.serialize_observation(
        observation,
        acquisition,
    )

    assert response.numeric_value is None

    assert response.summary is None

    assert response.publishable is False

    assert response.ndvi_map_available is False


def test_historical_time_preserved():

    response = api.serialize_observation(
        make_observation(),
        make_acquisition(),
    )

    assert response.acquisition_time == NOW

    assert response.valid_from.year == 2025


def test_field_boundary_authorization(monkeypatch):

    owner_id = uuid4()

    service = MagicMock()

    service.get_location.return_value = SimpleNamespace(
        boundary_id=BOUNDARY_ID
    )

    monkeypatch.setattr(
        api,
        "LocationService",
        lambda session: service,
    )

    result = api.get_authorized_boundary(
        farm_id=FARM_ID,
        field_id=FIELD_ID,
        boundary_version=1,
        current_user=SimpleNamespace(
            id=owner_id
        ),
        session=MagicMock(),
    )

    assert result == BOUNDARY_ID

    service.get_location.assert_called_once_with(
        owner_id=owner_id,
        farm_id=FARM_ID,
        field_id=FIELD_ID,
        boundary_version=1,
    )


def test_unauthorized_field_rejected(monkeypatch):

    service = MagicMock()

    service.get_location.side_effect = (
        api.LocationNotFoundError(
            "Field not available to current user"
        )
    )

    monkeypatch.setattr(
        api,
        "LocationService",
        lambda session: service,
    )

    with pytest.raises(
        api.HTTPException
    ) as exc:

        api.get_authorized_boundary(
            farm_id=FARM_ID,
            field_id=FIELD_ID,
            boundary_version=1,
            current_user=SimpleNamespace(
                id=uuid4()
            ),
            session=MagicMock(),
        )

    assert exc.value.status_code == 404


def test_failed_acquisition_withholds_ndvi():

    response = api.serialize_observation(
        make_observation(),
        make_acquisition(
            status="failed"
        ),
    )

    assert response.numeric_value is None

    assert response.summary is None

    assert response.ndvi_map_available is False
