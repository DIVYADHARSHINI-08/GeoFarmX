"""Evidence-driven readiness assessment for analytical services."""

from math import isfinite

from app.services.farm_profile.profile_contract import (
    UnifiedFarmProfileDraft,
)

from app.services.geo_decision.readiness_contract import (
    DecisionReadinessReport,
    ReadinessCheck,
    ServiceReadiness,
)


SOIL_VARIABLES = {
    "clay",
    "sand",
    "silt",
    "phh2o",
    "soc",
    "nitrogen",
}


TERRAIN_VARIABLES = {
    "elevation",
    "slope",
    "aspect",
}


CLIMATE_VARIABLES = {
    "temperature_2m_min",
    "temperature_2m_mean",
    "temperature_2m_max",
    "rain_sum",
    "precipitation_sum",
    "shortwave_radiation_sum",
    "wind_speed_10m_max",
}


def finite_number(value):

    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and isfinite(value)
    )


def usable_observations(section):

    return [
        item
        for item in section.observations
        if (
            item.disposition == "usable"
            and item.value_status == "present"
            and item.quality_status in (
                "good",
                "warning",
            )
        )
    ]


def make_check(
    code,
    available,
    observations=(),
    references=(),
    explanation="",
):

    return ReadinessCheck(
        code=code,
        status=(
            "available"
            if available
            else "missing"
        ),
        explanation=explanation,
        observation_ids=sorted(
            set(observations),
            key=str,
        ),
        context_reference_ids=sorted(
            set(references),
            key=str,
        ),
    )


def pending_check(code, explanation):

    return ReadinessCheck(
        code=code,
        status="not_evaluated",
        explanation=explanation,
        observation_ids=[],
        context_reference_ids=[],
    )


def gaez_check(section):

    data = section.data.get("gaez_suitability")

    scenarios = (
        data.get("scenarios", [])
        if isinstance(data, dict)
        else []
    )

    eligible = {
        str(item.observation_id): item

        for item in usable_observations(section)

        if (
            item.source_code == "fao_gaez_v5"
            and item.variable_code == "gaez_suitability_index"
            and item.evidence_type == "derived_indicator"
        )
    }

    selected = []

    if isinstance(scenarios, list):

        for scenario in scenarios:

            if not isinstance(scenario, dict):
                continue

            item = eligible.get(
                str(scenario.get("observation_id"))
            )

            value = scenario.get("suitability_index")

            coverage = scenario.get("valid_area_fraction")

            if (
                item is not None
                and finite_number(value)
                and 0 <= value <= 100
                and finite_number(coverage)
                and 0 < coverage <= 1
                and scenario.get(
                    "source_generation_pinned"
                ) is True
                and scenario.get(
                    "decision_readiness_assessed"
                ) is False
            ):

                selected.append(
                    item.observation_id
                )

    return make_check(
        code="regional_crop_suitability",
        available=bool(selected),
        observations=selected,
        explanation=(
            "Selected historical GAEZ scenarios provide "
            "regional suitability context, not field-level "
            "crop recommendations."

            if selected else

            "Usable selected GAEZ crop scenarios are unavailable."
        ),
    )


def static_check(section, required_variables):

    indicators = section.data.get("indicators", {})

    observations = {
        str(item.observation_id): item
        for item in usable_observations(section)
    }

    matched = {}

    if isinstance(indicators, dict):

        for variable in required_variables:

            indicator = indicators.get(variable)

            if not isinstance(indicator, dict):
                continue

            item = observations.get(
                str(indicator.get("observation_id"))
            )

            if (
                item is not None
                and item.variable_code == variable
                and finite_number(indicator.get("value"))
                and indicator.get("disposition") == "usable"
            ):

                matched[variable] = item.observation_id

    missing = sorted(
        required_variables - set(matched)
    )

    return make_check(
        code=f"{section.name}_indicators",
        available=not missing,
        observations=matched.values(),
        explanation=(
            "Required indicators are present in the "
            "screened profile snapshot."

            if not missing else

            "Missing usable indicators: "
            + ", ".join(missing)
        ),
    )


def cultivation_check(section):

    references = {
        str(item.reference_id): item.reference_id

        for item in section.context_references

        if item.reference_type == "cultivation_record"
    }

    records = section.data.get(
        "cultivation_records",
        [],
    )

    matched = []

    if isinstance(records, list):

        for record in records:

            if not isinstance(record, dict):
                continue

            reference = references.get(
                str(record.get("record_id"))
            )

            if (
                reference is not None
                and record.get("crop_code")
            ):

                matched.append(reference)

    return make_check(
        code="reported_cultivation_context",
        available=bool(matched),
        references=matched,
        explanation=(
            "User-reported cultivation records are available. "
            "Current crop stage is not inferred."

            if matched else

            "No identified cultivation records are available."
        ),
    )


def climate_check(section):

    data = section.data

    observations = [
        item

        for item in usable_observations(section)

        if (
            item.evidence_type == "reanalysis"
            and item.temporal_kind == "observation"
        )
    ]

    expected = data.get("expected_observation_count")

    valid = data.get("valid_observation_count")

    variables = {
        item.variable_code
        for item in observations
    }

    complete = (
        section.status == "available"
        and isinstance(expected, int)
        and not isinstance(expected, bool)
        and isinstance(valid, int)
        and not isinstance(valid, bool)
        and expected >= len(CLIMATE_VARIABLES)
        and expected == valid
        and valid == len(observations)
        and CLIMATE_VARIABLES <= variables
        and bool(data.get("selected_batch_id"))
        and isinstance(data.get("summary"), dict)
        and bool(data["summary"])
    )

    return make_check(
        code="complete_historical_climate",
        available=complete,
        observations=[
            item.observation_id
            for item in observations
        ],
        explanation=(
            "The screened historical reanalysis batch "
            "supports description of its recorded period."

            if complete else

            "A complete historical climate batch with "
            "the seven required variables is unavailable."
        ),
    )


def vegetation_check(section):

    eligible = {
        str(item.observation_id): item.observation_id

        for item in usable_observations(section)

        if item.source_code == "sentinel2_l2a"
    }

    history = section.data.get("history", [])

    matched = []

    if isinstance(history, list):

        for scene in history:

            if not isinstance(scene, dict):
                continue

            identifier = eligible.get(
                str(scene.get("observation_id"))
            )

            ndvi = scene.get("mean_ndvi")

            if (
                identifier is not None
                and scene.get("disposition") == "usable"
                and finite_number(ndvi)
                and -1 <= ndvi <= 1
            ):

                matched.append(identifier)

    return make_check(
        code="historical_vegetation_evidence",
        available=bool(matched),
        observations=matched,
        explanation=(
            "Historical NDVI evidence is available, "
            "but does not establish current crop condition."

            if matched else

            "No usable NDVI scene is available."
        ),
    )


def weather_check(section, as_of):

    observations = [

        item.observation_id

        for item in usable_observations(section)

        if (
            item.temporal_kind == "forecast"
            and item.issued_at is not None
            and item.issued_at <= as_of
            and item.valid_to is not None
            and item.valid_to > as_of
        )
    ]

    return make_check(
        code="forecast_at_profile_cutoff",
        available=bool(observations),
        observations=observations,
        explanation=(
            "Forecast evidence was valid at the saved "
            "profile cutoff, not necessarily at the present time."

            if observations else

            "No unexpired eligible forecast at the profile cutoff."
        ),
    )


def hydrology_check(section):

    references = [
        item.reference_id

        for item in section.context_references

        if item.reference_type == "hydrological_dataset"
    ]

    available = (
        section.status == "available"
        and bool(references)
    )

    return make_check(
        code="watershed_context",
        available=available,
        references=references,
        explanation=(
            "Governed watershed context is available. "
            "It does not establish irrigation water supply."

            if available else

            "Complete watershed context is unavailable."
        ),
    )


def location_check(section, identity):

    references = [
        item.reference_id

        for item in section.context_references

        if item.reference_type == "boundary_record" and item.reference_id == identity.field_boundary_id
    ]

    return make_check(
        code="registered_field_location",
        available=bool(references),
        references=references,
        explanation=(
            "The registered field boundary has an identified reference."

            if references else

            "Registered boundary reference is unavailable."
        ),
    )


def service(
    service_code,
    scope,
    checks,
    limitations,
):

    if checks[0].status != "available":

        status = "insufficient_data"

    elif all(
        check.status == "available"
        for check in checks
    ):

        status = "ready"

    else:

        status = "limited"

    return ServiceReadiness(
        service_code=service_code,
        analysis_scope=scope,
        status=status,
        checks=checks,
        limitations=limitations,
    )


def assess_profile_readiness(
    profile: UnifiedFarmProfileDraft,
):

    # Revalidate the supplied profile before evaluating it.

    profile = UnifiedFarmProfileDraft.model_validate(
        profile.model_dump()
    )

    sections = profile.section_map()

    location = location_check(sections["location"], profile.identity)

    gaez = gaez_check(
        sections["agricultural"]
    )

    cultivation = cultivation_check(
        sections["agricultural"]
    )

    soil = static_check(
        sections["soil"],
        SOIL_VARIABLES,
    )

    terrain = static_check(
        sections["terrain"],
        TERRAIN_VARIABLES,
    )

    climate = climate_check(
        sections["climate"]
    )

    vegetation = vegetation_check(
        sections["vegetation"]
    )

    weather = weather_check(
        sections["weather"],
        profile.as_of,
    )

    hydrology = hydrology_check(
        sections["hydrology"]
    )

    assessments = [

        service(
            "crop_suitability",
            "Evidence requirements for crop suitability analysis.",
            [
                gaez,
                location,
                soil,
                terrain,
                climate,
                cultivation,
                pending_check(
                    "crop_specific_requirements",
                    "Verified crop-specific agronomic "
                    "requirements are not yet evaluated.",
                ),
            ],
            [
                "Regional suitability scores are not "
                "field crop recommendations.",
                "No crop ranking has been generated.",
            ],
        ),

        service(
            "water",
            "Evidence requirements for field water intelligence.",
            [
                hydrology,
                location,
                soil,
                terrain,
                climate,
                cultivation,
                pending_check(
                    "actual_water_availability",
                    "Field water supply, irrigation requirements "
                    "and availability are not yet evaluated.",
                ),
            ],
            [
                "Watershed coverage does not measure available water.",
                "No irrigation quantity has been recommended.",
            ],
        ),

        service(
            "crop_health",
            "Evidence requirements for vegetation and crop health.",
            [
                vegetation,
                location,
                cultivation,
                pending_check(
                    "current_crop_health_baseline",
                    "Current crop stage and validated vegetation "
                    "stress thresholds are not yet evaluated.",
                ),
            ],
            [
                "NDVI is not a crop disease diagnosis.",
                "Historical scenes do not prove current crop condition.",
            ],
        ),

        service(
            "climate",
            "Descriptive analysis of the acquired historical period.",
            [
                climate,
                location,
            ],
            [
                "Reanalysis estimates are not field measurements.",
                "Readiness does not establish a long-term climate normal.",
                "No future climate prediction has been performed.",
            ],
        ),

        service(
            "risk",
            "Evidence requirements for environmental risk analysis.",
            [
                weather,
                location,
                terrain,
                hydrology,
                pending_check(
                    "hazard_specific_thresholds",
                    "Validated hazard-specific thresholds "
                    "are not yet evaluated.",
                ),
            ],
            [
                "Forecast evidence is evaluated at the snapshot cutoff.",
                "No flood, drought or crop loss prediction is issued.",
            ],
        ),

    ]

    return DecisionReadinessReport(
        identity=profile.identity,
        as_of=profile.as_of,
        assessments=assessments,
    )
