"""
GeoFarmX registration API and database integration tests.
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

from app.api.v1.auth import (
    router,
    get_auth_service,
)

from app.core.security import verify_password

from app.db.session import get_engine

from app.models import Role, User

from app.schemas.auth import (
    UserRegistrationRequest,
    UserRegistrationResponse,
)

from app.services.auth_service import (
    AuthService,
    EmailAlreadyRegisteredError,
)


VALID_REQUEST = {
    "full_name": "GeoFarmX Test Farmer",
    "email": "farmer.demo@example.com",
    "password": "Synthetic Demo Password 2026!",
}


@pytest.fixture
def service():

    return Mock(spec=AuthService)


@pytest.fixture
def client(service):

    app = FastAPI()

    app.include_router(
        router,
        prefix="/api/v1",
    )

    app.dependency_overrides[
        get_auth_service
    ] = lambda: service

    with TestClient(app) as test_client:

        yield test_client


def test_registration_success(client, service):

    service.register.return_value = (
        UserRegistrationResponse(
            id=uuid4(),
            full_name="GeoFarmX Test Farmer",
            email="farmer.demo@example.com",
            role="farmer",
            is_active=True,
        )
    )

    response = client.post(
        "/api/v1/auth/register",
        json=VALID_REQUEST,
    )

    assert response.status_code == 201

    assert response.json()["role"] == "farmer"

    assert "password" not in response.json()

    assert "password_hash" not in response.json()


def test_duplicate_email(client, service):

    service.register.side_effect = (
        EmailAlreadyRegisteredError(
            "Duplicate email."
        )
    )

    response = client.post(
        "/api/v1/auth/register",
        json=VALID_REQUEST,
    )

    assert response.status_code == 409


def test_invalid_email(client, service):

    request = {
        **VALID_REQUEST,
        "email": "invalid-email",
    }

    response = client.post(
        "/api/v1/auth/register",
        json=request,
    )

    assert response.status_code == 422

    service.register.assert_not_called()


def test_short_password(client, service):

    request = {
        **VALID_REQUEST,
        "password": "short",
    }

    response = client.post(
        "/api/v1/auth/register",
        json=request,
    )

    assert response.status_code == 422

    assert "short" not in response.text

    service.register.assert_not_called()


def test_administrator_role_injection(client, service):

    request = {
        **VALID_REQUEST,
        "role": "admin",
    }

    response = client.post(
        "/api/v1/auth/register",
        json=request,
    )

    assert response.status_code == 422

    service.register.assert_not_called()


def test_missing_required_field(client, service):

    request = {
        "full_name": "GeoFarmX Test Farmer",
        "email": "farmer.demo@example.com",
    }

    response = client.post(
        "/api/v1/auth/register",
        json=request,
    )

    assert response.status_code == 422

    service.register.assert_not_called()


def test_request_normalization():

    request = UserRegistrationRequest(
        full_name="  GeoFarmX Test Farmer  ",
        email="FARMER.DEMO@EXAMPLE.COM",
        password="Synthetic Demo Password 2026!",
    )

    assert request.full_name == "GeoFarmX Test Farmer"

    assert request.email == "farmer.demo@example.com"


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Real database integration tests disabled.",
)
def test_real_database_registration():

    engine = get_engine()

    assert engine.dialect.name == "postgresql"

    email = (
        f"registration-{uuid4().hex}@example.com"
    )

    password = "Synthetic Integration Password 2026!"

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

                service = AuthService(session)

                request = UserRegistrationRequest(
                    full_name="Integration Test Farmer",
                    email=email,
                    password=password,
                )

                result = service.register(request)

                assert result.email == email

                assert result.role == "farmer"

                with pytest.raises(
                    EmailAlreadyRegisteredError
                ):

                    service.register(request)

                stored_user = session.scalar(
                    select(User).where(
                        User.email == email
                    )
                )

                assert stored_user is not None

                assert stored_user.password_hash != password

                assert verify_password(
                    password,
                    stored_user.password_hash,
                )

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