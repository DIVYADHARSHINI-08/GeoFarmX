"""Consolidated, evidence-governed crop reference analysis."""

from math import isfinite, isclose
from types import SimpleNamespace

from app.models.crop import Crop

from app.models.data_acquisition import (
    DataAcquisition,
)

from app.models.environmental_observation import (
    EnvironmentalObservation,
)

from app.services.farm_profile.agricultural_fusion import (
    validated_scenario,
)

from app.services.geo_decision.profile_adapter import (
    restore_saved_profile,
)

from app.services.geo_decision.crop_requirements import (
    REQUIREMENTS_VERSION,
    get_crop_requirements,
)

from app.services.geo_decision.crop_profile_adapter import (
    extract_annual_rainfall,
)

from app.services.geo_decision.crop_constraints import (
    CropConstraintError,
    screen_annual_rainfall,
)

from sqlalchemy import select


ANALYSIS_VERSION = "crop_analysis_v1"


def require(condition, message):

    if not condition:

        raise CropConstraintError(message)


def finite_number(value):

    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and isfinite(value)
    )


def extract_regional_context(
    session,
    profile,
    crop_code,
):

    agriculture = next(
        section
        for section in profile.sections
        if section.name == "agricultural"
    )

    regional = agriculture.data.get(
        "gaez_suitability", {}
    )

    require(
        isinstance(regional, dict),
        "Invalid regional suitability snapshot.",
    )

    scenarios = regional.get("scenarios", [])

    require(
        isinstance(scenarios, list),
        "Invalid regional suitability scenarios.",
    )

    references = {
        str(item.observation_id): item

        for item in agriculture.observations

        if item.source_code == "fao_gaez_v5"

        and item.variable_code == "gaez_suitability_index"

        and item.disposition == "usable"
    }

    selected = []

    seen = set()
    seen_scenarios = set()

    for scenario in scenarios:

        require(
            isinstance(scenario, dict),
            "Invalid GAEZ scenario record.",
        )

        identifier = scenario.get(
            "observation_id"
        )

        require(
            isinstance(identifier, str)
            and identifier in references
            and identifier not in seen,
            "Invalid or duplicate GAEZ evidence identity.",
        )

        seen.add(identifier)


        reference = references[identifier]

        observation = session.get(
            EnvironmentalObservation,
            reference.observation_id,
        )

        acquisition = session.get(
            DataAcquisition,
            reference.acquisition_id,
        )

        require(
            observation is not None
            and acquisition is not None,
            "Regional evidence unavailable.",
        )

        require(
            observation.field_boundary_id
            == profile.identity.field_boundary_id,
            "Regional observation boundary mismatch.",
        )

        require(
            observation.acquisition_id
            == reference.acquisition_id,
            "Regional acquisition mismatch.",
        )

        require(
            observation.value_status == "present"
            and observation.quality_status
            == reference.quality_status
            and reference.available_at <= profile.as_of,
            "Regional evidence quality mismatch.",
        )

        key = validated_scenario(
            SimpleNamespace(
                reference=reference,
                observation=observation,
                acquisition=acquisition,
            ),
            profile.identity,
        )

        expected_key = (
            scenario.get("dataset_version"),
            scenario.get("crop_code"),
            scenario.get("reference_period"),
            scenario.get("management"),
            scenario.get("climate_model"),
            scenario.get("scenario"),
        )

        require(
            key is not None and key == expected_key,
            "Regional scientific scenario mismatch.",
        )

        require(
            key not in seen_scenarios,
            "Duplicate regional scientific scenario.",
        )

        seen_scenarios.add(key)

        value = scenario.get("suitability_index")

        require(
            finite_number(value)
            and 0 <= value <= 100
            and isclose(
                value,
                observation.numeric_value,
                rel_tol=1e-9,
                abs_tol=1e-9,
            ),
            "Regional suitability value mismatch.",
        )

        require(
            scenario.get("acquisition_id")
            == str(acquisition.id)
            and scenario.get("payload_sha256")
            == acquisition.payload_sha256,
            "Regional source provenance mismatch.",
        )

        require(
            scenario.get("source_code") == "fao_gaez_v5"
            and scenario.get("source_generation_pinned")
            is True
            and scenario.get("decision_readiness_assessed")
            is False,
            "Unsupported regional scientific assertion.",
        )

        fraction = scenario.get(
            "valid_area_fraction"
        )

        require(
            finite_number(fraction)
            and fraction
            == observation.processing_metadata.get(
                "valid_area_fraction"
            )
            and 0.8 <= fraction <= 1,
            "Regional coverage mismatch.",
        )

        if key[1] != crop_code:

            continue

        selected.append({
            "source_code": "fao_gaez_v5",

            "dataset_version": key[0],

            "crop_code": key[1],

            "reference_period": key[2],

            "management": key[3],

            "climate_model": key[4],

            "scenario": key[5],

            "suitability_index": float(value),

            "valid_area_fraction": fraction,

            "quality_status": reference.quality_status,

            "observation_id": identifier,

            "acquisition_id": str(acquisition.id),

            "payload_sha256": acquisition.payload_sha256,

            "source_generation_pinned": True,

            "full_source_checksum_verified": False,

            "attribution": acquisition.attribution_snapshot,

            "license_identifier":
                acquisition.license_identifier_snapshot,
        })

    require(
        seen == set(references),
        "Regional scenario collection mismatch.",
    )

    selected.sort(
        key=lambda item: (
            item["reference_period"],
            item["management"],
            item["observation_id"],
        )
    )

    return {
        "status": (
            "available"
            if selected else "insufficient_data"
        ),

        "scenarios": selected,

        "limitation": (
            "Historical regional agro-ecological context. "
            "Not a direct field measurement, independent "
            "validation or crop recommendation."
        ),
    }


def withheld_constraint(
    profile,
    section_name,
    variable_code,
    requirement,
    explanation,
):

    section = next(
        item
        for item in profile.sections
        if item.name == section_name
    )

    available = [

        item

        for item in section.observations

        if item.variable_code == variable_code

        and item.disposition == "usable"

        and item.value_status == "present"

        and item.quality_status in ("good", "warning")

    ]

    return {
        "variable": requirement.variable,

        "unit": requirement.unit,

        "status": (
            "not_evaluated"
            if available else "insufficient_data"
        ),

        "evaluated_value": None,

        "available_observation_count": len(available),

        "comparison_evidence_ids": [],

        "reference": {
            "absolute_min": requirement.absolute_min,
            "optimal_min": requirement.optimal_min,
            "optimal_max": requirement.optimal_max,
            "absolute_max": requirement.absolute_max,
        },

        "limitation": explanation,
    }


def analyze_saved_crop(
    session,
    stored_profile,
    crop_code,
    year,
):

    crop = get_crop_requirements(crop_code)

    catalogue_crop = session.scalar(
        select(Crop).where(
            Crop.code == crop_code,
            Crop.is_active.is_(True),
        )
    )

    require(
        catalogue_crop is not None
        and catalogue_crop.common_name == crop.common_name,
        "Verified active crop catalogue entry unavailable.",
    )

    profile = restore_saved_profile(
        session,
        stored_profile,
    )

    evidence = extract_annual_rainfall(
        session,
        profile,
        year,
    )

    rainfall = screen_annual_rainfall(
        crop_code,
        evidence["observations"],
        year,
    )

    rainfall["evidence_provenance"] = {
        "source_code": evidence["source_code"],
        "acquisition_id": evidence["acquisition_id"],
        "timezone": evidence["timezone"],
        "observation_ids": evidence["observation_ids"],
        "observation_count": len(
            evidence["observation_ids"]
        ),
    }

    requirements = {
        item.variable: item
        for item in crop.requirements
    }

    temperature = withheld_constraint(
        profile,
        "climate",
        "temperature_2m_mean",
        requirements["temperature"],
        "Growing-condition temperature statistic and "
        "crop-season applicability require verification. "
        "Annual mean temperature is not substituted.",
    )

    soil = withheld_constraint(
        profile,
        "soil",
        "phh2o",
        requirements["soil_ph"],
        "Soil measurement method, depth, uncertainty "
        "and spatial compatibility require verification.",
    )

    regional = extract_regional_context(
        session,
        profile,
        crop.gaez_crop_code,
    )

    evaluated = int(
        rainfall["status"] != "insufficient_data"
    )

    return {
        "analysis_version": ANALYSIS_VERSION,

        "requirements_version": REQUIREMENTS_VERSION,

        "profile_id": str(stored_profile.id),

        "profile_version": stored_profile.version,

        "profile_cutoff": profile.as_of.isoformat(),

        "field_boundary_id": str(
            profile.identity.field_boundary_id
        ),

        "boundary_version":
            profile.identity.boundary_version,

        "crop_id": str(catalogue_crop.id),

        "crop_code": crop.crop_code,

        "gaez_crop_code": crop.gaez_crop_code,

        "common_name": crop.common_name,

        "scientific_name": crop.scientific_name,

        "reference_source_url": crop.source_url,

        "assessment_year": year,

        "analysis_status": (
            "partial"
            if evaluated or regional["scenarios"]
            else "insufficient_data"
        ),

        "regional_context": regional,

        "constraints": {
            "annual_rainfall": rainfall,
            "temperature": temperature,
            "soil_ph": soil,
        },

        "evaluated_constraint_count": evaluated,

        "registered_constraint_count": 3,

        "overall_suitability": "not_assessed",

        "suitability_score": None,

        "rank": None,

        "actual_crop_inferred": False,

        "prediction_performed": False,

        "recommendation_generated": False,

        "external_acquisition_performed": False,

        "limitations": [
            "Regional suitability and individual reference "
            "comparisons remain separate.",
            "No weighted combination of GAEZ and local "
            "environmental reference results is performed.",
            "Crop season, cultivar and water availability "
            "have not been independently evaluated.",
            "This is a partial scientific reference analysis, "
            "not an overall suitability determination.",
        ],
    }
