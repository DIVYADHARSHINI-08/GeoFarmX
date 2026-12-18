from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from pydantic import ValidationError

from app.services.farm_profile.profile_contract import (
    EXPECTED_SECTIONS,
    ProfileIdentity,
    ProfileObservationEvidence,
    ProfileSection,
    UnifiedFarmProfileDraft,
)


NOW = datetime(
    2026, 12, 18, 17, 0,
    tzinfo=timezone.utc,
)

BOUNDARY_ID = uuid4()


def identity(**overrides):

    values = {
        "farm_id": uuid4(),
        "field_id": uuid4(),
        "field_boundary_id": BOUNDARY_ID,
        "boundary_version": 1,
        "geometry_sha256": "a" * 64,
        "area_m2": 1210833.87,
    }

    values.update(overrides)

    return ProfileIdentity(**values)


def evidence(**overrides):

    values = {
        "observation_id": uuid4(),
        "field_boundary_id": BOUNDARY_ID,
        "acquisition_id": uuid4(),
        "source_code": "soilgrids_global",
        "variable_code": "phh2o",
        "evidence_type": "model_prediction",
        "temporal_kind": "static",
        "spatial_support": "grid_cell",
        "value_status": "present",
        "quality_status": "warning",
        "disposition": "usable",
        "available_at": NOW - timedelta(days=1),
        "unit": "pH",
    }

    values.update(overrides)

    return ProfileObservationEvidence(**values)


def empty_sections():

    return [
        ProfileSection(
            name=name,
            status="not_evaluated",
            limitations=[
                "Evidence selection has not been performed."
            ],
        )
        for name in EXPECTED_SECTIONS
    ]


def draft(*custom_sections):

    replacements = {
        section.name: section
        for section in custom_sections
    }

    sections = [
        replacements.get(
            section.name,
            section,
        )
        for section in empty_sections()
    ]

    return UnifiedFarmProfileDraft(
        identity=identity(),
        as_of=NOW,
        sections=sections,
    )


def soil_section(item):

    return ProfileSection(
        name="soil",
        status="available",
        observations=[item],
        data={"phh2o": 6.7},
        limitations=[
            "Model-derived soil grid estimate."
        ],
    )


def test_valid_profile_contract():

    result = draft(
        soil_section(evidence())
    )

    assert len(result.sections) == 8

    assert result.schema_version == (
        "unified_farm_profile_v1"
    )


def test_positive_boundary_area_required():

    with pytest.raises(ValidationError):

        identity(area_m2=0)


def test_boundary_version_required():

    with pytest.raises(ValidationError):

        identity(boundary_version=0)


def test_geometry_checksum_required():

    with pytest.raises(ValidationError):

        identity(geometry_sha256="invalid")


def test_missing_section_rejected():

    with pytest.raises(ValidationError):

        UnifiedFarmProfileDraft(
            identity=identity(),
            as_of=NOW,
            sections=empty_sections()[:-1],
        )


def test_duplicate_section_rejected():

    sections = empty_sections()

    sections[-1] = sections[0]

    with pytest.raises(ValidationError):

        UnifiedFarmProfileDraft(
            identity=identity(),
            as_of=NOW,
            sections=sections,
        )


def test_cross_boundary_evidence_rejected():

    item = evidence(
        field_boundary_id=uuid4()
    )

    with pytest.raises(ValidationError):

        draft(soil_section(item))


def test_duplicate_observation_rejected():

    item = evidence()

    with pytest.raises(ValidationError):

        ProfileSection(
            name="soil",
            status="available",
            observations=[item, item],
        )


def test_duplicate_cross_section_evidence_rejected():

    item = evidence()

    first = soil_section(item)

    second = ProfileSection(
        name="terrain",
        status="available",
        observations=[item],
    )

    with pytest.raises(ValidationError):

        draft(first, second)


def test_missing_value_cannot_be_usable():

    with pytest.raises(ValidationError):

        evidence(
            value_status="missing",
        )


def test_poor_quality_cannot_be_usable():

    with pytest.raises(ValidationError):

        evidence(
            quality_status="poor",
        )


def test_unknown_quality_cannot_be_usable():

    with pytest.raises(ValidationError):

        evidence(
            quality_status="unknown",
        )


def test_missing_evidence_preserved():

    item = evidence(
        value_status="missing",
        quality_status="poor",
        disposition="missing",
        reason="Provider returned no value.",
    )

    section = ProfileSection(
        name="soil",
        status="no_data",
        observations=[item],
        limitations=[
            "No usable soil observation."
        ],
    )

    result = draft(section)

    assert (
        result.quality_summary()[
            "missing_observation_count"
        ]
        == 1
    )


def test_nonusable_evidence_requires_reason():

    with pytest.raises(ValidationError):

        evidence(
            disposition="reference_only",
        )


def test_static_evidence_cannot_have_timestamps():

    with pytest.raises(ValidationError):

        evidence(
            valid_from=NOW,
            valid_to=NOW,
        )


def test_temporal_evidence_requires_interval():

    with pytest.raises(ValidationError):

        evidence(
            temporal_kind="observation",
        )


def test_naive_availability_timestamp_rejected():

    with pytest.raises(ValidationError):

        evidence(
            available_at=NOW.replace(
                tzinfo=None
            )
        )


def test_future_acquisition_rejected():

    item = evidence(
        available_at=NOW + timedelta(hours=1)
    )

    with pytest.raises(ValidationError):

        draft(soil_section(item))


def test_future_observation_rejected():

    item = evidence(
        temporal_kind="observation",
        valid_from=NOW,
        valid_to=NOW + timedelta(hours=1),
    )

    with pytest.raises(ValidationError):

        draft(soil_section(item))


def test_forecast_without_issue_time_rejected():

    with pytest.raises(ValidationError):

        evidence(
            temporal_kind="forecast",
            valid_from=NOW,
            valid_to=NOW + timedelta(hours=2),
        )


def test_expired_forecast_cannot_be_usable():

    item = evidence(
        source_code="open_meteo_forecast",
        variable_code="temperature_2m",
        temporal_kind="forecast",
        issued_at=NOW - timedelta(days=2),
        valid_from=NOW - timedelta(days=1),
        valid_to=NOW - timedelta(hours=1),
    )

    section = ProfileSection(
        name="weather",
        status="available",
        observations=[item],
    )

    with pytest.raises(ValidationError):

        draft(section)


def test_expired_forecast_reference_preserved():

    item = evidence(
        source_code="open_meteo_forecast",
        variable_code="temperature_2m",
        temporal_kind="forecast",
        valid_from=NOW - timedelta(days=1),
        valid_to=NOW - timedelta(hours=1),
        disposition="reference_only",
        reason="Historical forecast period expired.",
    )

    section = ProfileSection(
        name="weather",
        status="stale",
        observations=[item],
        limitations=[
            "No current weather forecast."
        ],
    )

    result = draft(section)

    assert (
        result.quality_summary()[
            "reference_only_observation_count"
        ]
        == 1
    )


def test_valid_future_forecast_accepted():

    item = evidence(
        source_code="open_meteo_forecast",
        variable_code="temperature_2m",
        temporal_kind="forecast",
        issued_at=NOW - timedelta(hours=2),
        available_at=NOW - timedelta(hours=1),
        valid_from=NOW,
        valid_to=NOW + timedelta(hours=3),
    )

    result = draft(
        ProfileSection(
            name="weather",
            status="available",
            observations=[item],
        )
    )

    assert (
        result.quality_summary()[
            "usable_observation_count"
        ]
        == 1
    )


def test_available_section_requires_evidence():

    with pytest.raises(ValidationError):

        ProfileSection(
            name="soil",
            status="available",
        )


def test_unavailable_section_requires_limitations():

    with pytest.raises(ValidationError):

        ProfileSection(
            name="soil",
            status="no_data",
        )


def test_stale_section_cannot_have_usable_evidence():

    with pytest.raises(ValidationError):

        ProfileSection(
            name="weather",
            status="stale",
            observations=[evidence()],
            limitations=["Forecast expired."],
        )


def test_zero_values_preserved():

    result = draft(
        ProfileSection(
            name="climate",
            status="available",
            observations=[evidence()],
            data={
                "rainfall_mm": 0.0
            },
        )
    )

    payload = result.storage_payload()

    assert (
        payload["environmental_summary"]
        ["climate"]["data"]["rainfall_mm"]
        == 0.0
    )


def test_snapshot_storage_structure():

    result = draft(
        soil_section(evidence())
    )

    payload = result.storage_payload()

    assert "location_context" in payload

    assert "agricultural_context" in payload

    assert "environmental_summary" in payload

    assert "quality_summary" in payload

    assert (
        payload["field_boundary_id"]
        == BOUNDARY_ID
    )


def test_profile_snapshot_does_not_duplicate_raw_observations():

    result = draft(
        soil_section(evidence())
    )

    payload = result.storage_payload()

    soil = payload[
        "environmental_summary"
    ]["soil"]

    assert "observations" not in soil

    assert (
        soil["evidence_counts"]["linked"]
        == 1
    )


def test_quality_summary_is_not_decision_readiness():

    result = draft(
        soil_section(evidence())
    )

    quality = result.quality_summary()

    assert quality[
        "decision_readiness_assessed"
    ] is False

    assert quality[
        "linked_observation_count"
    ] == 1

    assert quality[
        "usable_observation_count"
    ] == 1
