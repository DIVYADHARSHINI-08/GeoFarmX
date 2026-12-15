"""
GeoFarmX agricultural field management tests.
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

from app.api.v1.fields import (
    router,
    get_field_service,
)

from app.db.session import get_engine

from app.models import Field, Role

from app.schemas.auth import (
    UserRegistrationRequest,
    UserRegistrationResponse,
)

from app.schemas.farm import FarmCreate

from app.schemas.field import (
    FieldCreate,
    FieldUpdate,
    FieldResponse,
)

from app.services.auth_service import AuthService

from app.services.farm_service import FarmService

from app.services.field_service import (
    FieldService,
    FieldResourceNotFoundError,
)


HEADERS = {
    "Authorization": "Bearer synthetic-test-token"
}


@pytest.fixture
def farmer():

    return UserRegistrationResponse(
        id=uuid4(),
        full_name="Test Farmer",
        email="field-test@example.com",
        role="farmer",
        is_active=True,
    )


@pytest.fixture
def field():

    return FieldResponse(
        id=uuid4(),
        farm_id=uuid4(),
        name="Synthetic Field",
        description="Integration testing only.",
        is_active=True,
    )


@pytest.fixture
def auth_service(farmer):

    service = Mock(spec=AuthService)

    service.get_current_user.return_value = farmer

    return service


@pytest.fixture
def field_service():

    return Mock(spec=FieldService)


@pytest.fixture
def client(auth_service, field_service):

    app = FastAPI()

    app.include_router(
        router,
        prefix="/api/v1",
    )

    app.dependency_overrides[
        get_auth_service
    ] = lambda: auth_service

    app.dependency_overrides[
        get_field_service
    ] = lambda: field_service

    with TestClient(app) as test_client:

        yield test_client


def test_field_api_requires_authentication(
    client,
    field,
):

    response = client.get(
        f"/api/v1/farms/{field.farm_id}/fields"
    )

    assert response.status_code == 401


def test_create_field(
    client,
    field_service,
    farmer,
    field,
):

    field_service.create_field.return_value = field

    response = client.post(
        f"/api/v1/farms/{field.farm_id}/fields",
        headers=HEADERS,
        json={
            "name": field.name,
            "description": field.description,
        },
    )

    assert response.status_code == 201

    arguments = (
        field_service.create_field.call_args.kwargs
    )

    assert arguments["owner_id"] == farmer.id

    assert arguments["farm_id"] == field.farm_id


def test_farm_id_injection_rejected(
    client,
    field_service,
    field,
):

    response = client.post(
        f"/api/v1/farms/{field.farm_id}/fields",
        headers=HEADERS,
        json={
            "name": "Injected Field",
            "farm_id": str(uuid4()),
        },
    )

    assert response.status_code == 422

    field_service.create_field.assert_not_called()


def test_list_fields(
    client,
    field_service,
    field,
):

    field_service.list_fields.return_value = [
        field
    ]

    response = client.get(
        f"/api/v1/farms/{field.farm_id}/fields",
        headers=HEADERS,
    )

    assert response.status_code == 200

    assert len(response.json()) == 1


def test_get_field(
    client,
    field_service,
    farmer,
    field,
):

    field_service.get_field.return_value = field

    response = client.get(
        f"/api/v1/farms/{field.farm_id}/fields/{field.id}",
        headers=HEADERS,
    )

    assert response.status_code == 200

    field_service.get_field.assert_called_once_with(
        owner_id=farmer.id,
        farm_id=field.farm_id,
        field_id=field.id,
    )


def test_update_field(
    client,
    field_service,
    field,
):

    field_service.update_field.return_value = (
        field.model_copy(
            update={
                "name": "Updated Field",
            }
        )
    )

    response = client.patch(
        f"/api/v1/farms/{field.farm_id}/fields/{field.id}",
        headers=HEADERS,
        json={
            "name": "Updated Field",
        },
    )

    assert response.status_code == 200

    assert response.json()["name"] == "Updated Field"


def test_deactivate_field(
    client,
    field_service,
    farmer,
    field,
):

    response = client.delete(
        f"/api/v1/farms/{field.farm_id}/fields/{field.id}",
        headers=HEADERS,
    )

    assert response.status_code == 204

    assert response.content == b""

    field_service.deactivate_field.assert_called_once_with(
        owner_id=farmer.id,
        farm_id=field.farm_id,
        field_id=field.id,
    )


def test_inaccessible_field(
    client,
    field_service,
    field,
):

    field_service.get_field.side_effect = (
        FieldResourceNotFoundError(
            "Farm or field not found."
        )
    )

    response = client.get(
        f"/api/v1/farms/{field.farm_id}/fields/{uuid4()}",
        headers=HEADERS,
    )

    assert response.status_code == 404


def test_invalid_field_update(
    client,
    field_service,
    field,
):

    response = client.patch(
        f"/api/v1/farms/{field.farm_id}/fields/{field.id}",
        headers=HEADERS,
        json={
            "name": None,
        },
    )

    assert response.status_code == 422

    field_service.update_field.assert_not_called()


def test_administrator_access_rejected(
    client,
    auth_service,
    field_service,
    farmer,
    field,
):

    auth_service.get_current_user.return_value = (
        farmer.model_copy(
            update={
                "role": "admin",
            }
        )
    )

    response = client.get(
        f"/api/v1/farms/{field.farm_id}/fields",
        headers=HEADERS,
    )

    assert response.status_code == 403

    field_service.list_fields.assert_not_called()


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Real database integration tests disabled.",
)
def test_real_field_management_lifecycle():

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
                        full_name="Field Test Farmer A",
                        email=f"field-a-{suffix}@example.com",
                        password="Synthetic Farmer Password A",
                    )
                )

                owner_b = auth.register(
                    UserRegistrationRequest(
                        full_name="Field Test Farmer B",
                        email=f"field-b-{suffix}@example.com",
                        password="Synthetic Farmer Password B",
                    )
                )

                farm_service = FarmService(session)

                field_service = FieldService(session)

                farm_a = farm_service.create_farm(
                    owner_id=owner_a.id,
                    request=FarmCreate(
                        name="Synthetic Farm A",
                    ),
                )

                second_farm_a = farm_service.create_farm(
                    owner_id=owner_a.id,
                    request=FarmCreate(
                        name="Synthetic Second Farm A",
                    ),
                )

                farm_b = farm_service.create_farm(
                    owner_id=owner_b.id,
                    request=FarmCreate(
                        name="Synthetic Farm B",
                    ),
                )

                field_a = field_service.create_field(
                    owner_id=owner_a.id,
                    farm_id=farm_a.id,
                    request=FieldCreate(
                        name="Synthetic Field A",
                        description="Integration test.",
                    ),
                )

                field_b = field_service.create_field(
                    owner_id=owner_b.id,
                    farm_id=farm_b.id,
                    request=FieldCreate(
                        name="Synthetic Field B",
                    ),
                )

                assert field_a.farm_id == farm_a.id

                fields = field_service.list_fields(
                    owner_id=owner_a.id,
                    farm_id=farm_a.id,
                )

                assert len(fields) == 1

                assert fields[0].id == field_a.id

                # Reject creation in another user's farm.

                with pytest.raises(
                    FieldResourceNotFoundError
                ):

                    field_service.create_field(
                        owner_id=owner_a.id,
                        farm_id=farm_b.id,
                        request=FieldCreate(
                            name="Unauthorized Field",
                        ),
                    )

                # Reject access to another user's field.

                with pytest.raises(
                    FieldResourceNotFoundError
                ):

                    field_service.get_field(
                        owner_id=owner_a.id,
                        farm_id=farm_b.id,
                        field_id=field_b.id,
                    )

                # Reject a field under an incorrect farm,
                # even if both farms belong to the same user.

                with pytest.raises(
                    FieldResourceNotFoundError
                ):

                    field_service.get_field(
                        owner_id=owner_a.id,
                        farm_id=second_farm_a.id,
                        field_id=field_a.id,
                    )

                # Reject cross-owner updates.

                with pytest.raises(
                    FieldResourceNotFoundError
                ):

                    field_service.update_field(
                        owner_id=owner_a.id,
                        farm_id=farm_b.id,
                        field_id=field_b.id,
                        request=FieldUpdate(
                            name="Unauthorized Change",
                        ),
                    )

                # Reject cross-owner deactivation.

                with pytest.raises(
                    FieldResourceNotFoundError
                ):

                    field_service.deactivate_field(
                        owner_id=owner_a.id,
                        farm_id=farm_b.id,
                        field_id=field_b.id,
                    )

                updated = field_service.update_field(
                    owner_id=owner_a.id,
                    farm_id=farm_a.id,
                    field_id=field_a.id,
                    request=FieldUpdate(
                        name="Updated Field A",
                    ),
                )

                assert updated.name == "Updated Field A"

                assert (
                    updated.description
                    == field_a.description
                )

                field_service.deactivate_field(
                    owner_id=owner_a.id,
                    farm_id=farm_a.id,
                    field_id=field_a.id,
                )

                assert field_service.list_fields(
                    owner_id=owner_a.id,
                    farm_id=farm_a.id,
                ) == []

                inactive_status = connection.scalar(
                    select(Field.is_active).where(
                        Field.id == field_a.id
                    )
                )

                assert inactive_status is False

                # Deactivate the parent farm.

                farm_service.deactivate_farm(
                    owner_id=owner_b.id,
                    farm_id=farm_b.id,
                )

                # Its previously active field must now
                # be inaccessible through the field API.

                with pytest.raises(
                    FieldResourceNotFoundError
                ):

                    field_service.get_field(
                        owner_id=owner_b.id,
                        farm_id=farm_b.id,
                        field_id=field_b.id,
                    )

                with pytest.raises(
                    FieldResourceNotFoundError
                ):

                    field_service.create_field(
                        owner_id=owner_b.id,
                        farm_id=farm_b.id,
                        request=FieldCreate(
                            name="Inactive Parent Test",
                        ),
                    )

                # The field record remains preserved.

                preserved_field_id = connection.scalar(
                    select(Field.id).where(
                        Field.id == field_b.id
                    )
                )

                assert preserved_field_id == field_b.id

        finally:

            if transaction.is_active:

                transaction.rollback()

    with Session(engine) as verification_session:

        stored_field = verification_session.scalar(
            select(Field.id).where(
                Field.id == field_a.id
            )
        )

        assert stored_field is None