from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import terrain_intelligence as terrain

from app.services.terrain.copernicus_dem_adapter import (
    TerrainAcquisitionError,
)


ENDPOINT = "/intelligence/terrain/acquisitions"


@pytest.fixture
def api_context():

    app = FastAPI()

    app.include_router(
        terrain.router
    )

    boundary_id = uuid4()

    session = MagicMock()

    app.dependency_overrides[
        terrain.get_authorized_boundary
    ] = lambda: boundary_id

    app.dependency_overrides[
        terrain.get_auth_db
    ] = lambda: session

    with TestClient(app) as client:

        yield client, session, boundary_id


def make_acquisition(boundary_id):

    return SimpleNamespace(
        id=uuid4(),
        field_boundary_id=boundary_id,
        source_id=uuid4(),
        source_code_snapshot="copernicus_dem_glo30",
        provider_snapshot="Copernicus",
        dataset_version_snapshot="AWS GLO-30 COG 2021 release",
        license_identifier_snapshot="COP-DEM-GLO-30-F",
        attribution_snapshot="Test attribution",
        status="succeeded",
        started_at=datetime.now(timezone.utc),
        finished_at=datetime.now(timezone.utc),
        payload_sha256="a" * 64,
        error_code=None,
    )


def test_terrain_history(api_context):

    client, session, boundary_id = api_context

    acquisition = make_acquisition(
        boundary_id
    )

    session.scalars.return_value.all.return_value = [
        acquisition
    ]

    response = client.get(
        ENDPOINT
    )

    assert response.status_code == 200

    assert response.json()[0]["id"] == str(
        acquisition.id
    )

    statement = session.scalars.call_args.args[0]

    parameters = statement.compile().params.values()

    assert boundary_id in parameters

    assert "copernicus_dem_glo30" in parameters


def test_consent_required(api_context):

    client, session, boundary_id = api_context

    response = client.post(
        ENDPOINT,
        json={
            "provider_coordinate_sharing_confirmed": False
        },
    )

    assert response.status_code == 422

    session.commit.assert_not_called()


def test_untrusted_coordinates_rejected(api_context):

    client, session, boundary_id = api_context

    response = client.post(
        ENDPOINT,
        json={
            "provider_coordinate_sharing_confirmed": True,
            "latitude": 10.5,
            "longitude": 77.5,
        },
    )

    assert response.status_code == 422


def test_successful_acquisition_committed(
    api_context,
    monkeypatch,
):

    client, session, boundary_id = api_context

    service = MagicMock()

    service.acquire.return_value = make_acquisition(
        boundary_id
    )

    monkeypatch.setattr(
        terrain,
        "TerrainPersistenceService",
        lambda **kwargs: service,
    )

    response = client.post(
        ENDPOINT,
        json={
            "provider_coordinate_sharing_confirmed": True
        },
    )

    assert response.status_code == 201

    assert response.json()["status"] == "succeeded"

    session.commit.assert_called_once()

    service.acquire.assert_called_once_with(
        boundary_id=boundary_id,
        coordinate_sharing_confirmed=True,
    )


def test_acquisition_error_rolls_back(
    api_context,
    monkeypatch,
):

    client, session, boundary_id = api_context

    service = MagicMock()

    service.acquire.side_effect = (
        TerrainAcquisitionError("Synthetic error")
    )

    monkeypatch.setattr(
        terrain,
        "TerrainPersistenceService",
        lambda **kwargs: service,
    )

    response = client.post(
        ENDPOINT,
        json={
            "provider_coordinate_sharing_confirmed": True
        },
    )

    assert response.status_code == 409

    session.rollback.assert_called_once()

    session.commit.assert_not_called()


def test_unknown_acquisition_rejected(api_context):

    client, session, boundary_id = api_context

    session.scalar.return_value = None

    response = client.get(
        f"{ENDPOINT}/{uuid4()}/observations"
    )

    assert response.status_code == 404

    statement = session.scalar.call_args.args[0]

    parameters = statement.compile().params.values()

    assert boundary_id in parameters

    assert "copernicus_dem_glo30" in parameters


def test_terrain_observation_summary(api_context):

    client, session, boundary_id = api_context

    acquisition = make_acquisition(
        boundary_id
    )

    session.scalar.return_value = acquisition

    observation = SimpleNamespace(
        id=uuid4(),
        variable_code_snapshot="elevation",
        numeric_value=294.5,
        unit="m",
        value_status="present",
        missing_reason=None,
        evidence_type="derived_indicator",
        temporal_kind="static",
        spatial_support="field_aggregate",
        spatial_resolution_m=30,
        valid_pixel_fraction=1.0,
        quality_status="warning",
        quality_flags=["digital_surface_model"],
        uncertainty_note="Test DSM observation",
        processing_version="terrain_metrics_v2",
        processing_metadata={
            "summary": {
                "minimum": 291.4,
                "maximum": 305.6,
                "mean": 294.5,
                "median": 293.9,
                "count": 1225,
            },
            "selected_pixel_count": 1225,
            "vertical_reference": "EGM2008",
            "pixel_selection": "strict_interior_center",
        },
    )

    session.scalars.return_value.all.return_value = [
        observation
    ]

    response = client.get(
        f"{ENDPOINT}/{acquisition.id}/observations"
    )

    assert response.status_code == 200

    result = response.json()[0]

    assert result["numeric_value"] == 294.5

    assert result["summary"]["count"] == 1225

    assert result["vertical_reference"] == "EGM2008"

    statement = session.scalars.call_args.args[0]

    parameters = statement.compile().params.values()

    assert acquisition.id in parameters

    assert acquisition.source_id in parameters

    assert boundary_id in parameters
