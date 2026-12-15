"""
GeoFarmX boundary validation and integration tests.
"""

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

from app.api.v1.boundaries import (
    router,
    get_boundary_service,
)

from app.db.session import get_engine

from app.models import FieldBoundary, Role

from app.schemas.auth import (
    UserRegistrationRequest,
    UserRegistrationResponse,
)

from app.schemas.farm import FarmCreate

from app.schemas.field import FieldCreate

from app.schemas.boundary import (
    BoundaryCreate,
    BoundaryResponse,
    GeographicCentroid,
)

from app.services.auth_service import AuthService

from app.services.farm_service import FarmService

from app.services.field_service import FieldService

from app.services.boundary_service import (
    BoundaryService,
    BoundaryNotFoundError,
)

from app.services.geometry_service import (
    InvalidBoundaryError,
)


RING = [
    [80.270, 13.080],
    [80.271, 13.080],
    [80.271, 13.081],
    [80.270, 13.081],
    [80.270, 13.080],
]


SECOND_RING = [
    [80.272, 13.080],
    [80.273, 13.080],
    [80.273, 13.081],
    [80.272, 13.081],
    [80.272, 13.080],
]


VALID_BOUNDARY = {
    "geometry": {
        "type": "Polygon",
        "coordinates": [RING],
    },
    "source": "drawn",
}


SELF_INTERSECTING = {
    "geometry": {
        "type": "Polygon",
        "coordinates": [
            [
                [80.270, 13.080],
                [80.271, 13.081],
                [80.270, 13.081],
                [80.271, 13.080],
                [80.270, 13.080],
            ]
        ],
    }
}


HEADERS = {
    "Authorization": "Bearer synthetic-test-token"
}


def test_valid_polygon_schema():

    request = BoundaryCreate.model_validate(
        VALID_BOUNDARY
    )

    assert request.geometry.type == "Polygon"


def test_valid_multipolygon_schema():

    request = BoundaryCreate.model_validate(
        {
            "geometry": {
                "type": "MultiPolygon",
                "coordinates": [
                    [RING],
                    [SECOND_RING],
                ],
            }
        }
    )

    assert request.geometry.type == "MultiPolygon"


@pytest.mark.parametrize(
    "geometry",
    [
        {
            "type": "Polygon",
            "coordinates": [
                RING[:-1]
            ],
        },
        {
            "type": "Polygon",
            "coordinates": [
                [
                    [181, 13],
                    [182, 13],
                    [182, 14],
                    [181, 13],
                ]
            ],
        },
        {
            "type": "Polygon",
            "coordinates": [
                [
                    [80, 13, 10],
                    [81, 13, 10],
                    [81, 14, 10],
                    [80, 13, 10],
                ]
            ],
        },
        {
            "type": "Point",
            "coordinates": [
                80.27,
                13.08,
            ],
        },
        {
            "type": "Polygon",
            "coordinates": [
                [
                    [179, 10],
                    [-179, 10],
                    [-179, 11],
                    [179, 11],
                    [179, 10],
                ]
            ],
        },
    ],
)
def test_invalid_geometry_schema(geometry):

    with pytest.raises(ValidationError):

        BoundaryCreate.model_validate(
            {
                "geometry": geometry,
            }
        )


def test_invalid_boundary_source():

    with pytest.raises(ValidationError):

        BoundaryCreate.model_validate(
            {
                **VALID_BOUNDARY,
                "source": "unknown",
            }
        )


@pytest.fixture
def farmer():

    return UserRegistrationResponse(
        id=uuid4(),
        full_name="Boundary Test Farmer",
        email="boundary-test@example.com",
        role="farmer",
        is_active=True,
    )


@pytest.fixture
def service():

    return Mock(spec=BoundaryService)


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
        get_boundary_service
    ] = lambda: service

    with TestClient(app) as test_client:

        yield test_client


def test_boundary_requires_authentication(client):

    response = client.get(
        f"/api/v1/farms/{uuid4()}/fields/{uuid4()}/boundaries"
    )

    assert response.status_code == 401


def test_create_boundary_api(
    client,
    service,
    farmer,
):

    farm_id = uuid4()

    field_id = uuid4()

    service.create_boundary.return_value = (
        BoundaryResponse(
            id=uuid4(),
            field_id=field_id,
            version=1,
            source="drawn",
            notes=None,
            area_m2=12000,
            area_hectares=1.2,
            area_acres=12000 / 4046.8564224,
            geometry={
                "type": "MultiPolygon",
                "coordinates": [[RING]],
            },
            centroid=GeographicCentroid(
                longitude=80.2705,
                latitude=13.0805,
            ),
            srid=4326,
        )
    )

    response = client.post(
        f"/api/v1/farms/{farm_id}/fields/{field_id}/boundaries",
        headers=HEADERS,
        json=VALID_BOUNDARY,
    )

    assert response.status_code == 201

    assert response.json()["version"] == 1

    arguments = (
        service.create_boundary.call_args.kwargs
    )

    assert arguments["owner_id"] == farmer.id

    assert arguments["field_id"] == field_id


def test_invalid_boundary_api(
    client,
    service,
):

    service.create_boundary.side_effect = (
        InvalidBoundaryError(
            "Invalid polygon."
        )
    )

    response = client.post(
        f"/api/v1/farms/{uuid4()}/fields/{uuid4()}/boundaries",
        headers=HEADERS,
        json=SELF_INTERSECTING,
    )

    assert response.status_code == 422


def test_boundary_not_found(
    client,
    service,
):

    service.get_latest_boundary.side_effect = (
        BoundaryNotFoundError(
            "Boundary not found."
        )
    )

    response = client.get(
        f"/api/v1/farms/{uuid4()}/fields/{uuid4()}/boundaries/latest",
        headers=HEADERS,
    )

    assert response.status_code == 404


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Real database integration tests disabled.",
)
def test_real_boundary_lifecycle():

    engine = get_engine()

    assert engine.dialect.name == "postgresql"

    suffix = uuid4().hex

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
                        full_name="Boundary Test Farmer",
                        email=f"boundary-{suffix}@example.com",
                        password="Synthetic Boundary Password",
                    )
                )

                farm_service = FarmService(session)

                field_service = FieldService(session)

                boundary_service = BoundaryService(session)

                farm = farm_service.create_farm(
                    owner_id=owner.id,
                    request=FarmCreate(
                        name="Boundary Test Farm",
                    ),
                )

                field = field_service.create_field(
                    owner_id=owner.id,
                    farm_id=farm.id,
                    request=FieldCreate(
                        name="Boundary Test Field",
                    ),
                )

                first = boundary_service.create_boundary(
                    owner_id=owner.id,
                    farm_id=farm.id,
                    field_id=field.id,
                    request=BoundaryCreate.model_validate(
                        VALID_BOUNDARY
                    ),
                )

                assert first.version == 1

                assert first.srid == 4326

                assert (
                    first.geometry["type"]
                    == "MultiPolygon"
                )

                assert 11000 < first.area_m2 < 13000

                assert first.area_hectares == pytest.approx(
                    first.area_m2 / 10000
                )

                assert first.area_acres == pytest.approx(
                    first.area_m2 / 4046.8564224
                )

                assert (
                    first.centroid.longitude
                    == pytest.approx(
                        80.2705,
                        abs=0.0001,
                    )
                )

                assert (
                    first.centroid.latitude
                    == pytest.approx(
                        13.0805,
                        abs=0.0001,
                    )
                )

                with pytest.raises(InvalidBoundaryError):

                    boundary_service.create_boundary(
                        owner_id=owner.id,
                        farm_id=farm.id,
                        field_id=field.id,
                        request=BoundaryCreate.model_validate(
                            SELF_INTERSECTING
                        ),
                    )

                second = boundary_service.create_boundary(
                    owner_id=owner.id,
                    farm_id=farm.id,
                    field_id=field.id,
                    request=BoundaryCreate.model_validate(
                        {
                            "geometry": {
                                "type": "MultiPolygon",
                                "coordinates": [
                                    [RING],
                                    [SECOND_RING],
                                ],
                            }
                        }
                    ),
                )

                assert second.version == 2

                assert second.area_m2 > first.area_m2

                latest = boundary_service.get_latest_boundary(
                    owner_id=owner.id,
                    farm_id=farm.id,
                    field_id=field.id,
                )

                assert latest.id == second.id

                history = (
                    boundary_service.list_boundary_versions(
                        owner_id=owner.id,
                        farm_id=farm.id,
                        field_id=field.id,
                    )
                )

                assert [
                    boundary.version
                    for boundary in history
                ] == [2, 1]

                original = (
                    boundary_service.get_boundary_version(
                        owner_id=owner.id,
                        farm_id=farm.id,
                        field_id=field.id,
                        version=1,
                    )
                )

                assert original.id == first.id

                with pytest.raises(BoundaryNotFoundError):

                    boundary_service.get_latest_boundary(
                        owner_id=uuid4(),
                        farm_id=farm.id,
                        field_id=field.id,
                    )

                field_service.deactivate_field(
                    owner_id=owner.id,
                    farm_id=farm.id,
                    field_id=field.id,
                )

                with pytest.raises(BoundaryNotFoundError):

                    boundary_service.get_latest_boundary(
                        owner_id=owner.id,
                        farm_id=farm.id,
                        field_id=field.id,
                    )

                preserved_id = connection.scalar(
                    select(
                        FieldBoundary.id
                    ).where(
                        FieldBoundary.id == first.id
                    )
                )

                assert preserved_id == first.id

        finally:

            if transaction.is_active:

                transaction.rollback()

    with Session(engine) as verification_session:

        stored_boundary = verification_session.scalar(
            select(FieldBoundary.id).where(
                FieldBoundary.id == first.id
            )
        )

        assert stored_boundary is None