import pytest

from pydantic import ValidationError

from app.services.source_registry import (
    SourceMetadata,
    RegistryStatus,
)

@pytest.fixture
def valid_source():
    return {
        "source_code": "synthetic_weather",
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
        "temporal_resolution": "hourly",
        "access_method": "api",
        "access_url": "https://example.com/weather",
    }

def test_create_valid_source(valid_source):

    source = SourceMetadata.model_validate(
        valid_source
    )

    assert source.source_code == (
        "synthetic_weather"
    )

    assert len(source.variables) == 2

def test_default_status_is_candidate(valid_source):

    source = SourceMetadata.model_validate(
        valid_source
    )

    assert source.status == (
        RegistryStatus.CANDIDATE
    )

def test_reject_invalid_source_code(valid_source):

    valid_source["source_code"] = (
        "INVALID SOURCE"
    )

    with pytest.raises(ValidationError):

        SourceMetadata.model_validate(
            valid_source
        )

def test_reject_invalid_category(valid_source):

    valid_source["category"] = "unknown"

    with pytest.raises(ValidationError):

        SourceMetadata.model_validate(
            valid_source
        )

def test_country_coverage(valid_source):

    valid_source["coverage"] = {
        "scope": "country",
        "country_codes": ["IN"],
    }

    source = SourceMetadata.model_validate(
        valid_source
    )

    assert source.coverage.country_codes == (
        "IN",
    )

def test_country_coverage_requires_country(
    valid_source,
):

    valid_source["coverage"] = {
        "scope": "country",
    }

    with pytest.raises(ValidationError):

        SourceMetadata.model_validate(
            valid_source
        )

def test_reject_invalid_country_code(valid_source):

    valid_source["coverage"] = {
        "scope": "country",
        "country_codes": ["INDIA"],
    }

    with pytest.raises(ValidationError):

        SourceMetadata.model_validate(
            valid_source
        )

def test_reject_invalid_spatial_extent(valid_source):

    valid_source["coverage"] = {
        "scope": "regional",
        "extent": {
            "west": 85,
            "south": 10,
            "east": 75,
            "north": 15,
        },
    }

    with pytest.raises(ValidationError):

        SourceMetadata.model_validate(
            valid_source
        )

def test_reject_duplicate_variables(valid_source):

    valid_source["variables"].append(
        valid_source["variables"][0]
    )

    with pytest.raises(ValidationError):

        SourceMetadata.model_validate(
            valid_source
        )

def test_numeric_variable_requires_unit(
    valid_source,
):

    del valid_source["variables"][0]["unit"]

    with pytest.raises(ValidationError):

        SourceMetadata.model_validate(
            valid_source
        )

def test_reject_invalid_resolution(valid_source):

    valid_source["spatial_resolution"] = {
        "value": -10,
        "unit": "m",
    }

    with pytest.raises(ValidationError):

        SourceMetadata.model_validate(
            valid_source
        )

def test_reject_embedded_credentials(valid_source):

    valid_source["access_url"] = (
        "https://demo:password@example.com/weather"
    )

    with pytest.raises(ValidationError):

        SourceMetadata.model_validate(
            valid_source
        )

def test_reject_unverified_active_source(
    valid_source,
):

    valid_source["status"] = "active"

    with pytest.raises(ValidationError):

        SourceMetadata.model_validate(
            valid_source
        )

def test_license_reference_is_required(
    valid_source,
):

    valid_source["license_status"] = "permitted"

    with pytest.raises(ValidationError):

        SourceMetadata.model_validate(
            valid_source
        )

def test_activate_verified_source(valid_source):

    valid_source.update({
        "status": "active",
        "access_status": "verified",
        "license_status": "permitted",
        "license_name": "Synthetic Test License",
        "license_url": (
            "https://example.com/license"
        ),
    })

    source = SourceMetadata.model_validate(
        valid_source
    )

    assert source.status == (
        RegistryStatus.ACTIVE
    )

def test_metadata_serialization(valid_source):

    source = SourceMetadata.model_validate(
        valid_source
    )

    result = source.model_dump(
        mode="json"
    )

    assert result["category"] == "weather"

    assert result["status"] == "candidate"

    assert result["access_status"] == (
        "unverified"
    )