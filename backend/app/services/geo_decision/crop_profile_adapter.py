"""Connect saved profile evidence to crop reference screening."""

from datetime import date

from sqlalchemy import select

from app.models.environmental_observation import (
    EnvironmentalObservation,
)

from app.services.climate.climate_persistence import (
    daily_interval,
)

from app.services.geo_decision.profile_adapter import (
    restore_saved_profile,
)

from app.services.geo_decision.crop_constraints import (
    DailyRainfall,
    CropConstraintError,
    aggregate_annual_rainfall,
    screen_annual_rainfall,
    validate_rainfall_value,
)


ADAPTER_VERSION = "crop_profile_adapter_v1"

RAINFALL_SOURCE = "open_meteo_era5_daily"

RAINFALL_VARIABLE = "rain_sum"


def require(condition, message):

    if not condition:

        raise CropConstraintError(message)


def extract_annual_rainfall(
    session,
    profile,
    year,
):

    # Validate the requested year before reading evidence.
    aggregate_annual_rainfall([], year)

    climate = next(
        section
        for section in profile.sections
        if section.name == "climate"
    )

    references = [

        item

        for item in climate.observations

        if item.variable_code == RAINFALL_VARIABLE

        and item.source_code == RAINFALL_SOURCE

        and item.disposition == "usable"

    ]

    if not references:

        return {
            "observations": [],
            "observation_ids": [],
            "acquisition_id": None,
            "source_code": None,
            "timezone": None,
        }

    identifiers = [
        item.observation_id
        for item in references
    ]

    require(
        len(identifiers) == len(set(identifiers)),
        "Duplicate rainfall evidence references.",
    )

    rows = session.scalars(
        select(EnvironmentalObservation).where(
            EnvironmentalObservation.id.in_(
                identifiers
            )
        )
    ).all()

    observations = {
        item.id: item
        for item in rows
    }

    require(
        len(observations) == len(identifiers),
        "Referenced rainfall observations unavailable.",
    )

    selected_batch = climate.data.get(
        "selected_batch_id"
    )

    require(
        bool(selected_batch),
        "Selected climate batch identity unavailable.",
    )

    annual = []

    evidence_ids = []

    acquisitions = set()

    timezones = set()

    for reference in references:

        observation = observations[
            reference.observation_id
        ]

        metadata = (
            observation.processing_metadata or {}
        )

        require(
            observation.field_boundary_id
            == profile.identity.field_boundary_id
            == reference.field_boundary_id,
            "Cross-boundary rainfall evidence.",
        )

        require(
            observation.acquisition_id
            == reference.acquisition_id,
            "Rainfall acquisition identity mismatch.",
        )

        require(
            observation.variable_code_snapshot
            == RAINFALL_VARIABLE,
            "Incompatible rainfall variable.",
        )

        require(
            observation.unit == reference.unit == "mm",
            "Incompatible rainfall units.",
        )

        require(
            observation.aggregation_method
            == "daily_sum",
            "Rainfall aggregation method mismatch.",
        )

        require(
            observation.data_kind == "numeric"
            and observation.value_status == "present"
            and reference.value_status == "present",
            "Invalid rainfall value status.",
        )

        require(
            observation.quality_status in (
                "good", "warning"
            )
            and observation.quality_status
            == reference.quality_status,
            "Ineligible rainfall quality.",
        )

        require(
            observation.evidence_type
            == reference.evidence_type
            == "reanalysis",
            "Unexpected rainfall evidence type.",
        )

        require(
            observation.temporal_kind
            == reference.temporal_kind
            == "observation",
            "Unexpected rainfall temporal kind.",
        )

        require(
            observation.spatial_support
            == reference.spatial_support
            == "grid_cell",
            "Unexpected rainfall spatial support.",
        )

        require(
            reference.available_at <= profile.as_of,
            "Rainfall unavailable at profile cutoff.",
        )

        require(
            metadata.get("model") == "era5",
            "Unexpected rainfall climate model.",
        )

        require(
            str(metadata.get("climate_batch_id"))
            == str(selected_batch),
            "Rainfall climate batch mismatch.",
        )

        require(
            metadata.get("boundary_version")
            == profile.identity.boundary_version,
            "Rainfall boundary version mismatch.",
        )

        require(
            metadata.get("geometry_sha256")
            == profile.identity.geometry_sha256,
            "Rainfall geometry identity mismatch.",
        )

        require(
            metadata.get("interval_semantics")
            == "start_inclusive_end_exclusive",
            "Rainfall interval semantics mismatch.",
        )

        local_date = metadata.get("local_date")

        timezone_name = metadata.get("timezone")

        require(
            isinstance(local_date, str)
            and isinstance(timezone_name, str),
            "Rainfall date or timezone unavailable.",
        )

        try:

            day = date.fromisoformat(local_date)

        except ValueError as exc:

            raise CropConstraintError(
                "Invalid rainfall observation date."
            ) from exc

        expected_start, expected_end = daily_interval(
            day,
            timezone_name,
        )

        require(
            observation.valid_from
            == reference.valid_from
            == expected_start
            and observation.valid_to
            == reference.valid_to
            == expected_end,
            "Rainfall daily interval mismatch.",
        )

        require(
            expected_end <= profile.as_of,
            "Rainfall period exceeds profile cutoff.",
        )

        validate_rainfall_value(
            observation.numeric_value
        )

        if day.year != year:

            continue

        annual.append(
            DailyRainfall(
                day=day,
                value_mm=observation.numeric_value,
            )
        )

        evidence_ids.append(
            (day, str(observation.id))
        )

        acquisitions.add(
            observation.acquisition_id
        )

        timezones.add(timezone_name)

    require(
        len(acquisitions) <= 1,
        "Mixed rainfall acquisitions.",
    )

    require(
        len(timezones) <= 1,
        "Mixed rainfall timezones.",
    )

    annual.sort(key=lambda item: item.day)

    evidence_ids.sort()

    # Reject duplicates and validate the calendar coverage.
    aggregate_annual_rainfall(annual, year)

    return {
        "observations": annual,

        "observation_ids": [
            identifier
            for _, identifier in evidence_ids
        ],

        "acquisition_id": (
            str(next(iter(acquisitions)))
            if acquisitions else None
        ),

        "source_code": (
            RAINFALL_SOURCE
            if annual else None
        ),

        "timezone": (
            next(iter(timezones))
            if timezones else None
        ),
    }


def assess_saved_profile_rainfall(
    session,
    stored_profile,
    crop_code,
    year,
):

    profile = restore_saved_profile(
        session,
        stored_profile,
    )

    evidence = extract_annual_rainfall(
        session,
        profile,
        year,
    )

    result = screen_annual_rainfall(
        crop_code,
        evidence["observations"],
        year,
    )

    result["adapter_version"] = ADAPTER_VERSION

    result["profile_id"] = str(stored_profile.id)

    result["profile_version"] = stored_profile.version

    result["profile_cutoff"] = profile.as_of.isoformat()

    result["field_boundary_id"] = str(
        profile.identity.field_boundary_id
    )

    result["boundary_version"] = (
        profile.identity.boundary_version
    )

    result["evidence_provenance"] = {
        "source_code": evidence["source_code"],

        "variable_code": RAINFALL_VARIABLE,

        "acquisition_id": evidence["acquisition_id"],

        "timezone": evidence["timezone"],

        "observation_ids": evidence["observation_ids"],

        "observation_count": len(
            evidence["observation_ids"]
        ),

        "spatial_support": (
            "grid_cell"
            if evidence["observations"]
            else None
        ),
    }

    result["limitations"].append(
        "Historical ERA5 rainfall is a regional "
        "grid-cell reanalysis estimate, not a directly "
        "measured field rainfall total."
    )

    result["external_acquisition_performed"] = False

    return result
