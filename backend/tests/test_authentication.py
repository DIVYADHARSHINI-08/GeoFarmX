"""
GeoFarmX authentication API and session integration tests.
"""

import os

from datetime import datetime, timedelta, timezone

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

from app.core.auth_config import AuthSettings

from app.core.security import (
    decode_access_token,
    hash_session_token,
)

from app.db.session import get_engine

from app.models import AuthSession, Role, User

from app.schemas.auth import (
    UserLoginRequest,
    UserLoginResponse,
    UserRegistrationRequest,
    UserRegistrationResponse,
)

from app.services.auth_service import (
    AuthService,
    InvalidCredentialsError,
    InvalidSessionError,
)


LOGIN_REQUEST = {
    "email": "farmer.demo@example.com",
    "password": "Synthetic Demo Password 2026!",
}


@pytest.fixture
def service():

    return Mock(spec=AuthService)


@pytest.fixture
def public_user():

    return UserRegistrationResponse(
        id=uuid4(),
        full_name="GeoFarmX Test Farmer",
        email="farmer.demo@example.com",
        role="farmer",
        is_active=True,
    )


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


def test_login_success(
    client,
    service,
    public_user,
):

    service.login.return_value = UserLoginResponse(
        access_token="synthetic-test-token",
        expires_at=(
            datetime.now(timezone.utc)
            + timedelta(minutes=30)
        ),
        user=public_user,
    )

    response = client.post(
        "/api/v1/auth/login",
        json=LOGIN_REQUEST,
    )

    assert response.status_code == 200

    assert response.json()["token_type"] == "bearer"

    assert "access_token" in response.json()

    assert response.headers["Cache-Control"] == "no-store"

    assert "password_hash" not in response.json()["user"]


def test_invalid_credentials(client, service):

    service.login.side_effect = (
        InvalidCredentialsError(
            "Invalid credentials."
        )
    )

    response = client.post(
        "/api/v1/auth/login",
        json=LOGIN_REQUEST,
    )

    assert response.status_code == 401

    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_missing_access_token(client, service):

    response = client.get(
        "/api/v1/auth/me"
    )

    assert response.status_code == 401

    service.get_current_user.assert_not_called()


def test_invalid_access_token(client, service):

    service.get_current_user.side_effect = (
        InvalidSessionError(
            "Invalid session."
        )
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": "Bearer invalid-token"
        },
    )

    assert response.status_code == 401


def test_current_user(
    client,
    service,
    public_user,
):

    service.get_current_user.return_value = (
        public_user
    )

    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": "Bearer test-token"
        },
    )

    assert response.status_code == 200

    assert response.json()["email"] == public_user.email

    service.get_current_user.assert_called_once_with(
        "test-token"
    )


def test_logout_success(client, service):

    response = client.post(
        "/api/v1/auth/logout",
        headers={
            "Authorization": "Bearer test-token"
        },
    )

    assert response.status_code == 204

    assert response.content == b""

    service.logout.assert_called_once_with(
        "test-token"
    )


def test_logout_without_token(client, service):

    response = client.post(
        "/api/v1/auth/logout"
    )

    assert response.status_code == 401

    service.logout.assert_not_called()


def test_invalid_login_request(client, service):

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "invalid-email",
            "password": "synthetic-password",
        },
    )

    assert response.status_code == 422

    assert "synthetic-password" not in response.text

    service.login.assert_not_called()


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Real database integration tests disabled.",
)
def test_real_authentication_lifecycle():

    engine = get_engine()

    assert engine.dialect.name == "postgresql"

    email = (
        f"auth-{uuid4().hex}@example.com"
    )

    password = "Synthetic Integration Password 2026!"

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

                service = AuthService(
                    session,
                    settings=settings,
                )

                registered_user = service.register(
                    UserRegistrationRequest(
                        full_name="Integration Test Farmer",
                        email=email,
                        password=password,
                    )
                )

                with pytest.raises(
                    InvalidCredentialsError
                ):

                    service.login(
                        UserLoginRequest(
                            email=email,
                            password="Incorrect Password",
                        )
                    )

                login = service.login(
                    UserLoginRequest(
                        email=email,
                        password=password,
                    )
                )

                claims = decode_access_token(
                    login.access_token,
                    settings=settings,
                )

                assert (
                    claims.user_id
                    == registered_user.id
                )

                token_hash = connection.scalar(
                    select(
                        AuthSession.token_hash
                    ).where(
                        AuthSession.id
                        == claims.session_id
                    )
                )

                assert token_hash == hash_session_token(
                    login.access_token
                )

                current_user = service.get_current_user(
                    login.access_token
                )

                assert (
                    current_user.id
                    == registered_user.id
                )

                service.logout(
                    login.access_token
                )

                revoked_at = connection.scalar(
                    select(
                        AuthSession.revoked_at
                    ).where(
                        AuthSession.id
                        == claims.session_id
                    )
                )

                assert revoked_at is not None

                with pytest.raises(InvalidSessionError):

                    service.get_current_user(
                        login.access_token
                    )

                login_two = service.login(
                    UserLoginRequest(
                        email=email,
                        password=password,
                    )
                )

                with session.begin():

                    user = session.get(
                        User,
                        registered_user.id,
                    )

                    user.is_active = False

                with pytest.raises(InvalidSessionError):

                    service.get_current_user(
                        login_two.access_token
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