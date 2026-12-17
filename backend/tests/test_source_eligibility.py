"""
Tests for GeoFarmX dataset eligibility filtering.
"""

from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.models.data_source import DataSource

from app.schemas.source_discovery import (
    DiscoveredVariable,
)

from app.services.source_registry.eligibility import (
    evaluate_source_eligibility,
)

from app.services.source_registry.variable_matcher import (
    VariableMatchResult,
)


def make_source(**overrides):

    values = {
        "id": uuid4(),
        "code": "test_weather_source",
        "provider": "Test Provider",
        "dataset_name": "Test Weather Dataset",
        "category": "weather",
        "coverage_scope": "global",
        "access_method": "api",
        "access_status": "available",
        "license_status": "permitted",
        "license_identifier": "Test licence",
        "license_checked_at": datetime.now(
            timezone.utc
        ),
        "is_enabled": True,
        "priority": 10,
    }

    values.update(overrides)

    return DataSource(**values)


def matching_variables(
    *,
    partial=False,
):

    return VariableMatchResult(
        matched_variables=[
            DiscoveredVariable(
                id=uuid4(),
                code="temperature_2m",
                display_name="Air temperature",
                provider_variable_name="temperature_2m",
                native_unit="degC",
                canonical_unit="degC",
                data_kind="numeric",
                evidence_type="model_prediction",
            )
        ],
        missing_variable_codes=(
            ["soil_ph"]
            if partial
            else []
        ),
    )


def evaluate(
    source,
    *,
    coverage="registry_scope_match",
    variables=None,
    categories=None,
):

    return evaluate_source_eligibility(
        source=source,
        coverage_status=coverage,
        variable_match=(
            variables
            if variables is not None
            else matching_variables()
        ),
        requested_categories=categories,
    )


def test_eligible_source():

    result = evaluate(
        make_source(),
    )

    assert result.is_eligible

    assert result.status == (
        "eligible_candidate"
    )

    assert result.exclusion_reasons == ()


def test_disabled_source_excluded():

    result = evaluate(
        make_source(
            is_enabled=False,
        )
    )

    assert not result.is_eligible

    assert "source_disabled" in (
        result.exclusion_reasons
    )


@pytest.mark.parametrize(
    "access_status",
    [
        "unknown",
        "unavailable",
    ],
)
def test_unverified_access_excluded(
    access_status,
):

    result = evaluate(
        make_source(
            access_status=access_status,
        )
    )

    assert "access_not_verified" in (
        result.exclusion_reasons
    )


@pytest.mark.parametrize(
    "license_status",
    [
        "unknown",
        "restricted",
        "prohibited",
    ],
)
def test_unpermitted_license_excluded(
    license_status,
):

    result = evaluate(
        make_source(
            license_status=license_status,
        )
    )

    assert "license_not_permitted" in (
        result.exclusion_reasons
    )


def test_missing_license_identifier():

    result = evaluate(
        make_source(
            license_identifier=None,
        )
    )

    assert "license_verification_missing" in (
        result.exclusion_reasons
    )


def test_blank_license_identifier():

    result = evaluate(
        make_source(
            license_identifier="   ",
        )
    )

    assert "license_verification_missing" in (
        result.exclusion_reasons
    )


def test_missing_license_verification_date():

    result = evaluate(
        make_source(
            license_checked_at=None,
        )
    )

    assert "license_verification_missing" in (
        result.exclusion_reasons
    )


def test_outside_coverage_excluded():

    result = evaluate(
        make_source(),
        coverage="outside_coverage",
    )

    assert "outside_coverage" in (
        result.exclusion_reasons
    )


def test_unverified_coverage_excluded():

    result = evaluate(
        make_source(),
        coverage="unverified",
    )

    assert "coverage_unverified" in (
        result.exclusion_reasons
    )


def test_matching_category():

    result = evaluate(
        make_source(),
        categories=[
            "weather",
            "climate",
        ],
    )

    assert result.is_eligible


def test_nonmatching_category():

    result = evaluate(
        make_source(),
        categories=[
            "soil",
        ],
    )

    assert "category_not_requested" in (
        result.exclusion_reasons
    )


def test_no_matching_variables():

    variables = VariableMatchResult(
        matched_variables=[],
        missing_variable_codes=[
            "soil_ph",
        ],
    )

    result = evaluate(
        make_source(),
        variables=variables,
    )

    assert "no_matching_variables" in (
        result.exclusion_reasons
    )


def test_partial_variable_match_is_eligible():

    result = evaluate(
        make_source(),
        variables=matching_variables(
            partial=True,
        ),
    )

    assert result.is_eligible


def test_all_exclusion_reasons_preserved():

    source = make_source(
        is_enabled=False,
        access_status="unknown",
        license_status="unknown",
        license_identifier=None,
        license_checked_at=None,
    )

    variables = VariableMatchResult(
        matched_variables=[],
        missing_variable_codes=[
            "soil_ph",
        ],
    )

    result = evaluate(
        source,
        coverage="unverified",
        variables=variables,
        categories=["soil"],
    )

    assert not result.is_eligible

    assert result.status == "excluded"

    assert set(
        result.exclusion_reasons
    ) == {
        "source_disabled",
        "access_not_verified",
        "license_not_permitted",
        "license_verification_missing",
        "coverage_unverified",
        "category_not_requested",
        "no_matching_variables",
    }


def test_eligibility_does_not_modify_source():

    source = make_source(
        is_enabled=False,
    )

    result = evaluate(
        source,
    )

    assert not result.is_eligible

    assert source.is_enabled is False

    assert source.access_status == "available"

    assert source.license_status == "permitted"