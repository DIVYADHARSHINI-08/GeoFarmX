"""
GeoFarmX Location Intelligence Engine tests.
"""

import json
import os

from unittest.mock import Mock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from pydantic import ValidationError

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.v1.auth import get_auth_service

from app.api.v1.locations import (
    router,
    get_location_service,
)

from app.db.session import get_engine

from app.models import FieldBoundary, Role

from app.schemas.auth import (
    UserRegistrationRequest,
    UserRegistrationResponse,
)

from app.schemas.farm import FarmCreate

from app.schemas.field import FieldCreate

from app.schemas.boundary import BoundaryCreate

from app.schemas.location import (
    AdministrativeDataset,
    AdministrativeRegion,
    AdministrativeContext,
    GeographicPoint,
    BoundingBox,
    LocationResponse,
)

from app.services.auth_service import AuthService

from app.services.farm_service import FarmService

from app.services.field_service import FieldService

from app.services.boundary_service import BoundaryService

from app.services.location_service import (
    LocationService,
    LocationNotFoundError,
)

from app.services.administrative_region_service import (
    LocationDatasetError,
)


FIELD_GEOMETRY = {
    "type": "Polygon",
    "coordinates": [
        [
            [80.270, 13.080],
            [80.271, 13.080],
            [80.271, 13.081],
            [80.270, 13.081],
            [80.270, 13.080],
        ]
    ],
}


REGION_GEOMETRY = {
    "type": "Polygon",
    "coordinates": [
        [
            [80.269, 13.079],
            [80.272, 13.079],
            [80.272, 13.082],
            [80.269, 13.082],
            [80.269, 13.079],
        ]
    ],
}


SYNTHETIC_DATASET = {
    "type": "FeatureCollection",
    "metadata": {
        "provider": "GeoFarmX Test Fixture",
        "dataset_name": "Synthetic Administrative Regions",
        "version": "1.0",
        "license": "Synthetic testing data",
        "is_synthetic": True,
    },
    "features": [
        {
            "type": "Feature",
            "properties": {
                "country_code": "ZZ",
                "country": "Synthetic Country",
                "state": "Synthetic State",
                "district": "Synthetic District",
            },
            "geometry": REGION_GEOMETRY,
        }
    ],
}


HEADERS = {
    "Authorization": "Bearer synthetic-test-token"
}


def test_invalid_country_code():

    with pytest.raises(ValidationError):

        AdministrativeRegion(
            country_code="invalid-code",
            country="Synthetic Country",
        )


def test_empty_administrative_dataset():

    with pytest.raises(ValidationError):

        AdministrativeDataset.model_validate(
            {
                **SYNTHETIC_DATASET,
                "features": [],
            }
        )


@pytest.fixture
def farmer():

    return UserRegistrationResponse(
        id=uuid4(),
        full_name="Location Test Farmer",
        email="location-test@example.com",
        role="farmer",
        is_active=True,
    )


@pytest.fixture
def service():

    return Mock(spec=LocationService)


@pytest.fixture
def client(farmer, service):

    auth = Mock(spec=AuthService)

    auth.get_current_user.return_value = farmer

    app = FastAPI()

    app.include_router(
        router,
        prefix="/api/v1",
    )

    app.dependency_overrides[
        get_auth_service
    ] = lambda: auth

    app.dependency_overrides[
        get_location_service
    ] = lambda: service

    with TestClient(app) as test_client:

        yield test_client


def test_location_requires_authentication(client):

    response = client.get(
        f"/api/v1/farms/{uuid4()}/fields/{uuid4()}/location"
    )

    assert response.status_code == 401


def test_location_api(
    client,
    service,
    farmer,
):

    farm_id = uuid4()

    field_id = uuid4()

    service.get_location.return_value = (
        LocationResponse(
            farm_id=farm_id,
            field_id=field_id,
            boundary_id=uuid4(),
            boundary_version=1,
            area_m2=12000,
            centroid=GeographicPoint(
                longitude=80.2705,
                latitude=13.0805,
            ),
            representative_point=GeographicPoint(
                longitude=80.2705,
                latitude=13.0805,
            ),
            bounding_box=BoundingBox(
                west=80.270,
                south=13.080,
                east=80.271,
                north=13.081,
            ),
            administrative_context=AdministrativeContext(
                status="not_configured",
            ),
        )
    )

    response = client.get(
        f"/api/v1/farms/{farm_id}/fields/{field_id}/location",
        headers=HEADERS,
    )

    assert response.status_code == 200

    assert response.json()["srid"] == 4326

    assert (
        response.json()["administrative_context"]["status"]
        == "not_configured"
    )

    service.get_location.assert_called_once_with(
        owner_id=farmer.id,
        farm_id=farm_id,
        field_id=field_id,
        boundary_version=None,
    )


def test_location_not_found(
    client,
    service,
):

    service.get_location.side_effect = (
        LocationNotFoundError(
            "Location not found."
        )
    )

    response = client.get(
        f"/api/v1/farms/{uuid4()}/fields/{uuid4()}/location",
        headers=HEADERS,
    )

    assert response.status_code == 404


def test_invalid_dataset_api(
    client,
    service,
):

    service.get_location.side_effect = (
        LocationDatasetError(
            "Invalid administrative dataset."
        )
    )

    response = client.get(
        f"/api/v1/farms/{uuid4()}/fields/{uuid4()}/location",
        headers=HEADERS,
    )

    assert response.status_code == 503


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Real database integration tests disabled.",
)
def test_real_location_intelligence(tmp_path):

    engine = get_engine()

    assert engine.dialect.name == "postgresql"

    suffix = uuid4().hex

    dataset_path = (
        tmp_path / "admin_regions.geojson"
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

            connection.execute(
                insert(Role)
                .values(
                    code="farmer",
                    name="Farmer",
                )
                .on_conflict_do_nothing(
                    index_elements=[Role.code]
                )
            )

            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
            ) as session:

                auth = AuthService(session)

                owner = auth.register(
                    UserRegistrationRequest(
                        full_name="Location Test Farmer",
                        email=f"location-{suffix}@example.com",
                        password="Synthetic Location Password",
                    )
                )

                farm_service = FarmService(session)

                field_service = FieldService(session)

                boundary_service = BoundaryService(session)

                farm = farm_service.create_farm(
                    owner_id=owner.id,
                    request=FarmCreate(
                        name="Location Test Farm",
                    ),
                )

                field = field_service.create_field(
                    owner_id=owner.id,
                    farm_id=farm.id,
                    request=FieldCreate(
                        name="Location Test Field",
                    ),
                )

                boundary = boundary_service.create_boundary(
                    owner_id=owner.id,
                    farm_id=farm.id,
                    field_id=field.id,
                    request=BoundaryCreate(
                        geometry=FIELD_GEOMETRY,
                    ),
                )

                service = LocationService(
                    session,
                    dataset_path=dataset_path,
                    allow_synthetic=True,
                )

                arguments = {
                    "owner_id": owner.id,
                    "farm_id": farm.id,
                    "field_id": field.id,
                }

                # Verify spatial context without a dataset.

                location = service.get_location(
                    **arguments
                )

                assert location.boundary_id == boundary.id

                assert location.boundary_version == 1

                assert location.bounding_box.west == (
                    pytest.approx(80.270)
                )

                assert location.bounding_box.east == (
                    pytest.approx(80.271)
                )

                assert location.bounding_box.south == (
                    pytest.approx(13.080)
                )

                assert location.bounding_box.north == (
                    pytest.approx(13.081)
                )

                assert (
                    location.administrative_context.status
                    == "not_configured"
                )

                # Verify that the representative point
                # lies inside the agricultural field.

                inside = connection.scalar(
                    text(
                        """
                        SELECT ST_Contains(
                            geometry,
                            ST_SetSRID(
                                ST_MakePoint(:lon, :lat),
                                4326
                            )
                        )
                        FROM field_boundaries
                        WHERE id = :boundary_id
                        """
                    ),
                    {
                        "lon": (
                            location.representative_point.longitude
                        ),
                        "lat": (
                            location.representative_point.latitude
                        ),
                        "boundary_id": boundary.id,
                    },
                )

                assert inside is True

                # Verify a single administrative region.

                dataset_path.write_text(
                    json.dumps(SYNTHETIC_DATASET),
                    encoding="utf-8",
                )

                resolved = service.get_location(
                    **arguments
                )

                assert (
                    resolved.administrative_context.status
                    == "resolved"
                )

                assert (
                    resolved.administrative_context.region.district
                    == "Synthetic District"
                )

                assert (
                    resolved.administrative_context.source.is_synthetic
                    is True
                )

                # Synthetic data must be blocked unless
                # explicitly enabled for testing.

                production_service = LocationService(
                    session,
                    dataset_path=dataset_path,
                )

                with pytest.raises(LocationDatasetError):

                    production_service.get_location(
                        **arguments
                    )

                # Verify ambiguous administrative matches.

                overlapping_feature = {
                    **SYNTHETIC_DATASET["features"][0],
                    "properties": {
                        "country_code": "ZZ",
                        "country": "Synthetic Country",
                        "state": "Synthetic State",
                        "district": "Overlapping District",
                    },
                }

                ambiguous_dataset = {
                    **SYNTHETIC_DATASET,
                    "features": [
                        *SYNTHETIC_DATASET["features"],
                        overlapping_feature,
                    ],
                }

                dataset_path.write_text(
                    json.dumps(ambiguous_dataset),
                    encoding="utf-8",
                )

                ambiguous = service.get_location(
                    **arguments
                )

                assert (
                    ambiguous.administrative_context.status
                    == "ambiguous"
                )

                assert (
                    ambiguous.administrative_context.region
                    is None
                )

                # Verify unauthorized access rejection.

                with pytest.raises(LocationNotFoundError):

                    service.get_location(
                        owner_id=uuid4(),
                        farm_id=farm.id,
                        field_id=field.id,
                    )

                # Verify inactive field restrictions.

                field_service.deactivate_field(
                    owner_id=owner.id,
                    farm_id=farm.id,
                    field_id=field.id,
                )

                with pytest.raises(LocationNotFoundError):

                    service.get_location(
                        **arguments
                    )

        finally:

            if transaction.is_active:

                transaction.rollback()

    with Session(engine) as verification_session:

        stored_boundary = verification_session.scalar(
            select(FieldBoundary.id).where(
                FieldBoundary.id == boundary.id
            )
        )

        assert stored_boundary is None