"""Automated tests for GeoFarmX decision readiness."""

import json

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from pydantic import ValidationError

from app.services.farm_profile.profile_contract import (
    EXPECTED_SECTIONS,
    ProfileIdentity,
    ProfileObservationEvidence,
    ProfileContextReference,
    ProfileSection,
    UnifiedFarmProfileDraft,
)

from app.services.geo_decision.readiness_contract import (
    READINESS_VERSION,
    ReadinessCheck,
    ServiceReadiness,
)

from app.services.geo_decision.readiness_engine import (
    CLIMATE_VARIABLES,
    SOIL_VARIABLES,
    TERRAIN_VARIABLES,
    assess_profile_readiness,
)


CUTOFF = datetime(
    2025, 12, 31, 12, 0,
    tzinfo=timezone.utc,
)

BOUNDARY_ID = uuid4()


def make_identity():

    return ProfileIdentity(
        farm_id=uuid4(),
        field_id=uuid4(),
        field_boundary_id=BOUNDARY_ID,
        boundary_version=1,
        geometry_sha256="a" * 64,
        area_m2=10000,
    )


def make_observation(
    source_code,
    variable_code,
    evidence_type="derived_indicator",
    temporal_kind="observation",
    disposition="usable",
    **changes,
):

    parameters = {
        "observation_id": uuid4(),
        "field_boundary_id": BOUNDARY_ID,
        "acquisition_id": uuid4(),
        "source_code": source_code,
        "variable_code": variable_code,
        "evidence_type": evidence_type,
        "temporal_kind": temporal_kind,
        "spatial_support": "regional",
        "value_status": "present",
        "quality_status": "good",
        "disposition": disposition,
        "available_at": CUTOFF - timedelta(days=1),
        "valid_from": CUTOFF - timedelta(days=2),
        "valid_to": CUTOFF - timedelta(days=1),
        "issued_at": None,
        "unit": "1",
        "reason": (
            None if disposition == "usable"
            else "Synthetic test evidence restriction."
        ),
    }

    if temporal_kind == "static":

        parameters["valid_from"] = None
        parameters["valid_to"] = None

    if temporal_kind == "forecast":

        parameters["issued_at"] = (
            CUTOFF - timedelta(hours=1)
        )

        parameters["valid_from"] = CUTOFF

        parameters["valid_to"] = (
            CUTOFF + timedelta(hours=1)
        )

        parameters["evidence_type"] = "model_prediction"

    parameters.update(changes)

    return ProfileObservationEvidence(
        **parameters
    )


def make_location(reference_id=BOUNDARY_ID):

    return ProfileSection(
        name="location",
        status="available",
        data={"area_m2": 10000},
        context_references=[
            ProfileContextReference(
                reference_type="boundary_record",
                reference_id=reference_id,
            )
        ],
    )


def make_profile(**overrides):

    sections = []

    for name in EXPECTED_SECTIONS:

        if name in overrides:

            sections.append(overrides[name])

        elif name == "location":

            sections.append(make_location())

        else:

            sections.append(
                ProfileSection(
                    name=name,
                    status="no_data",
                    limitations=[
                        "No evidence available."
                    ],
                )
            )

    return UnifiedFarmProfileDraft(
        identity=make_identity(),
        as_of=CUTOFF,
        sections=sections,
    )


def make_agriculture(
    value=72.58,
    coverage=1.0,
    disposition="usable",
    source="fao_gaez_v5",
    **changes,
):

    observation = make_observation(
        source,
        "gaez_suitability_index",
        disposition=disposition,
        quality_status="warning",
    )

    scenario = {
        "observation_id": str(
            observation.observation_id
        ),
        "crop_code": "CSV",
        "suitability_index": value,
        "valid_area_fraction": coverage,
        "source_generation_pinned": True,
        "decision_readiness_assessed": False,
    }

    scenario.update(changes)

    return ProfileSection(
        name="agricultural",
        status="partial",
        observations=[observation],
        data={
            "gaez_suitability": {
                "scenarios": [scenario],
            },
            "cultivation_records": [],
        },
        limitations=[
            "Regional model evidence only."
        ],
    )


def make_static(name, variables):

    observations = []
    indicators = {}

    for variable in variables:

        observation = make_observation(
            (
                "soilgrids_global"
                if name == "soil"
                else "copernicus_dem_glo30"
            ),
            variable,
            temporal_kind="static",
        )

        observations.append(observation)

        indicators[variable] = {
            "observation_id": str(
                observation.observation_id
            ),
            "value": (
                0.0
                if variable in {"slope", "soc"}
                else 1.0
            ),
            "disposition": "usable",
        }

    return ProfileSection(
        name=name,
        status="available",
        observations=observations,
        data={"indicators": indicators},
    )


def make_climate(complete=True):

    observations = [

        make_observation(
            (
                "open_meteo_era5_land_daily"
                if variable.startswith(
                    "temperature_2m"
                )
                else "open_meteo_era5_daily"
            ),
            variable,
            evidence_type="reanalysis",
        )

        for variable in sorted(CLIMATE_VARIABLES)
    ]

    if not complete:
        observations.pop()

    return ProfileSection(
        name="climate",
        status=(
            "available" if complete else "partial"
        ),
        observations=observations,
        data={
            "selected_batch_id": str(uuid4()),
            "expected_observation_count": 7,
            "valid_observation_count": len(observations),
            "summary": {
                "synthetic_test_summary": True,
            },
        },
        limitations=[
            "Synthetic climate test evidence."
        ],
    )


def make_weather(expired=False):

    changes = {}

    if expired:

        changes = {
            "valid_from": CUTOFF - timedelta(hours=2),
            "valid_to": CUTOFF,
        }

    observation = make_observation(
        "open_meteo_forecast",
        "temperature_2m",
        temporal_kind="forecast",
        disposition=(
            "reference_only"
            if expired
            else "usable"
        ),
        **changes,
    )

    return ProfileSection(
        name="weather",
        status=(
            "stale" if expired else "available"
        ),
        observations=[observation],
        limitations=[
            "Forecast snapshot evidence."
        ],
    )


def make_vegetation():

    observation = make_observation(
        "sentinel2_l2a",
        "ndvi",
    )

    return ProfileSection(
        name="vegetation",
        status="available",
        observations=[observation],
        data={
            "history": [
                {
                    "observation_id": str(
                        observation.observation_id
                    ),
                    "mean_ndvi": 0.0,
                    "disposition": "usable",
                }
            ]
        },
    )


def make_hydrology():

    return ProfileSection(
        name="hydrology",
        status="available",
        context_references=[
            ProfileContextReference(
                reference_type="hydrological_dataset",
                reference_id=uuid4(),
                source_code="hydrobasins_global",
            )
        ],
    )


def get_service(report, code):

    return next(
        item
        for item in report.assessments
        if item.service_code == code
    )


def get_check(report, code, check):

    return next(
        item
        for item in get_service(report, code).checks
        if item.code == check
    )


def test_policy_version():

    report = assess_profile_readiness(
        make_profile()
    )

    assert report.policy_version == READINESS_VERSION


def test_exactly_five_services():

    report = assess_profile_readiness(
        make_profile()
    )

    assert len(report.assessments) == 5

    assert {
        item.service_code
        for item in report.assessments
    } == {
        "crop_suitability",
        "water",
        "crop_health",
        "climate",
        "risk",
    }


def test_empty_evidence_is_insufficient():

    report = assess_profile_readiness(
        make_profile()
    )

    assert all(
        item.status == "insufficient_data"
        for item in report.assessments
    )


def test_regional_gaez_evidence_is_limited():

    report = assess_profile_readiness(
        make_profile(
            agricultural=make_agriculture(),
        )
    )

    result = get_service(
        report,
        "crop_suitability",
    )

    assert result.status == "limited"
    assert result.checks[0].status == "available"
    assert len(result.checks[0].observation_ids) == 1


@pytest.mark.parametrize(
    "value",
    [0.0, 25.0, 100.0],
)
def test_valid_suitability_values(value):

    report = assess_profile_readiness(
        make_profile(
            agricultural=make_agriculture(
                value=value,
            )
        )
    )

    assert get_check(
        report,
        "crop_suitability",
        "regional_crop_suitability",
    ).status == "available"


@pytest.mark.parametrize(
    "value",
    [-1, 101, True, "72.58", None],
)
def test_invalid_suitability_values(value):

    report = assess_profile_readiness(
        make_profile(
            agricultural=make_agriculture(
                value=value,
            )
        )
    )

    assert get_service(
        report,
        "crop_suitability",
    ).status == "insufficient_data"


@pytest.mark.parametrize(
    "coverage",
    [0, -1, 1.01, True, None],
)
def test_invalid_coverage(coverage):

    report = assess_profile_readiness(
        make_profile(
            agricultural=make_agriculture(
                coverage=coverage,
            )
        )
    )

    assert get_service(
        report,
        "crop_suitability",
    ).status == "insufficient_data"


@pytest.mark.parametrize(
    "disposition",
    ["reference_only", "excluded"],
)
def test_nonusable_gaez_rejected(disposition):

    report = assess_profile_readiness(
        make_profile(
            agricultural=make_agriculture(
                disposition=disposition,
            )
        )
    )

    assert get_service(
        report,
        "crop_suitability",
    ).status == "insufficient_data"


def test_unverified_generation_rejected():

    report = assess_profile_readiness(
        make_profile(
            agricultural=make_agriculture(
                source_generation_pinned=False,
            )
        )
    )

    assert get_service(
        report,
        "crop_suitability",
    ).status == "insufficient_data"


def test_wrong_source_rejected():

    report = assess_profile_readiness(
        make_profile(
            agricultural=make_agriculture(
                source="unrelated_source",
            )
        )
    )

    assert get_service(
        report,
        "crop_suitability",
    ).status == "insufficient_data"


def test_unknown_gaez_observation_rejected():

    report = assess_profile_readiness(
        make_profile(
            agricultural=make_agriculture(
                observation_id=str(uuid4()),
            )
        )
    )

    assert get_service(
        report,
        "crop_suitability",
    ).status == "insufficient_data"


def test_unexpected_readiness_claim_rejected():

    report = assess_profile_readiness(
        make_profile(
            agricultural=make_agriculture(
                decision_readiness_assessed=True,
            )
        )
    )

    assert get_service(
        report,
        "crop_suitability",
    ).status == "insufficient_data"


def test_soil_zero_values_preserved():

    report = assess_profile_readiness(
        make_profile(
            soil=make_static(
                "soil",
                SOIL_VARIABLES,
            )
        )
    )

    check = get_check(
        report,
        "crop_suitability",
        "soil_indicators",
    )

    assert check.status == "available"
    assert len(check.observation_ids) == 6


def test_incomplete_soil_evidence():

    report = assess_profile_readiness(
        make_profile(
            soil=make_static(
                "soil",
                {"clay"},
            )
        )
    )

    check = get_check(
        report,
        "crop_suitability",
        "soil_indicators",
    )

    assert check.status == "missing"
    assert len(check.observation_ids) == 1


def test_terrain_zero_values_preserved():

    report = assess_profile_readiness(
        make_profile(
            terrain=make_static(
                "terrain",
                TERRAIN_VARIABLES,
            )
        )
    )

    assert get_check(
        report,
        "crop_suitability",
        "terrain_indicators",
    ).status == "available"


def test_complete_climate_ready_for_description():

    report = assess_profile_readiness(
        make_profile(
            climate=make_climate(),
        )
    )

    assert get_service(
        report,
        "climate",
    ).status == "ready"


def test_incomplete_climate_insufficient():

    report = assess_profile_readiness(
        make_profile(
            climate=make_climate(complete=False),
        )
    )

    assert get_service(
        report,
        "climate",
    ).status == "insufficient_data"


def test_climate_requires_registered_boundary():

    report = assess_profile_readiness(
        make_profile(
            climate=make_climate(),
            location=make_location(
                reference_id=uuid4(),
            ),
        )
    )

    assert get_service(
        report,
        "climate",
    ).status == "limited"

    assert get_check(
        report,
        "climate",
        "registered_field_location",
    ).status == "missing"


def test_expired_weather_rejected():

    report = assess_profile_readiness(
        make_profile(
            weather=make_weather(expired=True),
        )
    )

    assert get_service(
        report,
        "risk",
    ).status == "insufficient_data"


def test_valid_snapshot_forecast_is_limited():

    report = assess_profile_readiness(
        make_profile(
            weather=make_weather(),
        )
    )

    assert get_service(
        report,
        "risk",
    ).status == "limited"


def test_missing_forecast_issue_time_rejected():

    with pytest.raises(ValidationError):

        make_observation(
            "open_meteo_forecast",
            "temperature_2m",
            temporal_kind="forecast",
            issued_at=None,
        )


def test_historical_ndvi_does_not_establish_health():

    report = assess_profile_readiness(
        make_profile(
            vegetation=make_vegetation(),
        )
    )

    assert get_service(
        report,
        "crop_health",
    ).status == "limited"


def test_watershed_does_not_establish_water_supply():

    report = assess_profile_readiness(
        make_profile(
            hydrology=make_hydrology(),
        )
    )

    assert get_service(
        report,
        "water",
    ).status == "limited"

    assert get_check(
        report,
        "water",
        "actual_water_availability",
    ).status == "not_evaluated"


def test_cross_boundary_observation_rejected():

    profile = make_profile(
        agricultural=make_agriculture(),
    )

    section = profile.section_map()["agricultural"]

    section.observations[0] = (
        section.observations[0].model_copy(
            update={
                "field_boundary_id": uuid4(),
            }
        )
    )

    with pytest.raises(ValidationError):

        assess_profile_readiness(profile)


def test_duplicate_observations_rejected():

    profile = make_profile(
        agricultural=make_agriculture(),
    )

    section = profile.section_map()["agricultural"]

    section.observations.append(
        section.observations[0]
    )

    with pytest.raises(ValidationError):

        assess_profile_readiness(profile)


def test_future_available_evidence_rejected():

    profile = make_profile(
        agricultural=make_agriculture(),
    )

    section = profile.section_map()["agricultural"]

    section.observations[0] = (
        section.observations[0].model_copy(
            update={
                "available_at": (
                    CUTOFF + timedelta(days=1)
                ),
            }
        )
    )

    with pytest.raises(ValidationError):

        assess_profile_readiness(profile)


def test_available_check_requires_evidence():

    with pytest.raises(ValidationError):

        ReadinessCheck(
            code="invalid_check",
            status="available",
            explanation="No evidence.",
            observation_ids=[],
            context_reference_ids=[],
        )


def test_inconsistent_service_status_rejected():

    check = ReadinessCheck(
        code="missing_requirement",
        status="missing",
        explanation="Evidence is missing.",
        observation_ids=[],
        context_reference_ids=[],
    )

    with pytest.raises(ValidationError):

        ServiceReadiness(
            service_code="climate",
            analysis_scope="Historical climate.",
            status="ready",
            checks=[check],
            limitations=[],
        )


def test_no_unsupported_ready_decisions():

    report = assess_profile_readiness(
        make_profile(
            agricultural=make_agriculture(),
            soil=make_static(
                "soil",
                SOIL_VARIABLES,
            ),
            terrain=make_static(
                "terrain",
                TERRAIN_VARIABLES,
            ),
            climate=make_climate(),
            weather=make_weather(),
            vegetation=make_vegetation(),
            hydrology=make_hydrology(),
        )
    )

    for code in (
        "crop_suitability",
        "water",
        "crop_health",
        "risk",
    ):

        assert get_service(
            report,
            code,
        ).status == "limited"


def test_profile_snapshot_not_modified():

    profile = make_profile(
        agricultural=make_agriculture(),
    )

    before = profile.model_dump(mode="json")

    assess_profile_readiness(profile)

    assert profile.model_dump(mode="json") == before


def test_deterministic_readiness_results():

    profile = make_profile(
        agricultural=make_agriculture(),
        climate=make_climate(),
    )

    first = assess_profile_readiness(profile)

    second = assess_profile_readiness(profile)

    assert first.model_dump(
        mode="json"
    ) == second.model_dump(
        mode="json"
    )


def test_no_recommendations_or_predictions():

    report = assess_profile_readiness(
        make_profile()
    )

    assert report.decision_readiness_assessed is True

    assert report.crop_recommendations_generated is False

    assert report.prediction_performed is False

    assert report.external_acquisition_performed is False


def test_readiness_json_serializable():

    result = assess_profile_readiness(
        make_profile(
            agricultural=make_agriculture(),
        )
    )

    json.dumps(
        result.model_dump(mode="json"),
        allow_nan=False,
    )
