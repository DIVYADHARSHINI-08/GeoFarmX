
"""
GeoFarmX database-backed Location Intelligence tests.

Uses synthetic administrative geometries within
rollback transactions.

Real administrative datasets are temporarily excluded
inside rollback transactions. Persistent activation
and original administrative geometries are preserved.
"""

import hashlib
import os

from datetime import datetime, timezone
from unittest.mock import Mock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.v1.auth import get_auth_service

from app.api.v1.locations import (
    router,
    get_location_service,
)

from app.db.session import get_engine

from app.models import (
    Role,
    DataSource,
    AdministrativeBoundaryDataset,
)

from app.schemas.auth import UserRegistrationRequest
from app.schemas.farm import FarmCreate
from app.schemas.field import FieldCreate
from app.schemas.boundary import BoundaryCreate

from app.services.auth_service import AuthService
from app.services.farm_service import FarmService
from app.services.field_service import FieldService
from app.services.boundary_service import BoundaryService

from app.services.location_service import (
    LocationService,
    LocationNotFoundError,
)


def polygon(west, south, east, north):

    return {
        "type": "Polygon",
        "coordinates": [
            [
                [west, south],
                [east, south],
                [east, north],
                [west, north],
                [west, south],
            ]
        ],
    }


def insert_admin_boundary(
    connection,
    *,
    dataset_id,
    feature_code,
    name,
    bounds,
    parent_id=None,
    restricted=False,
):

    boundary_id = uuid4()

    west, south, east, north = bounds

    connection.execute(
        text("""
            INSERT INTO administrative_boundaries (
                id,
                dataset_id,
                feature_code,
                name,
                parent_boundary_id,
                source_properties,
                feature_metadata,
                geometry_repaired,
                quality_status,
                classification_review_required,
                is_lookup_candidate,
                geometry
            )
            VALUES (
                :id,
                :dataset_id,
                :feature_code,
                :name,
                :parent_id,
                CAST(:source_properties AS jsonb),
                CAST(:feature_metadata AS jsonb),
                FALSE,
                :quality_status,
                :restricted,
                :lookup_candidate,
                ST_Multi(
                    ST_MakeEnvelope(
                        :west,
                        :south,
                        :east,
                        :north,
                        4326
                    )
                )
            )
        """),
        {
            "id": boundary_id,
            "dataset_id": dataset_id,
            "feature_code": feature_code,
            "name": name,
            "parent_id": parent_id,
            "source_properties": "{}",
            "feature_metadata": "{}",
            "quality_status": (
                "classification_review"
                if restricted
                else "validated"
            ),
            "restricted": restricted,
            "lookup_candidate": not restricted,
            "west": west,
            "south": south,
            "east": east,
            "north": north,
        },
    )

    return boundary_id


def create_synthetic_datasets(
    connection,
    suffix,
    source_id,
):

    version = f"qa_location_{suffix}"

    source_code = version

    now = datetime.now(timezone.utc)

    connection.execute(
        insert(DataSource).values(
            id=source_id,
            code=source_code,
            provider="GeoFarmX Synthetic QA",
            dataset_name="Synthetic Administrative Test",
            category="administrative",
            coverage_scope="country",
            country_code="ZZ",
            access_method="manual",
            access_status="available",
            license_identifier="SYNTHETIC_TEST_ONLY",
            license_status="permitted",
            license_checked_at=now,
            last_verified_at=now,
            priority=0,
            is_enabled=True,
        )
    )

    dataset_ids = {}

    for level, feature_count in (
        (0, 1),
        (1, 1),
        (2, 3),
    ):

        dataset_id = uuid4()

        checksum = hashlib.sha256(
            f"{version}:{level}".encode()
        ).hexdigest()

        connection.execute(
            insert(
                AdministrativeBoundaryDataset
            ).values(
                id=dataset_id,
                source_id=source_id,
                country_code="ZZ",
                admin_level=level,
                provider_boundary_id=(
                    f"{version}:ADM{level}"
                ),
                dataset_name=(
                    f"Synthetic ADM{level}"
                ),
                bundle_version=version,
                license_name="Synthetic test data",
                license_status="permitted",
                license_checked_at=now,
                source_attribution=(
                    "GeoFarmX test fixture"
                ),
                metadata_url=(
                    "https://example.invalid/metadata"
                ),
                download_url=(
                    "https://example.invalid/download"
                ),
                sha256=checksum,
                expected_feature_count=feature_count,
                actual_feature_count=0,
                validation_status="validated",
                provenance={
                    "is_synthetic": True,
                    "test_only": True,
                },
                is_active=False,
            )
        )

        dataset_ids[level] = dataset_id

    country_id = insert_admin_boundary(
        connection,
        dataset_id=dataset_ids[0],
        feature_code="test:country",
        name="Synthetic Country",
        bounds=(
            80.260,
            13.070,
            80.280,
            13.090,
        ),
    )

    state_id = insert_admin_boundary(
        connection,
        dataset_id=dataset_ids[1],
        feature_code="test:state",
        name="Synthetic State",
        parent_id=country_id,
        bounds=(
            80.260,
            13.070,
            80.280,
            13.090,
        ),
    )

    insert_admin_boundary(
        connection,
        dataset_id=dataset_ids[2],
        feature_code="test:district:a",
        name="Synthetic District A",
        parent_id=state_id,
        bounds=(
            80.260,
            13.070,
            80.2705,
            13.090,
        ),
    )

    insert_admin_boundary(
        connection,
        dataset_id=dataset_ids[2],
        feature_code="test:district:b",
        name="Synthetic District B",
        parent_id=state_id,
        bounds=(
            80.2705,
            13.070,
            80.275,
            13.090,
        ),
    )

    insert_admin_boundary(
        connection,
        dataset_id=dataset_ids[2],
        feature_code="test:district:c",
        name="Synthetic Restricted District",
        parent_id=state_id,
        restricted=True,
        bounds=(
            80.275,
            13.070,
            80.280,
            13.090,
        ),
    )

    # Activate only synthetic test datasets after
    # all their expected features have been stored.

    for dataset_id in dataset_ids.values():

        result = connection.execute(
            text("""
                UPDATE administrative_boundary_datasets

                SET
                    actual_feature_count = (
                        SELECT COUNT(*)

                        FROM administrative_boundaries

                        WHERE dataset_id = :dataset_id
                    ),

                    is_active = TRUE

                WHERE id = :dataset_id
            """),
            {"dataset_id": dataset_id},
        )

        assert result.rowcount == 1

    return dataset_ids


@pytest.fixture
def environment():

    if os.getenv("RUN_DATABASE_TESTS") != "1":

        pytest.skip(
            "Real database integration tests disabled."
        )

    engine = get_engine()

    assert engine.dialect.name == "postgresql"

    assert engine.url.host in (
        "localhost",
        "127.0.0.1",
        "::1",
    )

    suffix = uuid4().hex

    source_id = uuid4()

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

            # Isolate synthetic administrative lookups from
            # existing real and synthetic active datasets.
            # This update is confined to the outer transaction
            # and is rolled back during fixture teardown.

            connection.execute(
                text("""
                    UPDATE administrative_boundary_datasets

                    SET is_active = FALSE

                    WHERE is_active = TRUE
                """)
            )

            dataset_ids = create_synthetic_datasets(
                connection,
                suffix,
                source_id,
            )

            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
            ) as session:

                owner = AuthService(
                    session
                ).register(
                    UserRegistrationRequest(
                        full_name="PostGIS Test Farmer",
                        email=(
                            f"postgis-{suffix}@example.com"
                        ),
                        password=(
                            "Synthetic Integration Password"
                        ),
                    )
                )

                farm = FarmService(
                    session
                ).create_farm(
                    owner_id=owner.id,
                    request=FarmCreate(
                        name="PostGIS Synthetic Farm",
                    ),
                )

                yield {
                    "connection": connection,
                    "session": session,
                    "owner": owner,
                    "farm": farm,
                    "source_id": source_id,
                    "dataset_ids": dataset_ids,
                }

        finally:

            if transaction.is_active:

                transaction.rollback()

    # Verify that no synthetic source survives rollback.

    with engine.connect() as verification:

        count = verification.scalar(
            text("""
                SELECT COUNT(*)

                FROM data_sources

                WHERE id = :source_id
            """),
            {"source_id": source_id},
        )

        assert count == 0


def create_test_field(
    environment,
    geometry,
):

    session = environment["session"]

    owner = environment["owner"]

    farm = environment["farm"]

    field = FieldService(
        session
    ).create_field(
        owner_id=owner.id,
        farm_id=farm.id,
        request=FieldCreate(
            name=f"Synthetic Field {uuid4().hex[:8]}",
        ),
    )

    boundary = BoundaryService(
        session
    ).create_boundary(
        owner_id=owner.id,
        farm_id=farm.id,
        field_id=field.id,
        request=BoundaryCreate(
            geometry=geometry,
        ),
    )

    arguments = {
        "owner_id": owner.id,
        "farm_id": farm.id,
        "field_id": field.id,
    }

    return arguments, boundary.id


def get_location(
    environment,
    arguments,
    *,
    allow_synthetic=True,
):

    service = LocationService(
        environment["session"],
        allow_synthetic=allow_synthetic,
    )

    return service.get_location(
        **arguments
    )


def test_postgis_complete_resolution(environment):

    arguments, boundary_id = create_test_field(
        environment,
        polygon(
            80.269,
            13.080,
            80.270,
            13.081,
        ),
    )

    location = get_location(
        environment,
        arguments,
    )

    context = location.administrative_context

    assert location.boundary_id == boundary_id

    assert location.area_m2 > 0

    assert context.status == "resolved"

    assert context.region.country_code == "ZZ"

    assert context.region.country == (
        "Synthetic Country"
    )

    assert context.region.state == (
        "Synthetic State"
    )

    assert context.region.district == (
        "Synthetic District A"
    )

    assert context.resolved_level == 2

    assert len(context.level_sources) == 3

    assert [
        source.admin_level
        for source in context.level_sources
    ] == [0, 1, 2]

    assert all(
        source.is_synthetic
        for source in context.level_sources
    )


def test_postgis_cross_district_field(environment):

    arguments, _ = create_test_field(
        environment,
        polygon(
            80.270,
            13.080,
            80.271,
            13.081,
        ),
    )

    context = get_location(
        environment,
        arguments,
    ).administrative_context

    assert context.status == "ambiguous"

    assert context.candidate_count == 2

    assert context.resolved_level == 1

    assert context.region.state == (
        "Synthetic State"
    )

    assert context.region.district is None


def test_postgis_restricted_district(environment):

    arguments, _ = create_test_field(
        environment,
        polygon(
            80.276,
            13.080,
            80.277,
            13.081,
        ),
    )

    context = get_location(
        environment,
        arguments,
    ).administrative_context

    assert context.status == "unresolved"

    assert context.reason == (
        "restricted_adm2_feature"
    )

    assert context.region.district is None


def test_postgis_outside_coverage(environment):

    arguments, _ = create_test_field(
        environment,
        polygon(
            80.290,
            13.080,
            80.291,
            13.081,
        ),
    )

    context = get_location(
        environment,
        arguments,
    ).administrative_context

    assert context.status == "unresolved"

    assert context.region is None

    assert context.reason == (
        "outside_available_coverage"
    )


def test_postgis_boundary_only_contact(environment):

    arguments, _ = create_test_field(
        environment,
        polygon(
            80.2695,
            13.080,
            80.2705,
            13.081,
        ),
    )

    context = get_location(
        environment,
        arguments,
    ).administrative_context

    assert context.status == "resolved"

    assert context.region.district == (
        "Synthetic District A"
    )


def test_postgis_synthetic_excluded_by_default(
    environment,
):

    arguments, _ = create_test_field(
        environment,
        polygon(
            80.269,
            13.080,
            80.270,
            13.081,
        ),
    )

    context = get_location(
        environment,
        arguments,
        allow_synthetic=False,
    ).administrative_context

    assert context.status == "not_configured"

    assert context.region is None


def test_postgis_disabled_source_excluded(
    environment,
):

    arguments, _ = create_test_field(
        environment,
        polygon(
            80.269,
            13.080,
            80.270,
            13.081,
        ),
    )

    environment["connection"].execute(
        text("""
            UPDATE data_sources

            SET is_enabled = FALSE

            WHERE id = :source_id
        """),
        {
            "source_id": environment["source_id"],
        },
    )

    context = get_location(
        environment,
        arguments,
    ).administrative_context

    assert context.status == "not_configured"


def test_postgis_inactive_district_dataset(
    environment,
):

    arguments, _ = create_test_field(
        environment,
        polygon(
            80.269,
            13.080,
            80.270,
            13.081,
        ),
    )

    environment["connection"].execute(
        text("""
            UPDATE administrative_boundary_datasets

            SET is_active = FALSE

            WHERE id = :dataset_id
        """),
        {
            "dataset_id": environment["dataset_ids"][2]
        },
    )

    context = get_location(
        environment,
        arguments,
    ).administrative_context

    assert context.status == "unresolved"

    assert context.resolved_level == 1

    assert context.reason == "missing_adm2_coverage"

    assert context.region.district is None


def test_postgis_field_ownership(environment):

    arguments, _ = create_test_field(
        environment,
        polygon(
            80.269,
            13.080,
            80.270,
            13.081,
        ),
    )

    unauthorized_arguments = {
        **arguments,
        "owner_id": uuid4(),
    }

    with pytest.raises(LocationNotFoundError):

        get_location(
            environment,
            unauthorized_arguments,
        )


def test_postgis_location_api(environment):

    arguments, boundary_id = create_test_field(
        environment,
        polygon(
            80.269,
            13.080,
            80.270,
            13.081,
        ),
    )

    auth = Mock(spec=AuthService)

    auth.get_current_user.return_value = (
        environment["owner"]
    )

    app = FastAPI()

    app.include_router(
        router,
        prefix="/api/v1",
    )

    app.dependency_overrides[
        get_auth_service
    ] = lambda: auth

    def real_location_service():

        return LocationService(
            environment["session"],
            allow_synthetic=True,
        )

    app.dependency_overrides[
        get_location_service
    ] = real_location_service

    path = (
        f"/api/v1/farms/{arguments['farm_id']}"
        f"/fields/{arguments['field_id']}/location"
    )

    with TestClient(app) as client:

        unauthorized = client.get(path)

        assert unauthorized.status_code == 401

        response = client.get(
            path,
            headers={
                "Authorization": (
                    "Bearer synthetic-test-token"
                ),
            },
        )

    assert response.status_code == 200

    payload = response.json()

    assert payload["boundary_id"] == str(
        boundary_id
    )

    context = payload["administrative_context"]

    assert context["status"] == "resolved"

    assert context["region"]["district"] == (
        "Synthetic District A"
    )

    assert context["resolved_level"] == 2

    assert len(context["level_sources"]) == 3
