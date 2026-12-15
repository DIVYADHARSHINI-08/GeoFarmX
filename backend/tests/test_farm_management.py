"""
GeoFarmX farm management API and database integration tests.
"""

import os

from unittest.mock import Mock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.v1.auth import get_auth_service

from app.api.v1.farms import (
    router,
    get_farm_service,
)

from app.db.session import get_engine

from app.models import Farm, Role

from app.schemas.auth import (
    UserRegistrationRequest,
    UserRegistrationResponse,
)

from app.schemas.farm import (
    FarmCreate,
    FarmUpdate,
    FarmResponse,
)

from app.services.auth_service import AuthService

from app.services.farm_service import (
    FarmService,
    FarmNotFoundError,
)


HEADERS = {
    "Authorization": "Bearer synthetic-test-token"
}


@pytest.fixture
def farmer():

    return UserRegistrationResponse(
        id=uuid4(),
        full_name="Test Farmer",
        email="farm-test@example.com",
        role="farmer",
        is_active=True,
    )


@pytest.fixture
def auth_service(farmer):

    service = Mock(spec=AuthService)

    service.get_current_user.return_value = farmer

    return service


@pytest.fixture
def farm_service():

    return Mock(spec=FarmService)


@pytest.fixture
def farm(farmer):

    return FarmResponse(
        id=uuid4(),
        owner_id=farmer.id,
        name="Synthetic Test Farm",
        description="Automated testing only.",
        is_active=True,
    )


@pytest.fixture
def client(auth_service, farm_service):

    app = FastAPI()

    app.include_router(
        router,
        prefix="/api/v1",
    )

    app.dependency_overrides[
        get_auth_service
    ] = lambda: auth_service

    app.dependency_overrides[
        get_farm_service
    ] = lambda: farm_service

    with TestClient(app) as test_client:

        yield test_client


def test_farm_api_requires_authentication(
    client,
    farm_service,
):

    response = client.get(
        "/api/v1/farms"
    )

    assert response.status_code == 401

    farm_service.list_farms.assert_not_called()


def test_create_farm(
    client,
    farm_service,
    farmer,
    farm,
):

    farm_service.create_farm.return_value = farm

    response = client.post(
        "/api/v1/farms",
        headers=HEADERS,
        json={
            "name": farm.name,
            "description": farm.description,
        },
    )

    assert response.status_code == 201

    assert response.json()["owner_id"] == str(
        farmer.id
    )

    arguments = (
        farm_service.create_farm.call_args.kwargs
    )

    assert arguments["owner_id"] == farmer.id


def test_owner_injection_rejected(
    client,
    farm_service,
):

    response = client.post(
        "/api/v1/farms",
        headers=HEADERS,
        json={
            "name": "Injected Farm",
            "owner_id": str(uuid4()),
        },
    )

    assert response.status_code == 422

    farm_service.create_farm.assert_not_called()


def test_list_farms(
    client,
    farm_service,
    farmer,
    farm,
):

    farm_service.list_farms.return_value = [
        farm
    ]

    response = client.get(
        "/api/v1/farms?limit=10&offset=0",
        headers=HEADERS,
    )

    assert response.status_code == 200

    assert len(response.json()) == 1

    farm_service.list_farms.assert_called_once_with(
        owner_id=farmer.id,
        limit=10,
        offset=0,
    )


def test_get_farm(
    client,
    farm_service,
    farmer,
    farm,
):

    farm_service.get_farm.return_value = farm

    response = client.get(
        f"/api/v1/farms/{farm.id}",
        headers=HEADERS,
    )

    assert response.status_code == 200

    farm_service.get_farm.assert_called_once_with(
        owner_id=farmer.id,
        farm_id=farm.id,
    )


def test_update_farm(
    client,
    farm_service,
    farm,
):

    updated_farm = farm.model_copy(
        update={
            "name": "Updated Farm",
        }
    )

    farm_service.update_farm.return_value = (
        updated_farm
    )

    response = client.patch(
        f"/api/v1/farms/{farm.id}",
        headers=HEADERS,
        json={
            "name": "Updated Farm",
        },
    )

    assert response.status_code == 200

    assert response.json()["name"] == (
        "Updated Farm"
    )


def test_deactivate_farm(
    client,
    farm_service,
    farmer,
    farm,
):

    response = client.delete(
        f"/api/v1/farms/{farm.id}",
        headers=HEADERS,
    )

    assert response.status_code == 204

    assert response.content == b""

    farm_service.deactivate_farm.assert_called_once_with(
        owner_id=farmer.id,
        farm_id=farm.id,
    )


def test_inaccessible_farm_returns_not_found(
    client,
    farm_service,
):

    farm_service.get_farm.side_effect = (
        FarmNotFoundError("Farm not found.")
    )

    response = client.get(
        f"/api/v1/farms/{uuid4()}",
        headers=HEADERS,
    )

    assert response.status_code == 404


def test_administrator_farm_access_rejected(
    client,
    auth_service,
    farm_service,
    farmer,
):

    auth_service.get_current_user.return_value = (
        farmer.model_copy(
            update={
                "role": "admin",
            }
        )
    )

    response = client.get(
        "/api/v1/farms",
        headers=HEADERS,
    )

    assert response.status_code == 403

    farm_service.list_farms.assert_not_called()


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"name": None},
    ],
)
def test_invalid_farm_update(
    client,
    farm_service,
    farm,
    payload,
):

    response = client.patch(
        f"/api/v1/farms/{farm.id}",
        headers=HEADERS,
        json=payload,
    )

    assert response.status_code == 422

    farm_service.update_farm.assert_not_called()


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Real database integration tests disabled.",
)
def test_real_farm_management_lifecycle():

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

                owner_a = auth.register(
                    UserRegistrationRequest(
                        full_name="Test Farmer A",
                        email=f"a-{suffix}@example.com",
                        password="Synthetic Farmer Password A",
                    )
                )

                owner_b = auth.register(
                    UserRegistrationRequest(
                        full_name="Test Farmer B",
                        email=f"b-{suffix}@example.com",
                        password="Synthetic Farmer Password B",
                    )
                )

                service = FarmService(session)

                farm_a = service.create_farm(
                    owner_id=owner_a.id,
                    request=FarmCreate(
                        name="Synthetic Farm A",
                        description="Integration test.",
                    ),
                )

                farm_b = service.create_farm(
                    owner_id=owner_b.id,
                    request=FarmCreate(
                        name="Synthetic Farm B",
                    ),
                )

                assert farm_a.owner_id == owner_a.id

                assert farm_b.owner_id == owner_b.id

                owned_farms = service.list_farms(
                    owner_id=owner_a.id
                )

                assert len(owned_farms) == 1

                assert owned_farms[0].id == farm_a.id

                with pytest.raises(FarmNotFoundError):

                    service.get_farm(
                        owner_id=owner_a.id,
                        farm_id=farm_b.id,
                    )

                with pytest.raises(FarmNotFoundError):

                    service.update_farm(
                        owner_id=owner_a.id,
                        farm_id=farm_b.id,
                        request=FarmUpdate(
                            name="Unauthorized Change"
                        ),
                    )

                with pytest.raises(FarmNotFoundError):

                    service.deactivate_farm(
                        owner_id=owner_a.id,
                        farm_id=farm_b.id,
                    )

                updated = service.update_farm(
                    owner_id=owner_a.id,
                    farm_id=farm_a.id,
                    request=FarmUpdate(
                        description=None
                    ),
                )

                assert updated.name == farm_a.name

                assert updated.description is None

                service.deactivate_farm(
                    owner_id=owner_a.id,
                    farm_id=farm_a.id,
                )

                assert service.list_farms(
                    owner_id=owner_a.id
                ) == []

                inactive_status = connection.scalar(
                    select(Farm.is_active).where(
                        Farm.id == farm_a.id
                    )
                )

                assert inactive_status is False

                other_farm = service.get_farm(
                    owner_id=owner_b.id,
                    farm_id=farm_b.id,
                )

                assert other_farm.is_active is True

        finally:

            if transaction.is_active:

                transaction.rollback()

    with Session(engine) as verification_session:

        stored_farm = verification_session.scalar(
            select(Farm.id).where(
                Farm.id == farm_a.id
            )
        )

        assert stored_farm is None