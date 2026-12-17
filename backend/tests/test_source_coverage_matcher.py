"""
Tests for GeoFarmX geographic coverage matching.
"""

from uuid import uuid4

from app.schemas.location import AdministrativeContext

from app.services.source_registry.coverage_matcher import (
    get_confirmed_country_code,
    match_geographic_coverage,
)


def unresolved_context():

    return AdministrativeContext(
        status="not_configured",
        reason="no_eligible_datasets",
    )


def confirmed_context(
    country_code="IN",
    *,
    synthetic=False,
    partial=False,
):

    country_name = (
        "India"
        if country_code == "IN"
        else "France"
    )

    return AdministrativeContext(
        status=(
            "unresolved"
            if partial
            else "resolved"
        ),
        region={
            "country_code": country_code,
            "country": country_name,
            "state": None,
            "district": None,
        },
        resolved_level=0,
        reason=(
            "missing_adm1_coverage"
            if partial
            else None
        ),
        source={
            "provider": "Test Provider",
            "dataset_name": "Test Boundary Dataset",
            "version": "test-v1",
            "license": "Test licence",
            "is_synthetic": synthetic,
        },
        level_sources=[
            {
                "admin_level": 0,
                "dataset_id": uuid4(),
                "source_id": uuid4(),
                "boundary_id": uuid4(),
                "feature_code": country_code,
                "provider": "Test Provider",
                "dataset_name": "Test Boundary Dataset",
                "version": "test-v1",
                "license": "Test licence",
                "sha256": "a" * 64,
                "is_synthetic": synthetic,
            }
        ],
        candidate_count=1,
    )


def test_global_source_without_country():

    result = match_geographic_coverage(
        coverage_scope="global",
        country_code=None,
        region_name=None,
        context=unresolved_context(),
    )

    assert result == "registry_scope_match"


def test_global_source_with_country_context():

    result = match_geographic_coverage(
        coverage_scope="global",
        country_code=None,
        region_name=None,
        context=confirmed_context(),
    )

    assert result == "registry_scope_match"


def test_inconsistent_global_metadata():

    result = match_geographic_coverage(
        coverage_scope="global",
        country_code="IN",
        region_name=None,
        context=confirmed_context(),
    )

    assert result == "unverified"


def test_confirmed_country_code():

    assert get_confirmed_country_code(
        confirmed_context()
    ) == "IN"


def test_country_source_matches():

    result = match_geographic_coverage(
        coverage_scope="country",
        country_code="IN",
        region_name=None,
        context=confirmed_context(),
    )

    assert result == "registry_scope_match"


def test_country_source_does_not_match():

    result = match_geographic_coverage(
        coverage_scope="country",
        country_code="IN",
        region_name=None,
        context=confirmed_context("FR"),
    )

    assert result == "outside_coverage"


def test_country_source_without_location():

    result = match_geographic_coverage(
        coverage_scope="country",
        country_code="IN",
        region_name=None,
        context=unresolved_context(),
    )

    assert result == "unverified"


def test_partial_country_resolution():

    result = match_geographic_coverage(
        coverage_scope="country",
        country_code="IN",
        region_name=None,
        context=confirmed_context(
            partial=True,
        ),
    )

    assert result == "registry_scope_match"


def test_synthetic_country_not_accepted():

    result = match_geographic_coverage(
        coverage_scope="country",
        country_code="IN",
        region_name=None,
        context=confirmed_context(
            synthetic=True,
        ),
    )

    assert result == "unverified"


def test_missing_country_provenance():

    context = confirmed_context().model_copy(
        update={
            "level_sources": [],
        }
    )

    assert get_confirmed_country_code(
        context
    ) is None


def test_changed_dataset_eligibility():

    context = confirmed_context().model_copy(
        update={
            "status": "unresolved",
            "reason": "dataset_eligibility_changed",
        }
    )

    assert get_confirmed_country_code(
        context
    ) is None


def test_regional_source_same_country():

    result = match_geographic_coverage(
        coverage_scope="regional",
        country_code="IN",
        region_name="Tamil Nadu",
        context=confirmed_context(),
    )

    assert result == "unverified"


def test_regional_source_different_country():

    result = match_geographic_coverage(
        coverage_scope="regional",
        country_code="IN",
        region_name="Tamil Nadu",
        context=confirmed_context("FR"),
    )

    assert result == "outside_coverage"


def test_regional_source_without_context():

    result = match_geographic_coverage(
        coverage_scope="regional",
        country_code="IN",
        region_name="Tamil Nadu",
        context=unresolved_context(),
    )

    assert result == "unverified"


def test_regional_source_missing_region():

    result = match_geographic_coverage(
        coverage_scope="regional",
        country_code="IN",
        region_name=None,
        context=confirmed_context(),
    )

    assert result == "unverified"


def test_country_source_missing_country():

    result = match_geographic_coverage(
        coverage_scope="country",
        country_code=None,
        region_name=None,
        context=confirmed_context(),
    )

    assert result == "unverified"


def test_invalid_country_code():

    result = match_geographic_coverage(
        coverage_scope="country",
        country_code="IND",
        region_name=None,
        context=confirmed_context(),
    )

    assert result == "unverified"