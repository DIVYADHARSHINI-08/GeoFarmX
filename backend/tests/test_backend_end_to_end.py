"""
GeoFarmX functional backend end-to-end tests.

Verifies the complete application workflow using
real FastAPI routes and PostgreSQL/PostGIS persistence.
"""

import os
import secrets

from uuid import UUID, uuid4

import pytest

from fastapi import Depends
from fastapi.testclient import TestClient

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.main import app

from app.api.v1.auth import (
    get_auth_db,
    get_auth_service,
)

from app.api.v1.locations import (
    get_location_service,
)

from app.core.auth_config import AuthSettings

from app.db.session import get_engine

from app.models import (
    Role,
    User,
    AuthSession,
    Farm,
    Field,
    FieldBoundary,
)

from app.services.auth_service import AuthService

from app.services.location_service import LocationService


API_PREFIX = "/api/v1"


EXPECTED_OPERATIONS = {
    "/auth/register": ["post"],
    "/auth/login": ["post"],
    "/auth/me": ["get"],
    "/auth/logout": ["post"],

    "/admin/roles": ["get"],

    "/farms": ["get", "post"],
    "/farms/{farm_id}": [
        "get",
        "patch",
        "delete",
    ],

    "/farms/{farm_id}/fields": [
        "get",
        "post",
    ],
    "/farms/{farm_id}/fields/{field_id}": [
        "get",
        "patch",
        "delete",
    ],

    "/farms/{farm_id}/fields/{field_id}/boundaries": [
        "get",
        "post",
    ],
    "/farms/{farm_id}/fields/{field_id}/boundaries/latest": [
        "get",
    ],
    "/farms/{farm_id}/fields/{field_id}/boundaries/{version}": [
        "get",
    ],

    "/farms/{farm_id}/fields/{field_id}/location": [
        "get",
    ],
}


VALID_BOUNDARY = {
    "geometry": {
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
    },
    "source": "drawn",
    "notes": "Synthetic end-to-end test boundary.",
}


INVALID_BOUNDARY = {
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
    },
    "source": "drawn",
}


def test_application_api_contract():
    """Verify all functional API routes are registered."""

    schema = app.openapi()

    paths = schema["paths"]

    total_operations = 0

    for endpoint, methods in EXPECTED_OPERATIONS.items():

        path = f"{API_PREFIX}{endpoint}"

        assert path in paths, (
            f"Missing API path: {path}"
        )

        for method in methods:

            assert method in paths[path], (
                f"Missing API operation: {method} {path}"
            )

            total_operations += 1

    assert total_operations == 20


def test_application_security_contract():
    """Verify protected APIs declare authentication."""

    paths = app.openapi()["paths"]

    public_operations = {
        ("/auth/register", "post"),
        ("/auth/login", "post"),
    }

    for endpoint, methods in EXPECTED_OPERATIONS.items():

        path = f"{API_PREFIX}{endpoint}"

        for method in methods:

            operation = paths[path][method]

            if (endpoint, method) in public_operations:

                assert not operation.get("security")

            else:

                assert operation.get("security"), (
                    f"Missing security scheme: {method} {path}"
                )


@pytest.mark.skipif(
    os.getenv("RUN_DATABASE_TESTS") != "1",
    reason="Real database integration tests disabled.",
)
def test_complete_backend_lifecycle(tmp_path):
    """Verify the complete GeoFarmX application workflow."""

    engine = get_engine()

    assert engine.dialect.name == "postgresql"

    suffix = uuid4().hex

    email_a = f"e2e-a-{suffix}@example.com"

    email_b = f"e2e-b-{suffix}@example.com"

    password = "Synthetic E2E Test Password 2026!"

    auth_settings = AuthSettings(
        secret_key=secrets.token_hex(32),
        access_token_minutes=30,
        issuer="GeoFarmX-E2E",
        audience="GeoFarmX-E2E-API",
        _env_file=None,
    )

    original_overrides = (
        app.dependency_overrides.copy()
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

            def override_db():

                with Session(
                    bind=connection,
                    join_transaction_mode="create_savepoint",
                ) as session:

                    yield session

            def override_auth_service(
                session: Session = Depends(get_auth_db),
            ):

                return AuthService(
                    session,
                    settings=auth_settings,
                )

            def override_location_service(
                session: Session = Depends(get_auth_db),
            ):

                return LocationService(
                    session,
                    dataset_path=(
                        tmp_path / "admin_regions.geojson"
                    ),
                )

            app.dependency_overrides[
                get_auth_db
            ] = override_db

            app.dependency_overrides[
                get_auth_service
            ] = override_auth_service

            app.dependency_overrides[
                get_location_service
            ] = override_location_service

            with TestClient(app) as client:

                # 1. Register Farmer A.

                response = client.post(
                    f"{API_PREFIX}/auth/register",
                    json={
                        "full_name": "E2E Farmer A",
                        "email": email_a,
                        "password": password,
                    },
                )

                assert response.status_code == 201

                user_a = response.json()

                user_a_id = UUID(
                    user_a["id"]
                )

                assert user_a["role"] == "farmer"

                assert "password_hash" not in user_a

                # 2. Prevent duplicate registration.

                response = client.post(
                    f"{API_PREFIX}/auth/register",
                    json={
                        "full_name": "Duplicate Farmer",
                        "email": email_a,
                        "password": password,
                    },
                )

                assert response.status_code == 409

                # 3. Reject invalid login credentials.

                response = client.post(
                    f"{API_PREFIX}/auth/login",
                    json={
                        "email": email_a,
                        "password": "Incorrect Password",
                    },
                )

                assert response.status_code == 401

                # 4. Authenticate Farmer A.

                response = client.post(
                    f"{API_PREFIX}/auth/login",
                    json={
                        "email": email_a,
                        "password": password,
                    },
                )

                assert response.status_code == 200

                token_a = response.json()[
                    "access_token"
                ]

                headers_a = {
                    "Authorization": f"Bearer {token_a}"
                }

                # 5. Retrieve authenticated profile.

                response = client.get(
                    f"{API_PREFIX}/auth/me",
                    headers=headers_a,
                )

                assert response.status_code == 200

                assert response.json()["id"] == str(
                    user_a_id
                )

                # 6. Prevent farmer administrator access.

                response = client.get(
                    f"{API_PREFIX}/admin/roles",
                    headers=headers_a,
                )

                assert response.status_code == 403

                # 7. Register an agricultural farm.

                response = client.post(
                    f"{API_PREFIX}/farms",
                    headers=headers_a,
                    json={
                        "name": "E2E Agricultural Farm",
                        "description": "Synthetic test farm.",
                    },
                )

                assert response.status_code == 201

                farm = response.json()

                farm_id = UUID(farm["id"])

                assert farm["owner_id"] == str(
                    user_a_id
                )

                farm_path = (
                    f"{API_PREFIX}/farms/{farm_id}"
                )

                # 8. Register an agricultural field.

                response = client.post(
                    f"{farm_path}/fields",
                    headers=headers_a,
                    json={
                        "name": "E2E Agricultural Field",
                        "description": "Synthetic test field.",
                    },
                )

                assert response.status_code == 201

                field = response.json()

                field_id = UUID(field["id"])

                assert field["farm_id"] == str(
                    farm_id
                )

                field_path = (
                    f"{farm_path}/fields/{field_id}"
                )

                # 9. Attempt location retrieval before
                # a spatial boundary has been registered.

                response = client.get(
                    f"{field_path}/location",
                    headers=headers_a,
                )

                assert response.status_code == 404

                # 10. Register the spatial boundary.

                response = client.post(
                    f"{field_path}/boundaries",
                    headers=headers_a,
                    json=VALID_BOUNDARY,
                )

                assert response.status_code == 201

                boundary = response.json()

                boundary_id = UUID(
                    boundary["id"]
                )

                assert boundary["version"] == 1

                assert boundary["srid"] == 4326

                assert (
                    boundary["geometry"]["type"]
                    == "MultiPolygon"
                )

                assert (
                    11000
                    < boundary["area_m2"]
                    < 13000
                )

                # 11. Reject invalid polygon geometry.

                response = client.post(
                    f"{field_path}/boundaries",
                    headers=headers_a,
                    json=INVALID_BOUNDARY,
                )

                assert response.status_code == 422

                # 12. Verify failed registration did
                # not create another boundary version.

                response = client.get(
                    f"{field_path}/boundaries",
                    headers=headers_a,
                )

                assert response.status_code == 200

                assert len(response.json()) == 1

                # 13. Retrieve geographic context.

                response = client.get(
                    f"{field_path}/location",
                    headers=headers_a,
                )

                assert response.status_code == 200

                location = response.json()

                assert location["boundary_id"] == str(
                    boundary_id
                )

                assert location["srid"] == 4326

                assert location["bounding_box"]["west"] == (
                    pytest.approx(80.270)
                )

                assert location["bounding_box"]["east"] == (
                    pytest.approx(80.271)
                )

                assert (
                    location["administrative_context"]["status"]
                    == "not_configured"
                )

                # 14. Register another independent farmer.

                response = client.post(
                    f"{API_PREFIX}/auth/register",
                    json={
                        "full_name": "E2E Farmer B",
                        "email": email_b,
                        "password": password,
                    },
                )

                assert response.status_code == 201

                user_b_id = UUID(
                    response.json()["id"]
                )

                response = client.post(
                    f"{API_PREFIX}/auth/login",
                    json={
                        "email": email_b,
                        "password": password,
                    },
                )

                assert response.status_code == 200

                token_b = response.json()[
                    "access_token"
                ]

                headers_b = {
                    "Authorization": f"Bearer {token_b}"
                }

                # 15. Verify cross-owner isolation.

                protected_resources = [
                    farm_path,
                    field_path,
                    f"{field_path}/boundaries/latest",
                    f"{field_path}/location",
                ]

                for resource in protected_resources:

                    response = client.get(
                        resource,
                        headers=headers_b,
                    )

                    assert response.status_code == 404

                response = client.patch(
                    farm_path,
                    headers=headers_b,
                    json={
                        "name": "Unauthorized Change",
                    },
                )

                assert response.status_code == 404

                response = client.delete(
                    field_path,
                    headers=headers_b,
                )

                assert response.status_code == 404

                # 16. Verify authorized owner still
                # retains access to the field.

                response = client.get(
                    field_path,
                    headers=headers_a,
                )

                assert response.status_code == 200

                # 17. Deactivate the parent farm.

                response = client.delete(
                    farm_path,
                    headers=headers_a,
                )

                assert response.status_code == 204

                response = client.get(
                    f"{field_path}/location",
                    headers=headers_a,
                )

                assert response.status_code == 404

                # 18. Verify historical spatial records
                # remain stored after deactivation.

                preserved_id = connection.scalar(
                    select(FieldBoundary.id).where(
                        FieldBoundary.id == boundary_id
                    )
                )

                assert preserved_id == boundary_id

                # 19. Logout and revoke Farmer A's session.

                response = client.post(
                    f"{API_PREFIX}/auth/logout",
                    headers=headers_a,
                )

                assert response.status_code == 204

                # 20. Reject further authentication
                # using the revoked access token.

                response = client.get(
                    f"{API_PREFIX}/auth/me",
                    headers=headers_a,
                )

                assert response.status_code == 401

                # Logout Farmer B as well.

                response = client.post(
                    f"{API_PREFIX}/auth/logout",
                    headers=headers_b,
                )

                assert response.status_code == 204

        finally:

            app.dependency_overrides.clear()

            app.dependency_overrides.update(
                original_overrides
            )

            if transaction.is_active:

                transaction.rollback()

    # Verify all synthetic application records were removed.

    with engine.connect() as verification:

        remaining_users = verification.scalar(
            select(func.count())
            .select_from(User)
            .where(
                User.email.in_(
                    [email_a, email_b]
                )
            )
        )

        remaining_sessions = verification.scalar(
            select(func.count())
            .select_from(AuthSession)
            .where(
                AuthSession.user_id.in_(
                    [user_a_id, user_b_id]
                )
            )
        )

        remaining_farms = verification.scalar(
            select(func.count())
            .select_from(Farm)
            .where(
                Farm.id == farm_id
            )
        )

        remaining_fields = verification.scalar(
            select(func.count())
            .select_from(Field)
            .where(
                Field.id == field_id
            )
        )

        remaining_boundaries = verification.scalar(
            select(func.count())
            .select_from(FieldBoundary)
            .where(
                FieldBoundary.id == boundary_id
            )
        )

        assert remaining_users == 0

        assert remaining_sessions == 0

        assert remaining_farms == 0

        assert remaining_fields == 0

        assert remaining_boundaries == 0