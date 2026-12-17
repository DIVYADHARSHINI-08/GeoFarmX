from uuid import uuid4

import pytest

from fastapi import FastAPI, HTTPException

from fastapi.testclient import TestClient

from app.api.authorization import require_farmer

from app.api.v1.auth import get_auth_db

from app.api.v1.source_intelligence import (
    router,
    get_authorized_location,
)

from app.schemas.location import LocationResponse

from app.api.v1 import source_intelligence as module


@pytest.fixture
def client(monkeypatch):

    application = FastAPI()

    application.include_router(router)

    application.dependency_overrides[get_auth_db] = (
        lambda: object()
    )

    location = LocationResponse(
        farm_id=uuid4(),
        field_id=uuid4(),
        boundary_id=uuid4(),
        boundary_version=1,
        area_m2=10000,
        centroid={
            "latitude": 8.7,
            "longitude": 77.7,
        },
        representative_point={
            "latitude": 8.7,
            "longitude": 77.7,
        },
        bounding_box={
            "west": 77.69,
            "south": 8.69,
            "east": 77.71,
            "north": 8.71,
        },
        administrative_context={
            "status": "not_configured",
            "reason": "no_eligible_datasets",
        },
    )

    application.dependency_overrides[
        get_authorized_location
    ] = lambda: location

    class EmptyRepository:

        def __init__(self, session):

            self.session = session

        def list_sources_with_variables(self):

            return []

    monkeypatch.setattr(
        module,
        "SourceRegistryRepository",
        EmptyRepository,
    )

    monkeypatch.delenv(
        "GEOFARMX_OPEN_METEO_NONCOMMERCIAL",
        raising=False,
    )

    with TestClient(application) as test_client:

        yield test_client


def test_empty_catalogue(client):

    response = client.get(
        "/intelligence/catalogue"
    )

    assert response.status_code == 200

    assert response.json() == []


def test_discovery_endpoint(client):

    response = client.post(
        "/intelligence/discover",
        json={
            "variable_codes": ["soil_ph"]
        },
    )

    assert response.status_code == 200

    assert response.json()["eligible_sources"] == []

    assert response.json()[
        "unavailable_variable_codes"
    ] == ["soil_ph"]


def test_ranking_endpoint(client):

    response = client.post(
        "/intelligence/rank",
        json={
            "discovery": {
                "variable_codes": ["soil_ph"]
            }
        },
    )

    assert response.status_code == 200

    assert response.json()[
        "variable_rankings"
    ][0]["ranked_sources"] == []


def test_invalid_discovery_request(client):

    response = client.post(
        "/intelligence/discover",
        json={
            "variable_codes": []
        },
    )

    assert response.status_code == 422


def test_invalid_ranking_weights(client):

    response = client.post(
        "/intelligence/rank",
        json={
            "discovery": {
                "variable_codes": ["soil_ph"]
            },
            "ranking": {
                "weights": {
                    "variable_completeness": 90
                }
            }
        },
    )

    assert response.status_code == 422


def test_weather_requires_coordinate_confirmation(client):

    response = client.post(
        "/intelligence/weather/acquisitions",
        json={
            "forecast_days": 1,
        },
    )

    assert response.status_code == 422


def test_weather_acquisition_disabled(client):

    response = client.post(
        "/intelligence/weather/acquisitions",
        json={
            "forecast_days": 1,
            "provider_coordinate_sharing_confirmed": True,
        },
    )

    assert response.status_code == 503


def test_authorization_gate_blocks_discovery(client):

    def denied():

        raise HTTPException(
            status_code=404,
            detail="Field not found.",
        )

    client.app.dependency_overrides[
        get_authorized_location
    ] = denied

    response = client.post(
        "/intelligence/discover",
        json={
            "variable_codes": ["soil_ph"]
        },
    )

    assert response.status_code == 404


def test_authentication_dependency_blocks_request():

    application = FastAPI()

    application.include_router(router)

    def unauthorized():

        raise HTTPException(
            status_code=401,
            detail="Authentication required.",
        )

    application.dependency_overrides[
        require_farmer
    ] = unauthorized

    application.dependency_overrides[
        get_auth_db
    ] = lambda: object()

    with TestClient(application) as client:

        response = client.get(
            "/intelligence/catalogue",
            params={
                "farm_id": str(uuid4()),
                "field_id": str(uuid4()),
            },
        )

        assert response.status_code == 401
