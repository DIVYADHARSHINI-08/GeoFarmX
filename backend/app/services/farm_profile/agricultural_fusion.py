"""Governed fusion of historical GAEZ agricultural evidence."""

import math
import re

from collections import defaultdict
from dataclasses import replace
from datetime import datetime, timezone

from app.services.farm_profile.profile_contract import (
    ProfileObservationEvidence,
    ProfileSection,
)


AGRICULTURAL_FUSION_VERSION = "gaez_profile_fusion_v1"

SOURCE_CODE = "fao_gaez_v5"

VARIABLE_CODE = "gaez_suitability_index"


def finite_number(value):

    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def demote(item, reason):

    if item.reference.disposition != "usable":

        return item

    reference = ProfileObservationEvidence.model_validate({

        **item.reference.model_dump(),

        "disposition": "reference_only",

        "reason": reason,

    })

    return replace(
        item,
        reference=reference,
    )


def validated_scenario(item, identity):

    reference = item.reference

    observation = item.observation

    acquisition = item.acquisition

    metadata = observation.processing_metadata or {}

    request = acquisition.request_parameters or {}

    if not isinstance(metadata, dict):

        return None

    if not isinstance(request, dict):

        return None

    if reference.source_code != SOURCE_CODE:

        return None

    if reference.variable_code != VARIABLE_CODE:

        return None

    if reference.field_boundary_id != identity.field_boundary_id:

        return None

    if acquisition.field_boundary_id != identity.field_boundary_id:

        return None

    if reference.acquisition_id != acquisition.id:

        return None

    if reference.observation_id != observation.id:

        return None

    if reference.evidence_type != "derived_indicator":

        return None

    if reference.temporal_kind != "observation":

        return None

    if reference.spatial_support != "field_aggregate":

        return None

    if observation.unit != "1":

        return None

    if acquisition.dataset_version_snapshot != "5":

        return None

    checksum = acquisition.payload_sha256

    if (
        not isinstance(checksum, str)
        or not re.fullmatch(r"[0-9a-f]{64}", checksum)
    ):

        return None

    if (
        metadata.get("geometry_sha256")
        != identity.geometry_sha256
        or request.get("geometry_sha256")
        != identity.geometry_sha256
        or request.get("boundary_version")
        != identity.boundary_version
    ):

        return None

    if request.get("coordinate_sharing_confirmed") is not True:

        return None

    scenario_fields = (

        "crop_code",

        "reference_period",

        "management",

        "climate_model",

        "scenario",

    )

    for field in scenario_fields:

        value = metadata.get(field)

        if (
            not isinstance(value, str)
            or not value.strip()
            or value != request.get(field)
        ):

            return None

    crop = metadata["crop_code"]

    if not re.fullmatch(r"[A-Z0-9]{1,20}", crop):

        return None

    if metadata["scenario"] != "historical":

        return None

    if metadata["climate_model"] != "AgERA5":

        return None

    if metadata["management"] not in {

        "rainfed_low_input",

        "rainfed_high_input",

        "irrigated_low_input",

        "irrigated_high_input",

    }:

        return None

    period = metadata["reference_period"]

    match = re.fullmatch(
        r"(\d{4})-(\d{4})",
        period,
    )

    if not match:

        return None

    first_year, last_year = map(
        int,
        match.groups(),
    )

    if not 1 <= first_year <= last_year <= 9999:

        return None

    expected_start = datetime(
        first_year,
        1,
        1,
        tzinfo=timezone.utc,
    )

    expected_end = datetime(
        last_year,
        12,
        31,
        23,
        59,
        59,
        999999,
        tzinfo=timezone.utc,
    )

    if (
        reference.valid_from != expected_start
        or reference.valid_to != expected_end
        or acquisition.requested_start_at != expected_start
        or acquisition.requested_end_at != expected_end
    ):

        return None

    if metadata.get("publishable") is not True:

        return None

    if metadata.get("analysis_status") != "succeeded":

        return None

    if metadata.get("source_generation_pinned") is not True:

        return None

    if metadata.get("full_source_checksum_verified") is not False:

        return None

    if metadata.get("decision_readiness_assessed") is not False:

        return None

    if observation.processing_version != "gaez_processing_v1":

        return None

    if observation.native_spatial_resolution != "30 arc seconds":

        return None

    if metadata.get("canonical_index_range") != [0, 100]:

        return None

    if metadata.get("native_index_range") != [0, 10000]:

        return None

    if metadata.get("native_to_canonical_factor") != 0.01:

        return None

    fraction = metadata.get("valid_area_fraction")

    threshold = metadata.get("minimum_valid_fraction")

    if (
        not finite_number(fraction)
        or not finite_number(threshold)
        or threshold != 0.8
        or not threshold <= fraction <= 1
    ):

        return None

    value = observation.numeric_value

    if (
        not finite_number(value)
        or not 0 <= value <= 100
    ):

        return None

    native_cells = metadata.get("native_cell_count")

    valid_cells = metadata.get("valid_cell_count")

    if (
        type(native_cells) is not int
        or type(valid_cells) is not int
        or not 1 <= valid_cells <= native_cells
    ):

        return None

    area = metadata.get("field_area_m2")

    if not finite_number(area) or area <= 0:

        return None

    summary = metadata.get("summary")

    if not isinstance(summary, dict):

        return None

    summary_value = summary.get("weighted_index_0_100")

    if (
        not finite_number(summary_value)
        or not math.isclose(
            value,
            summary_value,
            rel_tol=1e-9,
            abs_tol=1e-9,
        )
    ):

        return None

    return (

        acquisition.dataset_version_snapshot,

        metadata["crop_code"],

        metadata["reference_period"],

        metadata["management"],

        metadata["climate_model"],

        metadata["scenario"],

    )


def summarize_agricultural_evidence(items, identity):

    screened = []

    groups = defaultdict(list)

    for item in items:

        if (
            item.reference.field_boundary_id
            != identity.field_boundary_id
        ):

            raise ValueError(
                "Cross-boundary agricultural evidence."
            )

        if item.reference.disposition != "usable":

            screened.append(item)

            continue

        key = validated_scenario(item, identity)

        if key is None:

            screened.append(
                demote(
                    item,
                    "GAEZ scientific metadata or scenario "
                    "identity could not be validated.",
                )
            )

            continue

        groups[key].append(item)

    scenarios = []

    superseded_count = 0

    for key, group in sorted(groups.items()):

        ordered = sorted(

            group,

            key=lambda item: (

                item.reference.available_at,

                str(item.acquisition.id),

                str(item.reference.observation_id),

            ),

            reverse=True,

        )

        selected = ordered[0]

        screened.append(selected)

        for previous in ordered[1:]:

            screened.append(
                demote(
                    previous,
                    "Superseded by the latest eligible "
                    "acquisition for the same GAEZ scenario.",
                )
            )

            superseded_count += 1

        observation = selected.observation

        acquisition = selected.acquisition

        metadata = observation.processing_metadata

        scenarios.append({

            "source_code": SOURCE_CODE,

            "dataset_version": key[0],

            "crop_code": key[1],

            "reference_period": key[2],

            "management": key[3],

            "climate_model": key[4],

            "scenario": key[5],

            "suitability_index": observation.numeric_value,

            "index_scale": [0, 100],

            "valid_area_fraction": (
                metadata["valid_area_fraction"]
            ),

            "native_cell_count": (
                metadata["native_cell_count"]
            ),

            "valid_cell_count": (
                metadata["valid_cell_count"]
            ),

            "native_spatial_resolution": (
                observation.native_spatial_resolution
            ),

            "quality_status": (
                selected.reference.quality_status
            ),

            "quality_flags": list(
                observation.quality_flags or []
            ),

            "evidence_type": (
                selected.reference.evidence_type
            ),

            "observation_id": str(observation.id),

            "acquisition_id": str(acquisition.id),

            "available_at": (
                selected.reference.available_at.isoformat()
            ),

            "valid_from": (
                selected.reference.valid_from.isoformat()
            ),

            "valid_to": (
                selected.reference.valid_to.isoformat()
            ),

            "payload_sha256": acquisition.payload_sha256,

            "source_generation_pinned": True,

            "full_source_checksum_verified": False,

            "eligible_acquisition_count": len(group),

            "decision_readiness_assessed": False,

            "attribution": acquisition.attribution_snapshot,

            "license_identifier": (
                acquisition.license_identifier_snapshot
            ),

        })

    counts = {

        disposition: sum(

            item.reference.disposition == disposition

            for item in screened

        )

        for disposition in (

            "usable",

            "reference_only",

            "missing",

            "excluded",

        )

    }

    return screened, {

        "fusion_version": AGRICULTURAL_FUSION_VERSION,

        "linked_observation_count": len(screened),

        "selected_scenario_count": len(scenarios),

        "superseded_acquisition_count": superseded_count,

        "evidence_counts": counts,

        "scenarios": scenarios,

        "selection_policy": (
            "Latest eligible observation per dataset version, "
            "crop, reference period, management, climate model "
            "and scenario."
        ),

        "decision_readiness_assessed": False,

    }


def merge_agricultural_context(context, items, identity):

    if context.name != "agricultural":

        raise ValueError(
            "Unexpected agricultural context section."
        )

    screened, regional = summarize_agricultural_evidence(
        items,
        identity,
    )

    data = dict(context.data)

    data["gaez_suitability"] = regional

    status = context.status

    limitations = list(context.limitations)

    if items:

        if regional["selected_scenario_count"]:

            if context.status != "available":

                status = "partial"

        elif context.status != "available":

            status = "partial"

        limitations.extend([

            "GAEZ evidence represents historical regional "
            "agro-ecological model estimates.",

            "GAEZ suitability indices are not direct field "
            "measurements, yield predictions or recommendations.",

            "Repeated compatible acquisitions are retained "
            "for traceability, not independent corroboration.",

            "The latest eligible acquisition is selected; "
            "this does not imply that historical conditions "
            "represent current growing conditions.",

            "Stored provenance and processing metadata are "
            "screened during profile fusion. Full source raster "
            "checksums are not verified during this operation.",

            "No actual crop, irrigation practice or growth stage "
            "is inferred from GAEZ scenarios.",

        ])

    else:

        limitations.append(
            "No registered GAEZ evidence is available "
            "for the selected field boundary at this cutoff."
        )

    return ProfileSection(

        name="agricultural",

        status=status,

        data=data,

        observations=[

            *context.observations,

            *(item.reference for item in screened),

        ],

        context_references=context.context_references,

        limitations=limitations,

    )
