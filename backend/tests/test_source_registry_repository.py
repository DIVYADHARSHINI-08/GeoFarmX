import os

from datetime import datetime, timezone

from uuid import uuid4

import pytest

from sqlalchemy import text

from sqlalchemy.orm import Session

from app.db.session import get_engine

from app.services.source_registry.metadata import (
    SourceMetadata,
    SourceCategory,
)

from app.services.source_registry.mapping import (
    SourceMappingError,
    map_source_metadata,
    map_source_variables,
)

from app.services.source_registry.registry import (
    SourceRegistryService,
    DuplicateSourceError,
    SourceNotFoundError,
    SourceActivationError,
)


@pytest.fixture
def source_payload():

    return {
        "source_code": f"test_weather_{uuid4().hex}",
        "provider": "Synthetic Test Provider",
        "dataset_name": "Synthetic Weather Dataset",
        "category": "weather",
        "coverage": {
            "scope": "global",
        },
        "evidence_type": "gridded_model",
        "variables": [
            {
                "code": "temperature",
                "name": "Air temperature",
                "variable_type": "numeric",
                "unit": "degC",
            },
            {
                "code": "rainfall",
                "name": "Precipitation",
                "variable_type": "numeric",
                "unit": "mm",
            },
        ],
        "spatial_resolution": {
            "value": 0.1,
            "unit": "degree",
        },
        "access_method": "api",
        "access_url": (
            "https://example.com/weather"
        ),
    }


@pytest.fixture
def database_session():

    if os.getenv("RUN_DATABASE_TESTS") != "1":

        pytest.skip(
            "Real database integration tests disabled."
        )

    engine = get_engine()

    assert engine.dialect.name == "postgresql"

    with engine.connect() as connection:

        assert connection.scalar(
            text("SELECT current_database()")
        ) == "geofarmx"

        assert connection.scalar(
            text("SELECT current_user")
        ) == "geofarmx_app"

        connection.rollback()

        transaction = connection.begin()

        try:

            with Session(
                bind=connection,
                join_transaction_mode="create_savepoint",
            ) as session:

                yield session

        finally:

            if transaction.is_active:

                transaction.rollback()


# -----------------------------
# Metadata mapping unit tests
# -----------------------------


def test_map_source_metadata(source_payload):

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    result = map_source_metadata(metadata)

    assert result["code"] == metadata.source_code

    assert result["category"] == "weather"

    assert result["access_status"] == "unknown"

    assert result["license_status"] == "unknown"

    assert result["is_enabled"] is False


def test_map_water_category(source_payload):

    source_payload["category"] = "water"

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    result = map_source_metadata(metadata)

    assert result["category"] == "hydrology"


def test_preserve_angular_resolution(source_payload):

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    result = map_source_metadata(metadata)

    assert (
        result["native_spatial_resolution"]
        == "0.1 degree"
    )

    assert result["spatial_resolution_m"] is None


def test_convert_kilometre_resolution(source_payload):

    source_payload["spatial_resolution"] = {
        "value": 5,
        "unit": "km",
    }

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    result = map_source_metadata(metadata)

    assert result["spatial_resolution_m"] == 5000


def test_map_source_variables(source_payload):

    source_payload["evidence_type"] = "user_provided"

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    variables = map_source_variables(metadata)

    assert len(variables) == 2

    assert variables[0]["code"] == "temperature"

    assert variables[0]["native_unit"] == "degC"

    assert variables[0]["canonical_unit"] is None

    assert (
        variables[0]["evidence_type"]
        == "user_reported"
    )


def test_reject_multiple_country_codes(source_payload):

    source_payload["coverage"] = {
        "scope": "country",
        "country_codes": ["IN", "GB"],
    }

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    with pytest.raises(SourceMappingError):

        map_source_metadata(metadata)


def test_regional_source_requires_region(source_payload):

    source_payload["coverage"] = {
        "scope": "regional",
        "country_codes": ["IN"],
    }

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    with pytest.raises(SourceMappingError):

        map_source_metadata(metadata)

    result = map_source_metadata(
        metadata,
        region_name="Tamil Nadu",
    )

    assert result["region_name"] == "Tamil Nadu"

    assert result["country_code"] == "IN"


def test_reject_unsupported_boolean_variable(
    source_payload,
):

    source_payload["variables"] = [
        {
            "code": "test_flag",
            "name": "Test flag",
            "variable_type": "boolean",
        },
    ]

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    with pytest.raises(SourceMappingError):

        map_source_variables(metadata)


def test_reject_verified_access_without_timestamp(
    source_payload,
):

    source_payload["access_status"] = "verified"

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    with pytest.raises(SourceMappingError):

        map_source_metadata(metadata)


def test_reject_unpersistable_extent(source_payload):

    source_payload["coverage"] = {
        "scope": "regional",
        "country_codes": ["IN"],
        "extent": {
            "west": 77,
            "south": 10,
            "east": 79,
            "north": 12,
        },
    }

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    with pytest.raises(SourceMappingError):

        map_source_metadata(
            metadata,
            region_name="Synthetic Region",
        )


# -----------------------------
# PostgreSQL integration tests
# -----------------------------


def test_database_source_registration(
    database_session,
    source_payload,
):

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    service = SourceRegistryService(
        database_session
    )

    source = service.register(metadata)

    assert source.id is not None

    assert source.code == metadata.source_code

    assert source.is_enabled is False

    database_session.expire_all()

    stored = service.get_source(
        metadata.source_code
    )

    assert stored.id == source.id

    variables = service.get_variables(
        metadata.source_code
    )

    assert len(variables) == 2

    assert {
        variable.code
        for variable in variables
    } == {
        "temperature",
        "rainfall",
    }


def test_database_duplicate_source(
    database_session,
    source_payload,
):

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    service = SourceRegistryService(
        database_session
    )

    service.register(metadata)

    with pytest.raises(DuplicateSourceError):

        service.register(metadata)


def test_database_source_filtering(
    database_session,
    source_payload,
):

    source_payload["coverage"] = {
        "scope": "country",
        "country_codes": ["IN"],
    }

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    service = SourceRegistryService(
        database_session
    )

    source = service.register(
        metadata,
        priority=0,
    )

    results = service.list_sources(
        category=SourceCategory.WEATHER,
        country_code="IN",
        enabled=False,
        limit=500,
    )

    assert any(
        item.id == source.id
        for item in results
    )

    enabled_results = service.list_sources(
        category=SourceCategory.WEATHER,
        country_code="IN",
        enabled=True,
    )

    assert all(
        item.id != source.id
        for item in enabled_results
    )


def test_database_reject_unverified_activation(
    database_session,
    source_payload,
):

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    service = SourceRegistryService(
        database_session
    )

    source = service.register(metadata)

    with pytest.raises(SourceActivationError):

        service.activate(source.code)

    assert source.is_enabled is False


def test_database_source_activation_and_deactivation(
    database_session,
    source_payload,
):

    source_payload.update({
        "access_status": "verified",
        "license_status": "permitted",
        "license_name": "Synthetic Test License",
        "license_url": "https://example.com/license",
    })

    metadata = SourceMetadata.model_validate(
        source_payload
    )

    service = SourceRegistryService(
        database_session
    )

    verified_at = datetime.now(
        timezone.utc
    )

    source = service.register(
        metadata,
        license_checked_at=verified_at,
        last_verified_at=verified_at,
    )

    assert source.is_enabled is False

    activated = service.activate(
        source.code
    )

    assert activated.is_enabled is True

    disabled = service.deactivate(
        source.code
    )

    assert disabled.is_enabled is False


def test_database_source_not_found(
    database_session,
):

    service = SourceRegistryService(
        database_session
    )

    with pytest.raises(SourceNotFoundError):

        service.get_source(
            f"missing_{uuid4().hex}"
        )