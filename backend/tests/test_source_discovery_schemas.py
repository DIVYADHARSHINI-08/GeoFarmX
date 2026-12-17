"""
Tests for GeoFarmX Source Discovery schemas.
"""

from uuid import uuid4

import pytest

from pydantic import ValidationError

from app.schemas.source_discovery import (
    SourceDiscoveryRequest,
    DiscoveryCoverage,
    DiscoveredVariable,
    SourceDiscoveryResponse,
)


def test_valid_discovery_request():

    request = SourceDiscoveryRequest(
        variable_codes=[
            "temperature_2m",
            "precipitation",
        ],
        categories=[
            "weather",
            "climate",
        ],
    )

    assert len(request.variable_codes) == 2

    assert request.categories == [
        "weather",
        "climate",
    ]


def test_variable_code_normalization():

    request = SourceDiscoveryRequest(
        variable_codes=[
            "  TEMPERATURE_2M  ",
        ],
    )

    assert request.variable_codes == [
        "temperature_2m"
    ]


def test_empty_variables_rejected():

    with pytest.raises(ValidationError):

        SourceDiscoveryRequest(
            variable_codes=[],
        )


def test_blank_variable_rejected():

    with pytest.raises(ValidationError):

        SourceDiscoveryRequest(
            variable_codes=["   "],
        )


def test_duplicate_variables_rejected():

    with pytest.raises(ValidationError):

        SourceDiscoveryRequest(
            variable_codes=[
                "temperature_2m",
                "TEMPERATURE_2M",
            ],
        )


def test_invalid_category_rejected():

    with pytest.raises(ValidationError):

        SourceDiscoveryRequest(
            variable_codes=["soil_ph"],
            categories=["invalid_category"],
        )


def test_duplicate_categories_rejected():

    with pytest.raises(ValidationError):

        SourceDiscoveryRequest(
            variable_codes=["soil_ph"],
            categories=[
                "soil",
                "soil",
            ],
        )


def test_excessive_variables_rejected():

    with pytest.raises(ValidationError):

        SourceDiscoveryRequest(
            variable_codes=[
                f"variable_{index}"
                for index in range(51)
            ],
        )


def test_untrusted_geographic_input_rejected():

    with pytest.raises(ValidationError):

        SourceDiscoveryRequest(
            variable_codes=["soil_ph"],
            country_code="IN",
        )


def test_global_coverage():

    coverage = DiscoveryCoverage(
        scope="global",
        match_status="registry_scope_match",
    )

    assert coverage.scope == "global"

    assert coverage.country_code is None


def test_invalid_country_code_rejected():

    with pytest.raises(ValidationError):

        DiscoveryCoverage(
            scope="country",
            country_code="IND",
            match_status="registry_scope_match",
        )


def test_invalid_coverage_scope_rejected():

    with pytest.raises(ValidationError):

        DiscoveryCoverage(
            scope="unknown",
            match_status="unverified",
        )


def test_unverified_regional_coverage():

    coverage = DiscoveryCoverage(
        scope="regional",
        country_code="IN",
        region_name="Tamil Nadu",
        match_status="unverified",
    )

    assert coverage.match_status == "unverified"


def test_valid_discovered_variable():

    variable = DiscoveredVariable(
        id=uuid4(),
        code="temperature_2m",
        display_name="Air temperature",
        native_unit="K",
        canonical_unit="degC",
        data_kind="numeric",
        evidence_type="reanalysis",
    )

    assert variable.native_unit == "K"

    assert variable.canonical_unit == "degC"

    assert variable.evidence_type == (
        "reanalysis"
    )


def test_invalid_evidence_type_rejected():

    with pytest.raises(ValidationError):

        DiscoveredVariable(
            id=uuid4(),
            code="soil_ph",
            display_name="Soil pH",
            data_kind="numeric",
            evidence_type="unsupported",
        )


def test_empty_discovery_response():

    response = SourceDiscoveryResponse(
        farm_id=uuid4(),
        field_id=uuid4(),
        boundary_id=uuid4(),
        boundary_version=1,
        administrative_context={
            "status": "not_configured",
            "reason": "no_eligible_datasets",
        },
        requested_variable_codes=[
            "soil_ph",
        ],
        unavailable_variable_codes=[
            "soil_ph",
        ],
    )

    assert response.eligible_sources == []

    assert response.excluded_sources == []

    assert response.unavailable_variable_codes == [
        "soil_ph"
    ]

    assert response.eligibility_method == (
        "registry_metadata_filtering"
    )

    assert not response.provider_availability_confirmed