
"""
Tests for GeoFarmX hierarchical administrative resolution.
"""

from copy import deepcopy
from uuid import uuid4

import pytest

from app.services.administrative.database_region_resolver import (
    resolve_hierarchy,
)


@pytest.fixture
def hierarchy():

    source_id = uuid4()

    country_id = uuid4()

    state_id = uuid4()

    district_id = uuid4()

    base = {

        "source_id": source_id,

        "source_code": "synthetic_test",

        "country_code": "ZZ",

        "provider": "Synthetic test provider",

        "bundle_version": "synthetic_v1",

        "license_name": "Synthetic test data",

        "metadata_url": None,

        "is_synthetic": True,

        "can_resolve": True,

        "covers_field": True,

        "sha256": "a" * 64,
    }

    return [

        {
            **base,
            "admin_level": 0,
            "dataset_id": uuid4(),
            "admin_boundary_id": country_id,
            "parent_boundary_id": None,
            "feature_code": "test:country",
            "name": "Test Country",
            "dataset_name": "Synthetic ADM0",
        },

        {
            **base,
            "admin_level": 1,
            "dataset_id": uuid4(),
            "admin_boundary_id": state_id,
            "parent_boundary_id": country_id,
            "feature_code": "test:state",
            "name": "Test State",
            "dataset_name": "Synthetic ADM1",
        },

        {
            **base,
            "admin_level": 2,
            "dataset_id": uuid4(),
            "admin_boundary_id": district_id,
            "parent_boundary_id": state_id,
            "feature_code": "test:district",
            "name": "Test District",
            "dataset_name": "Synthetic ADM2",
        },
    ]


def test_no_eligible_datasets():

    context = resolve_hierarchy(
        eligible_datasets=[],
        candidates=[],
    )

    assert context.status == "not_configured"

    assert context.region is None


def test_outside_available_coverage(hierarchy):

    context = resolve_hierarchy(
        eligible_datasets=hierarchy,
        candidates=[],
    )

    assert context.status == "unresolved"

    assert context.reason == (
        "outside_available_coverage"
    )


def test_complete_hierarchy_resolution(hierarchy):

    context = resolve_hierarchy(
        eligible_datasets=hierarchy,
        candidates=hierarchy,
    )

    assert context.status == "resolved"

    assert context.region.country == "Test Country"

    assert context.region.state == "Test State"

    assert context.region.district == "Test District"

    assert context.resolved_level == 2

    assert len(context.level_sources) == 3

    assert context.source.is_synthetic is True


def test_multiple_district_candidates(hierarchy):

    candidates = deepcopy(hierarchy)

    another_district = {
        **candidates[2],
        "admin_boundary_id": uuid4(),
        "name": "Another Test District",
        "feature_code": "test:another-district",
    }

    candidates.append(another_district)

    context = resolve_hierarchy(
        eligible_datasets=hierarchy,
        candidates=candidates,
    )

    assert context.status == "ambiguous"

    assert context.candidate_count == 2

    assert context.resolved_level == 1

    assert context.region.district is None


def test_missing_district_coverage(hierarchy):

    context = resolve_hierarchy(
        eligible_datasets=hierarchy,
        candidates=hierarchy[:2],
    )

    assert context.status == "unresolved"

    assert context.reason == "missing_adm2_coverage"

    assert context.region.state == "Test State"

    assert context.region.district is None


def test_incomplete_whole_field_coverage(hierarchy):

    candidates = deepcopy(hierarchy)

    candidates[2]["covers_field"] = False

    context = resolve_hierarchy(
        eligible_datasets=hierarchy,
        candidates=candidates,
    )

    assert context.status == "unresolved"

    assert context.reason == (
        "incomplete_adm2_coverage"
    )

    assert context.region.district is None


def test_restricted_district_is_not_resolved(hierarchy):

    candidates = deepcopy(hierarchy)

    candidates[2]["can_resolve"] = False

    context = resolve_hierarchy(
        eligible_datasets=hierarchy,
        candidates=candidates,
    )

    assert context.status == "unresolved"

    assert context.reason == (
        "restricted_adm2_feature"
    )

    assert context.region.district is None


def test_incorrect_parent_rejected(hierarchy):

    candidates = deepcopy(hierarchy)

    candidates[2]["parent_boundary_id"] = uuid4()

    context = resolve_hierarchy(
        eligible_datasets=hierarchy,
        candidates=candidates,
    )

    assert context.status == "unresolved"

    assert context.reason == (
        "adm2_parent_mismatch"
    )


def test_mixed_dataset_versions_rejected(hierarchy):

    candidates = deepcopy(hierarchy)

    candidates[2]["bundle_version"] = "different_v2"

    context = resolve_hierarchy(
        eligible_datasets=hierarchy,
        candidates=candidates,
    )

    assert context.status == "unresolved"

    assert context.reason == (
        "dataset_hierarchy_mismatch"
    )


def test_dataset_eligibility_change_rejected(hierarchy):

    candidates = deepcopy(hierarchy)

    candidates[2]["dataset_id"] = uuid4()

    context = resolve_hierarchy(
        eligible_datasets=hierarchy,
        candidates=candidates,
    )

    assert context.status == "unresolved"

    assert context.reason == (
        "dataset_eligibility_changed"
    )

    assert context.region is None
