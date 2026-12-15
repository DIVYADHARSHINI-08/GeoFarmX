"""
GeoFarmX role-based authorization tests.
"""

import os

from unittest.mock import Mock

from uuid import uuid4

import pytest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.authorization import (
    get_authenticated_user,
    require_admin,
    require_farmer,
    require_roles,
)

from app.api.v1.admin import (
    router,
    get_role_service,
)

from app.api.v1.auth import get_auth_service

from app.core.auth_config import AuthSettings

from app.db.session import get_engine

from app.models import Role, User

from app.schemas.auth import (
    UserRegistrationResponse,
    UserRegistrationRequest,
    UserLoginRequest,
)

from app.services.auth_service import (
    AuthService,
    InvalidSessionError,
)

from app.services.role_service import RoleService


@pytest.fixture
def auth_service():

    return Mock(spec=AuthService)


@pytest.fixture
def role_service():

    return Mock(spec=RoleService)


@pytest.fixture
def client(auth_service, role_service):

    app = FastAPI()

    app.include_router(
        router,
        prefix="/api/v1",
    )

    app.dependency_overrides[
        get_auth_service
    ] = lambda: auth_service

    app.dependency_overrides[
        get_role_service
    ] = lambda: role_service

    with TestClient(app) as test_client:

        yield test_client


def create_public_user(
    role: str,
    is_active: bool = True,
):

    return UserRegistrationResponse(
        id=uuid4(),
        full_name="Synthetic Test User",
        email="authorization@example.com",
        role=role,
        is_active=is_active,
    )


AUTH_HEADERS = {
    "Authorization": "Bearer synthetic-test-token"
}


def test_admin_endpoint_without_token(
    client,
    role_service,
):

    response = client.get(
        "/api/v1/admin/roles"
    )

    assert response.status_code == 401

    role_service.list_roles.assert_not_called()


def test_invalid_session_rejected(
    client,
    auth_service,
    role_service,
):

    auth_service.get_current_user.side_effect = (
        InvalidSessionError(
            "Invalid session."
        )
    )

    response = client.get(
        "/api/v1/admin/roles",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 401

    role_service.list_roles.assert_not_called()


def test_inactive_user_rejected(
    client,
    auth_service,
    role_service,
):

    auth_service.get_current_user.return_value = (
        create_public_user(
            "admin",
            is_active=False,
        )
    )

    response = client.get(
        "/api/v1/admin/roles",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 401

    role_service.list_roles.assert_not_called()


def test_farmer_admin_access_rejected(
    client,
    auth_service,
    role_service,
):

    auth_service.get_current_user.return_value = (
        create_public_user("farmer")
    )

    response = client.get(
        "/api/v1/admin/roles",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 403

    role_service.list_roles.assert_not_called()


def test_unknown_role_rejected(
    client,
    auth_service,
    role_service,
):

    auth_service.get_current_user.return_value = (
        create_public_user("unknown")
    )

    response = client.get(
        "/api/v1/admin/roles",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 403

    role_service.list_roles.assert_not_called()


def test_administrator_access_success(
    client,
    auth_service,
    role_service,
):

    auth_service.get_current_user.return_value = (
        create_public_user("admin")
    )

    role_service.list_roles.return_value = [
        Role(
            id=uuid4(),
            code="farmer",
            name="Farmer",
        ),
        Role(
            id=uuid4(),
            code="admin",
            name="Administrator",
        ),
    ]

    response = client.get(
        "/api/v1/admin/roles",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 200

    assert len(response.json()) == 2

    assert response.headers["Cache-Control"] == "no-store"

    role_service.list_roles.assert_called_once()


def test_client_role_override_rejected(
    client,
    auth_service,
    role_service,
):

    auth_service.get_current_user.return_value = (
        create_public_user("farmer")
    )

    response = client.get(
        "/api/v1/admin/roles?role=admin",
        headers=AUTH_HEADERS,
    )

    assert response.status_code == 403

    role_service.list_roles.assert_not_called()


def test_empty_role_configuration_rejected():

    with pytest.raises(ValueError):

        require_roles()


def test_farmer_permission():

    farmer = create_public_user("farmer")

    assert require_farmer(user=farmer) == farmer

    administrator = create_public_user("admin")

    with pytest.raises(HTTPException) as error:

        require_farmer(user=administrator)

    assert error.value.status_code == 403


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Real database integration tests disabled.",
)
def test_database_role_authorization():

    engine = get_engine()

    assert engine.dialect.name == "postgresql"

    email = (
        f"rbac-{uuid4().hex}@example.com"
    )

    password = "Synthetic Authorization Password 2026!"

    settings = AuthSettings(
        secret_key="a" * 64,
        access_token_minutes=30,
        issuer="GeoFarmX-Test",
        audience="GeoFarmX-Test-API",
        _env_file=None,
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
                .values([
                    {
                        "code": "farmer",
                        "name": "Farmer",
                    },
                    {
                        "code": "admin",
                        "name": "Administrator",
                    },
                ])
                .on_conflict_do_nothing(
                    index_elements=[Role.code]
                )
            )

            admin_role_id = connection.scalar(
                select(Role.id).where(
                    Role.code == "admin"
                )
            )

            farmer_role_id = connection.scalar(
                select(Role.id).where(
                    Role.code == "farmer"
                )
            )

            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
            ) as session:

                service = AuthService(
                    session,
                    settings=settings,
                )

                registered = service.register(
                    UserRegistrationRequest(
                        full_name="RBAC Test User",
                        email=email,
                        password=password,
                    )
                )

                login = service.login(
                    UserLoginRequest(
                        email=email,
                        password=password,
                    )
                )

                token = login.access_token

                farmer = get_authenticated_user(
                    token=token,
                    service=service,
                )

                assert farmer.role == "farmer"

                with pytest.raises(HTTPException) as error:

                    require_admin(user=farmer)

                assert error.value.status_code == 403

                with session.begin():

                    session.execute(
                        update(User)
                        .where(
                            User.id == registered.id
                        )
                        .values(
                            role_id=admin_role_id
                        )
                    )

                administrator = get_authenticated_user(
                    token=token,
                    service=service,
                )

                assert administrator.role == "admin"

                assert (
                    require_admin(
                        user=administrator
                    ).role == "admin"
                )

                with session.begin():

                    session.execute(
                        update(User)
                        .where(
                            User.id == registered.id
                        )
                        .values(
                            role_id=farmer_role_id
                        )
                    )

                demoted_user = get_authenticated_user(
                    token=token,
                    service=service,
                )

                with pytest.raises(HTTPException) as error:

                    require_admin(user=demoted_user)

                assert error.value.status_code == 403

        finally:

            if transaction.is_active:

                transaction.rollback()

    with Session(engine) as verification_session:

        stored_user = verification_session.scalar(
            select(User.id).where(
                User.email == email
            )
        )

        assert stored_user is None