"""Automated validation of governed GAEZ profile fusion."""

from datetime import datetime, timedelta, timezone

from types import SimpleNamespace

from uuid import uuid4

import pytest

from app.services.farm_profile.evidence_selection import (
    SOURCE_SECTIONS,
    classify_evidence,
)

from app.services.farm_profile.agricultural_fusion import (
    summarize_agricultural_evidence,
    merge_agricultural_context,
)

from app.services.farm_profile.profile_contract import (
    ProfileIdentity,
    ProfileSection,
    ProfileContextReference,
)


NOW = datetime(
    2026, 12, 19,
    tzinfo=timezone.utc,
)

BOUNDARY_ID = uuid4()

GEOMETRY_SHA = "a" * 64


IDENTITY = ProfileIdentity(

    farm_id=uuid4(),

    field_id=uuid4(),

    field_boundary_id=BOUNDARY_ID,

    boundary_version=1,

    geometry_sha256=GEOMETRY_SHA,

    area_m2=1200000,

)


def make_item(

    crop="CSV",

    value=72.58,

    management="rainfed_low_input",

    period="2001-2020",

    finished_at=None,

    boundary_id=BOUNDARY_ID,

    missing=False,

    source_enabled=True,

    metadata_overrides=None,

    request_overrides=None,

):

    finished_at = finished_at or (
        NOW - timedelta(days=1)
    )

    first_year, last_year = map(
        int,
        period.split("-"),
    )

    start = datetime(
        first_year, 1, 1,
        tzinfo=timezone.utc,
    )

    end = datetime(

        last_year, 12, 31,

        23, 59, 59, 999999,

        tzinfo=timezone.utc,

    )

    source = SimpleNamespace(

        id=uuid4(),

        code="fao_gaez_v5",

        is_enabled=source_enabled,

        access_status="available",

        license_status="permitted",

        license_identifier="CC-BY-4.0",

        license_checked_at=(
            NOW - timedelta(days=2)
        ),

    )

    variable = SimpleNamespace(

        id=uuid4(),

        source_id=source.id,

        code="gaez_suitability_index",

        data_kind="numeric",

        evidence_type="derived_indicator",

        native_unit="1",

        canonical_unit="1",

        is_enabled=True,

    )

    request = {

        "crop_code": crop,

        "reference_period": period,

        "management": management,

        "climate_model": "AgERA5",

        "scenario": "historical",

        "geometry_sha256": GEOMETRY_SHA,

        "boundary_version": 1,

        "coordinate_sharing_confirmed": True,

    }

    request.update(
        request_overrides or {}
    )

    acquisition = SimpleNamespace(

        id=uuid4(),

        source_id=source.id,

        field_boundary_id=boundary_id,

        source_code_snapshot=source.code,

        provider_snapshot="FAO / IIASA",

        dataset_version_snapshot="5",

        license_identifier_snapshot="CC-BY-4.0",

        attribution_snapshot="Synthetic test evidence",

        payload_sha256="b" * 64,

        requested_start_at=start,

        requested_end_at=end,

        finished_at=finished_at,

        status=(
            "no_data"
            if missing
            else "succeeded"
        ),

        request_parameters=request,

    )

    metadata = {

        **request,

        "publishable": not missing,

        "analysis_status": (
            "no_data"
            if missing
            else "succeeded"
        ),

        "native_index_range": [0, 10000],

        "canonical_index_range": [0, 100],

        "native_to_canonical_factor": 0.01,

        "valid_area_fraction": 1.0,

        "minimum_valid_fraction": 0.8,

        "field_area_m2": 1200000,

        "native_cell_count": 4,

        "valid_cell_count": 4,

        "source_generation_pinned": True,

        "full_source_checksum_verified": False,

        "decision_readiness_assessed": False,

        "summary": {

            "weighted_index_0_100": value,

        },

    }

    metadata.update(
        metadata_overrides or {}
    )

    observation = SimpleNamespace(

        id=uuid4(),

        acquisition_id=acquisition.id,

        source_id=source.id,

        source_variable_id=variable.id,

        field_boundary_id=boundary_id,

        variable_code_snapshot=variable.code,

        data_kind="numeric",

        evidence_type="derived_indicator",

        numeric_value=(
            None
            if missing
            else value
        ),

        text_value=None,

        unit="1",

        value_status=(
            "missing"
            if missing
            else "present"
        ),

        quality_status=(
            "poor"
            if missing
            else "warning"
        ),

        quality_flags=[

            "regional_model_estimate",

            "not_crop_recommendation",

        ],

        temporal_kind="observation",

        spatial_support="field_aggregate",

        native_spatial_resolution="30 arc seconds",

        valid_from=start,

        valid_to=end,

        issued_at=None,

        created_at=finished_at,

        processing_version="gaez_processing_v1",

        processing_metadata=metadata,

    )

    return classify_evidence(

        observation,

        acquisition,

        source,

        variable,

        as_of=NOW,

    )


def summarize(*items):

    return summarize_agricultural_evidence(
        list(items),
        IDENTITY,
    )


def make_context():

    return ProfileSection(

        name="agricultural",

        status="partial",

        data={

            "evidence_type": "user_reported",

            "seasons": [
                {"name": "Recorded season"}
            ],

            "cultivation_records": [],

        },

        context_references=[

            ProfileContextReference(

                reference_type="growing_season",

                reference_id=uuid4(),

            )

        ],

        limitations=[

            "User-reported cultivation context."

        ],

    )


def test_gaez_source_mapping():

    assert (
        SOURCE_SECTIONS["fao_gaez_v5"]
        == "agricultural"
    )


def test_valid_regional_evidence():

    item = make_item()

    assert item.section == "agricultural"

    screened, data = summarize(item)

    assert len(screened) == 1

    assert data["selected_scenario_count"] == 1

    assert (
        data["scenarios"][0]["suitability_index"]
        == 72.58
    )


def test_legitimate_zero_preserved():

    _, data = summarize(
        make_item(value=0)
    )

    assert (
        data["scenarios"][0]["suitability_index"]
        == 0
    )


def test_quality_warning_preserved():

    _, data = summarize(make_item())

    assert (
        data["scenarios"][0]["quality_status"]
        == "warning"
    )


def test_latest_eligible_acquisition_selected():

    older = make_item(
        finished_at=NOW - timedelta(days=2)
    )

    newer = make_item(
        finished_at=NOW - timedelta(hours=1)
    )

    screened, data = summarize(
        older,
        newer,
    )

    assert len(screened) == 2

    assert data["selected_scenario_count"] == 1

    assert data["superseded_acquisition_count"] == 1

    assert (
        data["scenarios"][0]["acquisition_id"]
        == str(newer.acquisition.id)
    )

    assert data["evidence_counts"] == {

        "usable": 1,

        "reference_only": 1,

        "missing": 0,

        "excluded": 0,

    }


def test_different_crops_remain_independent():

    _, data = summarize(

        make_item(crop="CSV"),

        make_item(crop="SOY"),

        make_item(crop="ALF"),

    )

    assert data["selected_scenario_count"] == 3

    assert data["superseded_acquisition_count"] == 0


def test_different_management_scenarios_preserved():

    _, data = summarize(

        make_item(
            management="rainfed_low_input"
        ),

        make_item(
            management="rainfed_high_input"
        ),

    )

    assert data["selected_scenario_count"] == 2


def test_different_historical_periods_preserved():

    _, data = summarize(

        make_item(period="1981-2000"),

        make_item(period="2001-2020"),

    )

    assert data["selected_scenario_count"] == 2


def test_newer_missing_does_not_replace_eligible_evidence():

    older = make_item(
        finished_at=NOW - timedelta(days=2)
    )

    newer = make_item(

        missing=True,

        finished_at=NOW - timedelta(hours=1),

    )

    _, data = summarize(
        older,
        newer,
    )

    assert data["selected_scenario_count"] == 1

    assert data["evidence_counts"]["missing"] == 1

    assert (
        data["scenarios"][0]["acquisition_id"]
        == str(older.acquisition.id)
    )


def test_missing_evidence_remains_missing():

    _, data = summarize(
        make_item(missing=True)
    )

    assert data["selected_scenario_count"] == 0

    assert data["evidence_counts"]["missing"] == 1


def test_disabled_source_remains_excluded():

    item = make_item(
        source_enabled=False
    )

    _, data = summarize(item)

    assert data["selected_scenario_count"] == 0

    assert data["evidence_counts"]["excluded"] == 1


def test_future_acquisition_not_selected():

    item = make_item(

        finished_at=NOW + timedelta(days=1),

    )

    assert item is None


def test_cross_boundary_evidence_rejected():

    item = make_item(boundary_id=uuid4())

    with pytest.raises(
        ValueError,
        match="Cross-boundary",
    ):

        summarize(item)


@pytest.mark.parametrize(

    "metadata",

    [

        {"publishable": False},

        {"analysis_status": "no_data"},

        {"geometry_sha256": "c" * 64},

        {"valid_area_fraction": 0.5},

        {"valid_area_fraction": 1.1},

        {"valid_area_fraction": float("nan")},

        {"minimum_valid_fraction": 0.7},

        {"source_generation_pinned": False},

        {"full_source_checksum_verified": True},

        {"decision_readiness_assessed": True},

        {"canonical_index_range": [0, 10000]},

        {"native_index_range": [0, 100]},

        {"native_to_canonical_factor": 1.0},

        {"native_cell_count": 0},

        {"valid_cell_count": 5},

        {"field_area_m2": 0},

        {"crop_code": "SOY"},

        {"reference_period": "1981-2000"},

        {"management": "irrigated_low_input"},

        {
            "summary": {
                "weighted_index_0_100": 99.0
            }
        },

    ],

)

def test_inconsistent_metadata_withheld(metadata):

    item = make_item(
        metadata_overrides=metadata
    )

    screened, data = summarize(item)

    assert len(screened) == 1

    assert data["selected_scenario_count"] == 0

    assert data["evidence_counts"]["reference_only"] == 1


def test_coordinate_consent_provenance_required():

    item = make_item(

        request_overrides={

            "provider_coordinate_sharing_confirmed": False,

            "coordinate_sharing_confirmed": False,

        }

    )

    _, data = summarize(item)

    assert data["selected_scenario_count"] == 0


def test_out_of_range_index_withheld():

    _, data = summarize(
        make_item(value=101)
    )

    assert data["selected_scenario_count"] == 0


def test_missing_manifest_checksum_withheld():

    item = make_item()

    item.acquisition.payload_sha256 = None

    _, data = summarize(item)

    assert data["selected_scenario_count"] == 0


def test_historical_timestamp_mismatch_withheld():

    item = make_item()

    item.acquisition.requested_start_at += timedelta(
        days=1
    )

    _, data = summarize(item)

    assert data["selected_scenario_count"] == 0


def test_user_reported_context_preserved():

    context = make_context()

    merged = merge_agricultural_context(

        context,

        [make_item()],

        IDENTITY,

    )

    assert (
        merged.data["seasons"]
        == context.data["seasons"]
    )

    assert (
        merged.data["cultivation_records"]
        == context.data["cultivation_records"]
    )

    assert (
        merged.context_references
        == context.context_references
    )

    assert "gaez_suitability" in merged.data

    assert "gaez_suitability" not in context.data


def test_empty_agricultural_evidence():

    screened, data = summarize()

    assert screened == []

    assert data["selected_scenario_count"] == 0

    assert data["linked_observation_count"] == 0


def test_decision_readiness_not_assumed():

    _, data = summarize(make_item())

    assert (
        data["decision_readiness_assessed"]
        is False
    )

    assert (
        data["scenarios"][0][
            "decision_readiness_assessed"
        ]
        is False
    )


def test_all_original_observation_ids_preserved():

    first = make_item()

    second = make_item()

    third = make_item(crop="SOY")

    screened, data = summarize(
        first,
        second,
        third,
    )

    assert {

        item.reference.observation_id

        for item in screened

    } == {

        first.reference.observation_id,

        second.reference.observation_id,

        third.reference.observation_id,

    }

    assert data["linked_observation_count"] == 3


def test_no_crop_cultivation_inferred():

    context = make_context()

    merged = merge_agricultural_context(

        context,

        [make_item(crop="CSV")],

        IDENTITY,

    )

    assert merged.data["cultivation_records"] == []

    assert merged.status == "partial"
