"""Reconstruct coherent saved climate evidence without provider requests."""

import re
from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import select

from app.models.data_acquisition import DataAcquisition
from app.models.environmental_observation import EnvironmentalObservation
from app.services.climate.climate_persistence import (
    AGGREGATION_METHODS,
    CANONICAL_UNITS,
    MODEL_SOURCES,
    PROCESSING_VERSION,
    daily_interval,
)
from app.services.climate.historical_climate_adapter import (
    ADAPTER_VERSION,
    MAX_REQUEST_DAYS,
    MINIMUM_DATE,
    MODEL_CONFIGURATIONS,
    TIMEZONE_OFFSETS,
)
from app.services.geo_decision.climate_analysis import (
    ClimateAnalysisError,
    DailyClimateEvidence,
    finite_number,
    require,
    summarize_calendar_year,
    validate_year,
)
from app.services.geo_decision.profile_adapter import restore_saved_profile


ADAPTER_VERSION_ID = "climate_profile_adapter_v1"


def parse_day(value):
    require(isinstance(value, str), "Missing climate local date.")
    try:
        day = date.fromisoformat(value)
    except ValueError as exc:
        raise ClimateAnalysisError("Invalid climate local date.") from exc
    require(value == day.isoformat(), "Noncanonical climate date.")
    return day


def digest(value):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def aware(value):
    return isinstance(value, datetime) and value.tzinfo is not None and value.utcoffset() is not None


def unique_rows(rows, ids):
    by_id = {row.id: row for row in rows}
    require(
        len(rows) == len(by_id) and set(by_id) == set(ids),
        "Saved climate database evidence identity mismatch.",
    )
    return by_id


def empty_evidence():
    return {
        "batch_id": None, "timezone": None, "batch_dates": [],
        "observations": [], "sources": [],
    }


def extract_saved_climate(session, profile):
    """Return eligible observations only from the profile's selected batch.

    The caller owns transaction/authorization. The profile must already be
    restored and evidence links validated by restore_saved_profile.
    """
    section = next(item for item in profile.sections if item.name == "climate")
    references = [item for item in section.observations if item.disposition == "usable"]
    if not references:
        return empty_evidence()

    require(aware(profile.as_of), "Climate profile cutoff is not timezone aware.")
    data = section.data
    batch_id = data.get("selected_batch_id")
    require(isinstance(batch_id, str) and bool(batch_id), "Missing selected climate batch.")

    # The saved profile's provenance describes the actual selected model pair,
    # including a model that returned missing observations.
    manifest = data.get("provenance")
    require(
        isinstance(manifest, list) and len(manifest) == len(MODEL_SOURCES),
        "A coherent saved climate acquisition pair is required.",
    )
    provenance = {}
    try:
        for item in manifest:
            identifier = UUID(item["acquisition_id"])
            require(identifier not in provenance, "Duplicate climate acquisition.")
            provenance[identifier] = item
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise ClimateAnalysisError("Invalid climate acquisition provenance.") from exc

    ids = list(provenance)
    acquisitions = unique_rows(
        session.scalars(select(DataAcquisition).where(DataAcquisition.id.in_(ids))).all(),
        ids,
    )
    by_model = {}
    baseline = None

    for identifier, acquisition in acquisitions.items():
        request = acquisition.request_parameters
        require(isinstance(request, dict), "Invalid climate acquisition request.")
        model = request.get("model")
        require(
            isinstance(model, str) and model in MODEL_SOURCES and model not in by_model,
            "Duplicate or unsupported climate model.",
        )
        stored = provenance[identifier]
        require(
            acquisition.field_boundary_id == profile.identity.field_boundary_id
            and acquisition.source_code_snapshot == MODEL_SOURCES[model] == stored.get("source_code")
            and acquisition.payload_sha256 == stored.get("payload_sha256")
            and digest(acquisition.payload_sha256)
            and acquisition.provider_snapshot == stored.get("provider")
            and acquisition.dataset_version_snapshot == stored.get("dataset_version")
            and acquisition.license_identifier_snapshot == stored.get("license_identifier")
            and acquisition.attribution_snapshot == stored.get("attribution")
            and acquisition.status in ("succeeded", "no_data"),
            "Saved climate acquisition provenance mismatch.",
        )
        require(
            request.get("climate_batch_id") == batch_id
            and request.get("boundary_id") == str(profile.identity.field_boundary_id)
            and type(request.get("boundary_version")) is int
            and request["boundary_version"] == profile.identity.boundary_version
            and request.get("geometry_sha256") == profile.identity.geometry_sha256
            and request.get("coordinate_sharing_confirmed") is True
            and request.get("adapter_version") == ADAPTER_VERSION
            and request.get("date_interval_semantics") == "start_inclusive_end_exclusive",
            "Saved climate acquisition boundary or batch mismatch.",
        )
        variables = request.get("variables")
        require(
            isinstance(variables, list)
            and len(variables) == len(MODEL_CONFIGURATIONS[model]["variables"])
            and all(isinstance(variable, str) for variable in variables)
            and set(variables) == set(MODEL_CONFIGURATIONS[model]["variables"]),
            "Climate acquisition variable registry mismatch.",
        )
        start = parse_day(request.get("start_date"))
        end = parse_day(request.get("end_date"))
        timezone_name = request.get("timezone")
        require(
            isinstance(timezone_name, str) and timezone_name in TIMEZONE_OFFSETS
            and MINIMUM_DATE <= start <= end
            and (end - start).days + 1 <= MAX_REQUEST_DAYS,
            "Climate acquisition time range mismatch.",
        )
        interval_start, _ = daily_interval(start, timezone_name)
        _, interval_end = daily_interval(end, timezone_name)
        require(
            acquisition.requested_start_at == interval_start
            and acquisition.requested_end_at == interval_end
            and aware(acquisition.finished_at)
            and interval_end <= profile.as_of
            and acquisition.finished_at <= profile.as_of,
            "Climate acquisition period exceeds saved cutoff or is inconsistent.",
        )
        period = (start, end, timezone_name)
        require(baseline is None or baseline == period, "Mixed climate acquisition periods.")
        baseline = period
        by_model[model] = acquisition

    require(set(by_model) == set(MODEL_SOURCES), "Missing saved climate model.")
    start, end, timezone_name = baseline
    dates = [start + timedelta(days=i) for i in range((end - start).days + 1)]

    summary = data.get("summary")
    require(isinstance(summary, dict), "Saved climate source summary unavailable.")
    source_summary = summary.get("source_provenance")
    require(isinstance(source_summary, dict), "Saved climate model provenance unavailable.")
    for model, configuration in MODEL_CONFIGURATIONS.items():
        entry = source_summary.get(model)
        require(
            isinstance(entry, dict) and entry.get("model") == model
            and entry.get("evidence_type") == "reanalysis"
            and entry.get("nominal_resolution_degrees") == configuration["resolution_degrees"]
            and digest(entry.get("payload_sha256")),
            "Invalid saved original climate payload digest.",
        )

    observation_ids = [item.observation_id for item in references]
    require(
        len(observation_ids) == len(set(observation_ids))
        and all(isinstance(item, UUID) for item in observation_ids),
        "Duplicate or invalid saved climate observation reference.",
    )
    observations = unique_rows(
        session.scalars(select(EnvironmentalObservation).where(
            EnvironmentalObservation.id.in_(observation_ids)
        )).all(),
        observation_ids,
    )
    selected = []
    for reference in references:
        observation = observations[reference.observation_id]
        acquisition = acquisitions.get(reference.acquisition_id)
        require(acquisition is not None, "Usable climate reference outside selected batch.")
        model = acquisition.request_parameters["model"]
        configuration = MODEL_CONFIGURATIONS[model]
        variable = reference.variable_code
        require(isinstance(variable, str) and variable in configuration["variables"], "Unknown climate evidence variable.")
        unit = CANONICAL_UNITS[configuration["variables"][variable]]

        require(
            acquisition.status == "succeeded"
            and observation.field_boundary_id == reference.field_boundary_id == profile.identity.field_boundary_id
            and observation.acquisition_id == reference.acquisition_id == acquisition.id
            and observation.source_id == acquisition.source_id
            and reference.source_code == acquisition.source_code_snapshot
            and observation.variable_code_snapshot == variable
            and observation.unit == reference.unit == unit
            and observation.aggregation_method == AGGREGATION_METHODS[variable]
            and observation.processing_version == PROCESSING_VERSION,
            "Saved climate observation identity mismatch.",
        )
        require(
            observation.data_kind == "numeric"
            and observation.value_status == reference.value_status == "present"
            and observation.quality_status == reference.quality_status
            and observation.quality_status in ("good", "warning")
            and observation.evidence_type == reference.evidence_type == "reanalysis"
            and observation.temporal_kind == reference.temporal_kind == "observation"
            and observation.spatial_support == reference.spatial_support == "grid_cell"
            and observation.issued_at is None and reference.issued_at is None
            and aware(observation.created_at) and aware(reference.available_at)
            and reference.available_at == max(observation.created_at, acquisition.finished_at)
            and reference.available_at <= profile.as_of,
            "Saved climate observation quality or availability mismatch.",
        )

        metadata = observation.processing_metadata
        require(
            isinstance(metadata, dict)
            and metadata.get("model") == model
            and metadata.get("climate_batch_id") == batch_id
            and type(metadata.get("boundary_version")) is int
            and metadata["boundary_version"] == profile.identity.boundary_version
            and metadata.get("geometry_sha256") == profile.identity.geometry_sha256
            and metadata.get("timezone") == timezone_name
            and metadata.get("interval_semantics") == "start_inclusive_end_exclusive"
            and metadata.get("adapter_version") == ADAPTER_VERSION
            and metadata.get("nominal_resolution_degrees") == configuration["resolution_degrees"]
            and metadata.get("asset_sha256") == acquisition.payload_sha256
            and metadata.get("original_payload_sha256") == source_summary[model]["payload_sha256"],
            "Saved climate processing provenance mismatch.",
        )
        day = parse_day(metadata.get("local_date"))
        require(start <= day <= end, "Saved climate observation outside selected acquisition.")
        expected_start, expected_end = daily_interval(day, timezone_name)
        require(
            observation.valid_from == reference.valid_from == expected_start
            and observation.valid_to == reference.valid_to == expected_end
            and expected_end <= profile.as_of,
            "Saved climate daily validity interval mismatch.",
        )
        require(
            finite_number(observation.numeric_value)
            and (variable.startswith("temperature_") or observation.numeric_value >= 0),
            "Saved climate observation has invalid numeric value.",
        )
        selected.append(DailyClimateEvidence(
            day, model, variable, observation.numeric_value, observation.id
        ))

    # Sorting ensures deterministic output even if database row ordering changes.
    selected.sort(key=lambda item: (item.day, item.model, item.variable, str(item.observation_id)))
    sources = []
    for model in sorted(by_model):
        acquisition = by_model[model]
        sources.append({
            "model": model,
            "source_code": acquisition.source_code_snapshot,
            "acquisition_id": str(acquisition.id),
            "provider": acquisition.provider_snapshot,
            "dataset_version": acquisition.dataset_version_snapshot,
            "license_identifier": acquisition.license_identifier_snapshot,
            "attribution": acquisition.attribution_snapshot,
            "asset_sha256": acquisition.payload_sha256,
            "original_payload_sha256": source_summary[model]["payload_sha256"],
            "nominal_resolution_degrees": MODEL_CONFIGURATIONS[model]["resolution_degrees"],
            "evidence_type": "reanalysis",
            "asset_bytes_verified": False,
        })

    return {
        "batch_id": batch_id,
        "timezone": timezone_name,
        "batch_dates": dates,
        "observations": selected,
        "sources": sources,
    }


def analyze_saved_climate(session, stored_profile, year, *, include_seasons=False):
    """Return a reproducible read-only calculation for an authorized profile."""
    validate_year(year)
    profile = restore_saved_profile(session, stored_profile)
    require(year <= profile.as_of.year, "Assessment year exceeds saved profile cutoff year.")
    extracted = extract_saved_climate(session, profile)
    report = summarize_calendar_year(
        year, extracted["batch_dates"], extracted["observations"],
        include_seasons=include_seasons,
    )
    return {
        **report,
        "adapter_version": ADAPTER_VERSION_ID,
        "profile_id": str(stored_profile.id),
        "profile_version": stored_profile.version,
        "field_boundary_id": str(profile.identity.field_boundary_id),
        "boundary_version": profile.identity.boundary_version,
        "profile_cutoff": profile.as_of.isoformat(),
        "source_provenance": {
            "selected_batch_id": extracted["batch_id"],
            "timezone": extracted["timezone"],
            "batch_start_date": (extracted["batch_dates"][0].isoformat()
                                 if extracted["batch_dates"] else None),
            "batch_end_date": (extracted["batch_dates"][-1].isoformat()
                               if extracted["batch_dates"] else None),
            "sources": extracted["sources"],
        },
    }


def analyze_saved_climate_with_seasons(session, stored_profile, year):
    """Read-only version 2 report using the same selected saved evidence."""
    return analyze_saved_climate(session, stored_profile, year, include_seasons=True)
