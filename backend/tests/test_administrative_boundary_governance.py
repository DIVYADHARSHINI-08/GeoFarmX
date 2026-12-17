"""
Administrative boundary governance and hierarchy tests.
"""

import os

from datetime import datetime, timezone
from uuid import uuid4

import pytest

from sqlalchemy import insert, select, text, update
from sqlalchemy.exc import IntegrityError

from app.db.session import get_engine

from app.models import (
    AdministrativeBoundary,
    AdministrativeBoundaryDataset,
    DataSource,
)


RUN_DATABASE_TESTS = (
    os.getenv("RUN_DATABASE_TESTS") == "1"
)


dataset_table = AdministrativeBoundaryDataset.__table__
boundary_table = AdministrativeBoundary.__table__
source_table = DataSource.__table__


def test_dataset_governance_model_fields():

    required_fields = {
        "bundle_version",
        "license_status",
        "license_checked_at",
        "validation_status",
        "provenance",
        "is_active",
    }

    assert required_fields.issubset(
        dataset_table.columns.keys()
    )


def test_boundary_governance_model_fields():

    required_fields = {
        "parent_boundary_id",
        "source_object_id",
        "source_state_code",
        "source_district_code",
        "source_properties",
        "feature_metadata",
        "geometry_repaired",
        "quality_status",
        "classification_review_required",
        "is_lookup_candidate",
    }

    assert required_fields.issubset(
        boundary_table.columns.keys()
    )


def test_boundary_parent_foreign_key():

    foreign_keys = (
        boundary_table
        .c.parent_boundary_id
        .foreign_keys
    )

    assert any(
        foreign_key.target_fullname
        == "administrative_boundaries.id"
        for foreign_key in foreign_keys
    )


@pytest.fixture
def database_records():

    if not RUN_DATABASE_TESTS:

        pytest.skip(
            "Real database integration tests disabled."
        )

    engine = get_engine()

    with engine.connect() as connection:

        transaction = connection.begin()

        try:

            assert connection.scalar(
                text("SELECT current_database()")
            ) == "geofarmx"

            assert connection.scalar(
                text("SELECT current_user")
            ) == "geofarmx_app"

            source_id = uuid4()
            dataset_id = uuid4()
            boundary_id = uuid4()

            connection.execute(
                insert(source_table).values(
                    id=source_id,
                    code=f"test_admin_{uuid4().hex}",
                    provider="Synthetic Test Provider",
                    dataset_name="Synthetic Governance Test",
                    category="administrative",
                    coverage_scope="country",
                    country_code="ZZ",
                    access_method="manual",
                    is_enabled=False,
                )
            )

            connection.execute(
                insert(dataset_table).values(
                    id=dataset_id,
                    source_id=source_id,
                    country_code="ZZ",
                    admin_level=0,
                    provider_boundary_id="synthetic-test",
                    dataset_name="Synthetic Governance Test",
                    license_name="Test only",
                    source_attribution="Synthetic test data",
                    metadata_url="https://example.invalid",
                    download_url="https://example.invalid",
                    sha256=uuid4().hex + uuid4().hex,
                    expected_feature_count=1,
                    actual_feature_count=1,
                )
            )

            connection.execute(
                text("""
                    INSERT INTO administrative_boundaries (
                        id,
                        dataset_id,
                        feature_code,
                        name,
                        geometry
                    )
                    VALUES (
                        :id,
                        :dataset_id,
                        :feature_code,
                        :name,
                        ST_GeomFromText(
                            'MULTIPOLYGON(((
                                80 13,
                                80.01 13,
                                80.01 13.01,
                                80 13.01,
                                80 13
                            )))',
                            4326
                        )
                    )
                """),
                {
                    "id": boundary_id,
                    "dataset_id": dataset_id,
                    "feature_code": "synthetic-boundary",
                    "name": "Synthetic Test Boundary",
                },
            )

            yield (
                connection,
                dataset_id,
                boundary_id,
            )

        finally:

            transaction.rollback()


def assert_constraint_rejected(
    connection,
    statement,
    constraint_suffix,
):

    with pytest.raises(IntegrityError) as error:

        with connection.begin_nested():

            connection.execute(statement)

    constraint_name = (
        error.value.orig.diag.constraint_name
    )

    assert constraint_name is not None

    assert constraint_name.endswith(
        constraint_suffix
    )


def test_dataset_safe_defaults(database_records):

    connection, dataset_id, _ = database_records

    row = connection.execute(
        select(dataset_table).where(
            dataset_table.c.id == dataset_id
        )
    ).mappings().one()

    assert row["is_active"] is False
    assert row["license_status"] == "unknown"
    assert row["validation_status"] == "pending"
    assert row["provenance"] == {}


def test_unlicensed_activation_rejected(
    database_records,
):

    connection, dataset_id, _ = database_records

    statement = (
        update(dataset_table)
        .where(dataset_table.c.id == dataset_id)
        .values(
            validation_status="validated",
            is_active=True,
        )
    )

    assert_constraint_rejected(
        connection,
        statement,
        "active_approved",
    )


def test_unvalidated_activation_rejected(
    database_records,
):

    connection, dataset_id, _ = database_records

    statement = (
        update(dataset_table)
        .where(dataset_table.c.id == dataset_id)
        .values(
            license_status="permitted",
            license_checked_at=datetime.now(
                timezone.utc
            ),
            validation_status="pending",
            is_active=True,
        )
    )

    assert_constraint_rejected(
        connection,
        statement,
        "active_approved",
    )


def test_approved_synthetic_activation(
    database_records,
):

    connection, dataset_id, _ = database_records

    connection.execute(
        update(dataset_table)
        .where(dataset_table.c.id == dataset_id)
        .values(
            license_status="permitted",
            license_checked_at=datetime.now(
                timezone.utc
            ),
            validation_status="validated",
            is_active=True,
        )
    )

    is_active = connection.scalar(
        select(
            dataset_table.c.is_active
        ).where(
            dataset_table.c.id == dataset_id
        )
    )

    assert is_active is True


def test_boundary_safe_defaults(database_records):

    connection, _, boundary_id = database_records

    row = connection.execute(
        select(boundary_table).where(
            boundary_table.c.id == boundary_id
        )
    ).mappings().one()

    assert row["parent_boundary_id"] is None
    assert row["is_lookup_candidate"] is False
    assert row["geometry_repaired"] is False
    assert row["quality_status"] == "pending"
    assert row["source_properties"] == {}
    assert row["feature_metadata"] == {}


def test_self_parent_rejected(database_records):

    connection, _, boundary_id = database_records

    statement = (
        update(boundary_table)
        .where(boundary_table.c.id == boundary_id)
        .values(
            parent_boundary_id=boundary_id,
        )
    )

    assert_constraint_rejected(
        connection,
        statement,
        "parent_not_self",
    )


def test_missing_parent_rejected(database_records):

    connection, _, boundary_id = database_records

    statement = (
        update(boundary_table)
        .where(boundary_table.c.id == boundary_id)
        .values(
            parent_boundary_id=uuid4(),
        )
    )

    assert_constraint_rejected(
        connection,
        statement,
        "fk_admin_boundary_parent",
    )


def test_restricted_lookup_rejected(
    database_records,
):

    connection, _, boundary_id = database_records

    statement = (
        update(boundary_table)
        .where(boundary_table.c.id == boundary_id)
        .values(
            quality_status="classification_review",
            classification_review_required=True,
            is_lookup_candidate=True,
        )
    )

    assert_constraint_rejected(
        connection,
        statement,
        "lookup_candidate_valid",
    )


def test_invalid_provenance_rejected(
    database_records,
):

    connection, dataset_id, _ = database_records

    statement = (
        update(dataset_table)
        .where(dataset_table.c.id == dataset_id)
        .values(
            provenance=[],
        )
    )

    assert_constraint_rejected(
        connection,
        statement,
        "valid_provenance",
    )


def test_invalid_source_properties_rejected(
    database_records,
):

    connection, _, boundary_id = database_records

    statement = (
        update(boundary_table)
        .where(boundary_table.c.id == boundary_id)
        .values(
            source_properties=[],
        )
    )

    assert_constraint_rejected(
        connection,
        statement,
        "valid_source_properties",
    )