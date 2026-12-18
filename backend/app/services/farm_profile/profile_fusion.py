"""Governed farm profile assembly and environmental data fusion."""

import hashlib
import json

from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta

from sqlalchemy import select, text
from shapely import from_wkb

from app.models import (
    Crop,
    CultivationRecord,
    DataSource,
    GrowingSeason,
)

from app.repositories.field_repository import FieldRepository
from app.repositories.boundary_repository import BoundaryRepository

from app.services.administrative_region_service import (
    AdministrativeRegionService,
)

from app.services.hydrology.hydrology_repository import (
    analyze_registered_field,
)

from app.services.climate.historical_climate_adapter import (
    MODEL_CONFIGURATIONS,
)

from app.services.climate.climate_processing import (
    aggregate_historical_climate,
)

from app.services.climate.climate_persistence import (
    daily_interval,
)

from app.services.farm_profile.evidence_selection import (
    FarmProfileEvidenceRepository,
)

from app.services.farm_profile.profile_contract import (
    ProfileIdentity,
    ProfileContextReference,
    ProfileObservationEvidence,
    ProfileSection,
    UnifiedFarmProfileDraft,
)


from app.services.farm_profile.agricultural_fusion import (
    merge_agricultural_context,
)


FUSION_VERSION = "farm_profile_fusion_v1"


class ProfileFusionError(RuntimeError):
    """Profile evidence cannot be combined safely."""


def require(condition, message):

    if not condition:
        raise ProfileFusionError(message)


def json_data(value):

    return json.loads(
        json.dumps(
            value,
            default=str,
            allow_nan=False,
        )
    )


def usable(item):

    return item.reference.disposition == "usable"


def demote(item, reason):

    if not usable(item):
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


def group_acquisitions(items):

    groups = defaultdict(list)

    for item in items:

        groups[item.acquisition.id].append(item)

    return groups


def latest_acquisition(items):

    if not items:
        return None

    groups = group_acquisitions(items)

    return max(
        groups,
        key=lambda identifier: (
            groups[identifier][0].acquisition.finished_at,
            str(identifier),
        ),
    )


def acquisition_provenance(items):

    groups = group_acquisitions(items)

    return [
        {
            "acquisition_id": str(identifier),
            "source_code": group[0].reference.source_code,
            "provider": group[0].acquisition.provider_snapshot,
            "dataset_version": (
                group[0].acquisition.dataset_version_snapshot
            ),
            "license_identifier": (
                group[0].acquisition.license_identifier_snapshot
            ),
            "attribution": (
                group[0].acquisition.attribution_snapshot
            ),
            "payload_sha256": (
                group[0].acquisition.payload_sha256
            ),
        }
        for identifier, group in sorted(
            groups.items(),
            key=lambda pair: str(pair[0]),
        )
    ]


def make_section(
    name,
    status,
    items,
    data,
    limitations,
):

    return ProfileSection(
        name=name,
        status=status,
        data=json_data({
            "fusion_version": FUSION_VERSION,
            **data,
        }),
        observations=[
            item.reference
            for item in items
        ],
        limitations=limitations,
    )


def summarize_static(name, items):

    expected_variables = {
        "soil": {
            "clay",
            "sand",
            "silt",
            "phh2o",
            "soc",
            "nitrogen",
        },
        "terrain": {
            "elevation",
            "slope",
            "aspect",
        },
    }[name]

    selected_id = latest_acquisition(items)

    screened = [
        item
        if item.acquisition.id == selected_id
        else demote(
            item,
            "Superseded by the selected acquisition.",
        )
        for item in items
    ]

    selected = [
        item
        for item in screened
        if item.acquisition.id == selected_id
    ]

    indicators = {}

    for item in selected:

        reference = item.reference
        observation = item.observation

        code = reference.variable_code

        require(
            code not in indicators,
            f"Duplicate {name} variable: {code}",
        )

        metadata = observation.processing_metadata or {}

        value = None

        if usable(item):

            value = (
                observation.numeric_value
                if observation.data_kind == "numeric"
                else observation.text_value
            )

        indicators[code] = {
            "value": value,
            "unit": reference.unit,
            "disposition": reference.disposition,
            "observation_id": str(reference.observation_id),
            "evidence_type": reference.evidence_type,
            "spatial_support": reference.spatial_support,
            "spatial_resolution_m": (
                observation.spatial_resolution_m
            ),
            "quality_status": reference.quality_status,
            "quality_flags": observation.quality_flags,
            "uncertainty_note": observation.uncertainty_note,
            "processing_version": observation.processing_version,
            "metadata": {
                key: metadata[key]
                for key in (
                    "depth",
                    "depth_top_cm",
                    "depth_bottom_cm",
                    "primary_statistic",
                    "lower_quantile",
                    "upper_quantile",
                    "valid_pixel_fraction",
                )
                if key in metadata
            },
        }

    available_variables = {
        item.reference.variable_code
        for item in selected
        if usable(item)
    }

    if not available_variables:

        status = "no_data"

    elif (
        expected_variables <= available_variables
        and all(usable(item) for item in selected)
    ):

        status = "available"

    else:

        status = "partial"

    limitations = [
        (
            "SoilGrids values are model-derived grid-cell "
            "estimates, not laboratory soil measurements."
            if name == "soil"
            else
            "Terrain indicators are DEM-derived estimates, "
            "not a surveyed field elevation model."
        ),
        "Only one observed acquisition is selected.",
    ]

    if status != "available":

        limitations.append(
            "Some required indicators are unavailable."
        )

    return make_section(
        name,
        status,
        screened,
        {
            "selected_acquisition_id": (
                str(selected_id)
                if selected_id is not None
                else None
            ),
            "indicators": indicators,
            "missing_variables": sorted(
                expected_variables - available_variables
            ),
            "provenance": acquisition_provenance(selected),
        },
        limitations,
    )


def summarize_weather(items, as_of):

    selected_id = latest_acquisition(items)

    screened = [
        item
        if item.acquisition.id == selected_id
        else demote(
            item,
            "Superseded forecast acquisition.",
        )
        for item in items
    ]

    selected = [
        item
        for item in screened
        if item.acquisition.id == selected_id
    ]

    current = [
        item
        for item in selected
        if usable(item)
    ]

    expired_count = sum(
        item.reference.valid_to is not None
        and item.reference.valid_to <= as_of
        for item in items
    )

    if current:

        status = (
            "available"
            if len(current) == len(selected)
            else "partial"
        )

    elif selected and all(
        item.reference.valid_to is not None
        and item.reference.valid_to <= as_of
        for item in selected
    ):

        status = "stale"

    else:

        status = "no_data"

    variables = defaultdict(list)

    for item in current:

        variables[item.reference.variable_code].append(
            item.observation.numeric_value
        )

    summaries = {
        code: {
            "minimum": min(values),
            "maximum": max(values),
            "observation_count": len(values),
        }
        for code, values in variables.items()
    }

    return make_section(
        "weather",
        status,
        screened,
        {
            "current_forecast_available": bool(current),
            "expired_observation_count": expired_count,
            "current_observation_count": len(current),
            "forecast_variable_ranges": summaries,
            "provenance": acquisition_provenance(selected),
        },
        [
            "Forecasts are predictions, not observations.",
            "Expired forecasts cannot support current decisions.",
            "Forecasts without verified issue times are withheld.",
        ],
    )


def summarize_climate(items, identity):

    batches = defaultdict(list)

    for item in items:

        parameters = item.acquisition.request_parameters or {}

        batch_id = parameters.get("climate_batch_id")

        require(
            isinstance(batch_id, str) and bool(batch_id),
            "Climate observation has no batch identity.",
        )

        batches[batch_id].append(item)

    if not batches:

        return make_section(
            "climate",
            "no_data",
            [],
            {},
            ["No historical climate evidence is available."],
        )

    selected_batch_id = max(
        batches,
        key=lambda identifier: (
            max(
                item.acquisition.finished_at
                for item in batches[identifier]
            ),
            identifier,
        ),
    )

    selected = batches[selected_batch_id]

    selected_ids = {
        item.reference.observation_id
        for item in selected
    }

    screened = [
        item
        if item.reference.observation_id in selected_ids
        else demote(
            item,
            "Outside the selected coherent climate batch.",
        )
        for item in items
    ]

    parameters = selected[0].acquisition.request_parameters

    start = date.fromisoformat(parameters["start_date"])
    end = date.fromisoformat(parameters["end_date"])
    timezone_name = parameters["timezone"]

    require(
        end >= start,
        "Invalid climate date range.",
    )

    require(
        (end - start).days < 3660,
        "Climate batch exceeds supported fusion size.",
    )

    dates = [
        (start + timedelta(days=index)).isoformat()
        for index in range((end - start).days + 1)
    ]

    date_index = {
        value: index
        for index, value in enumerate(dates)
    }

    model_sources = {
        "era5_land": "open_meteo_era5_land_daily",
        "era5": "open_meteo_era5_daily",
    }

    models = {}

    acquisition_ids = defaultdict(set)
    payload_hashes = defaultdict(set)
    seen = set()

    for model, configuration in MODEL_CONFIGURATIONS.items():

        models[model] = {
            "daily": {
                "time": list(dates),
                **{
                    variable: [None] * len(dates)
                    for variable in configuration["variables"]
                },
            },
            "provenance": {
                "nominal_resolution_degrees": (
                    configuration["resolution_degrees"]
                ),
                "payload_sha256": None,
            },
        }

    for item in selected:

        request = item.acquisition.request_parameters
        metadata = item.observation.processing_metadata or {}

        model = request.get("model")
        variable = item.reference.variable_code
        day = metadata.get("local_date")

        require(
            model in model_sources,
            "Unknown historical climate model.",
        )

        require(
            item.reference.source_code == model_sources[model],
            "Climate source model mismatch.",
        )

        for key in (
            "start_date",
            "end_date",
            "timezone",
            "boundary_id",
            "boundary_version",
            "geometry_sha256",
        ):

            require(
                request.get(key) == parameters.get(key),
                f"Inconsistent climate batch metadata: {key}",
            )

        require(
            str(request.get("boundary_id"))
            == str(identity.field_boundary_id)
            and request.get("boundary_version")
            == identity.boundary_version
            and request.get("geometry_sha256")
            == identity.geometry_sha256,
            "Climate batch boundary identity mismatch.",
        )

        require(
            metadata.get("model") == model
            and metadata.get("climate_batch_id")
            == selected_batch_id
            and metadata.get("timezone") == timezone_name,
            "Climate observation metadata mismatch.",
        )

        require(
            day in date_index,
            "Climate date outside the selected batch.",
        )

        require(
            variable in MODEL_CONFIGURATIONS[model]["variables"],
            "Unexpected climate variable.",
        )

        interval_start, interval_end = daily_interval(
            day,
            timezone_name,
        )

        require(
            item.reference.valid_from == interval_start
            and item.reference.valid_to == interval_end,
            "Climate daily interval mismatch.",
        )

        key = (model, variable, day)

        require(
            key not in seen,
            "Duplicate model-variable-date observation.",
        )

        seen.add(key)

        acquisition_ids[model].add(
            item.acquisition.id
        )

        payload_hashes[model].add(
            metadata.get("original_payload_sha256")
        )

        if usable(item):

            models[model]["daily"][variable][
                date_index[day]
            ] = item.observation.numeric_value

    complete_model_pair = all(
        len(acquisition_ids[model]) == 1
        and len(payload_hashes[model]) == 1
        and None not in payload_hashes[model]
        for model in model_sources
    )

    if not complete_model_pair:

        screened = [
            demote(
                item,
                "A coherent two-model climate batch is unavailable.",
            )
            for item in screened
        ]

        return make_section(
            "climate",
            "no_data",
            screened,
            {
                "selected_batch_id": selected_batch_id,
                "summary": None,
            },
            [
                "ERA5 and ERA5-Land must belong to one coherent batch."
            ],
        )

    for model in model_sources:

        models[model]["provenance"]["payload_sha256"] = (
            next(iter(payload_hashes[model]))
        )

    summary = aggregate_historical_climate({
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "timezone": timezone_name,
        "models": models,
    })

    expected_count = len(dates) * sum(
        len(configuration["variables"])
        for configuration in MODEL_CONFIGURATIONS.values()
    )

    valid_count = sum(
        usable(item)
        for item in selected
    )

    status = (
        "available"
        if valid_count == expected_count
        else "partial"
        if valid_count > 0
        else "no_data"
    )

    return make_section(
        "climate",
        status,
        screened,
        {
            "selected_batch_id": selected_batch_id,
            "expected_observation_count": expected_count,
            "valid_observation_count": valid_count,
            "summary": summary,
            "provenance": acquisition_provenance(selected),
        },
        [
            "Historical reanalysis estimates are not field measurements.",
            "ERA5 and ERA5-Land retain separate spatial resolutions.",
            "Incomplete calendar-period statistics are withheld.",
            "One year does not establish a long-term climate normal.",
        ],
    )


def summarize_vegetation(items):

    scenes = defaultdict(list)

    for item in items:

        metadata = item.observation.processing_metadata or {}

        scene_id = metadata.get("scene_id")

        if not scene_id:

            item = demote(
                item,
                "Satellite scene identity is unavailable.",
            )

            scene_id = str(item.reference.observation_id)

        scenes[
            (metadata.get("collection"), scene_id)
        ].append(item)

    screened = []
    history = []

    for group in scenes.values():

        selected_id = latest_acquisition(group)

        selected = [
            item
            for item in group
            if item.acquisition.id == selected_id
        ]

        require(
            len(selected) == 1,
            "Duplicate NDVI observations in one acquisition.",
        )

        item = selected[0]

        metadata = item.observation.processing_metadata or {}

        if metadata.get("publishable") is not True:

            item = demote(
                item,
                "Satellite analysis is not publishable.",
            )

        screened.append(item)

        for previous in group:

            if previous.reference.observation_id != (
                item.reference.observation_id
            ):

                screened.append(
                    demote(
                        previous,
                        "Superseded observation of the same scene.",
                    )
                )

        history.append({
            "observation_id": str(item.reference.observation_id),
            "scene_id": metadata.get("scene_id"),
            "collection": metadata.get("collection"),
            "acquisition_time": item.reference.valid_from.isoformat(),
            "mean_ndvi": (
                item.observation.numeric_value
                if usable(item)
                else None
            ),
            "disposition": item.reference.disposition,
            "valid_pixel_fraction": (
                item.observation.valid_pixel_fraction
            ),
            "processing_version": (
                item.observation.processing_version
            ),
        })

    history.sort(
        key=lambda row: row["acquisition_time"]
    )

    valid_count = sum(
        row["disposition"] == "usable"
        for row in history
    )

    status = (
        "available"
        if history and valid_count == len(history)
        else "partial"
        if valid_count > 0
        else "no_data"
    )

    return make_section(
        "vegetation",
        status,
        screened,
        {
            "scene_count": len(history),
            "usable_scene_count": valid_count,
            "history": history,
            "provenance": acquisition_provenance(screened),
        },
        [
            "NDVI is a satellite-derived vegetation indicator.",
            "Historical NDVI does not establish current crop condition.",
            "Missing scenes are retained without artificial interpolation.",
            "NDVI does not diagnose crop disease.",
        ],
    )


def agricultural_context(session, field_id, as_of):

    seasons = session.scalars(
        select(GrowingSeason)
        .where(
            GrowingSeason.field_id == field_id,
            GrowingSeason.created_at <= as_of,
            GrowingSeason.updated_at <= as_of,
        )
        .order_by(
            GrowingSeason.start_date,
            GrowingSeason.id,
        )
    ).all()

    references = [
        ProfileContextReference(
            reference_type="growing_season",
            reference_id=season.id,
        )
        for season in seasons
    ]

    records = []

    if seasons:

        rows = session.execute(
            select(CultivationRecord, Crop)
            .join(
                Crop,
                CultivationRecord.crop_id == Crop.id,
            )
            .where(
                CultivationRecord.season_id.in_(
                    [season.id for season in seasons]
                ),
                CultivationRecord.created_at <= as_of,
                CultivationRecord.updated_at <= as_of,
                Crop.created_at <= as_of,
                Crop.updated_at <= as_of,
            )
            .order_by(CultivationRecord.id)
        ).all()

        for record, crop in rows:

            references.append(
                ProfileContextReference(
                    reference_type="cultivation_record",
                    reference_id=record.id,
                )
            )

            records.append({
                "record_id": str(record.id),
                "season_id": str(record.season_id),
                "crop_code": crop.code,
                "crop_name": crop.common_name,
                "variety": record.variety,
                "reported_status": record.status,
                "irrigation_method": record.irrigation_method,
                "planted_on": record.planted_on,
                "expected_harvest_on": record.expected_harvest_on,
                "harvested_on": record.harvested_on,
                "growth_stage": record.growth_stage,
                "growth_stage_observed_on": (
                    record.growth_stage_observed_on
                ),
            })

    return ProfileSection(
        name="agricultural",
        status=(
            "available"
            if records
            else "partial"
            if seasons
            else "no_data"
        ),
        data=json_data({
            "evidence_type": "user_reported",
            "seasons": [
                {
                    "season_id": str(season.id),
                    "name": season.name,
                    "start_date": season.start_date,
                    "end_date": season.end_date,
                }
                for season in seasons
            ],
            "cultivation_records": records,
        }),
        context_references=references,
        limitations=[
            "Agricultural context is user-reported information.",
            "No crop, growth stage or irrigation practice is inferred.",
        ],
    )


def build_current_profile(
    session,
    *,
    owner_id,
    farm_id,
    field_id,
    boundary_version=None,
):

    require(
        session.in_transaction(),
        "Profile generation requires an explicit transaction.",
    )

    as_of = session.scalar(
        text("SELECT transaction_timestamp()")
    )

    field = FieldRepository(session).get_owned(
        owner_id=owner_id,
        farm_id=farm_id,
        field_id=field_id,
    )

    require(
        field is not None,
        "Accessible farm or field not found.",
    )

    repository = BoundaryRepository(session)

    boundary = (
        repository.get_latest(field_id)
        if boundary_version is None
        else repository.get_by_version(
            field_id,
            boundary_version,
        )
    )

    require(
        boundary is not None,
        "Requested field boundary not found.",
    )

    geometry_bytes = session.scalar(
        text("""
            SELECT ST_AsEWKB(geometry)
            FROM field_boundaries
            WHERE id = :boundary_id
              AND ST_SRID(geometry) = 4326
              AND ST_IsValid(geometry)
              AND NOT ST_IsEmpty(geometry)
        """),
        {"boundary_id": boundary.id},
    )

    require(
        geometry_bytes is not None,
        "Valid WGS84 field geometry not found.",
    )

    geometry_bytes = bytes(geometry_bytes)

    identity = ProfileIdentity(
        farm_id=farm_id,
        field_id=field_id,
        field_boundary_id=boundary.id,
        boundary_version=boundary.version,
        area_m2=float(boundary.area_m2),
        geometry_sha256=hashlib.sha256(
            geometry_bytes
        ).hexdigest(),
    )

    administrative = AdministrativeRegionService(
        session=session,
        allow_synthetic=False,
    ).resolve(boundary.id)

    location_references = [
        ProfileContextReference(
            reference_type="boundary_record",
            reference_id=boundary.id,
            checksum_sha256=identity.geometry_sha256,
        )
    ]

    for level in administrative.level_sources:

        require(
            not level.is_synthetic,
            "Synthetic administrative context is prohibited.",
        )

        source = session.get(
            DataSource,
            level.source_id,
        )

        require(
            source is not None,
            "Administrative source not found.",
        )

        location_references.append(
            ProfileContextReference(
                reference_type="administrative_dataset",
                reference_id=level.dataset_id,
                source_code=source.code,
                dataset_version=level.version,
                checksum_sha256=level.sha256,
                license_identifier=level.license,
                attribution=source.attribution,
            )
        )

    location = ProfileSection(
        name="location",
        status=(
            "available"
            if administrative.status == "resolved"
            and administrative.resolved_level == 2
            else "partial"
        ),
        data={
            "area_m2": identity.area_m2,
            "area_hectares": identity.area_m2 / 10000,
            "administrative_context": (
                administrative.model_dump(mode="json")
            ),
        },
        context_references=location_references,
        limitations=[
            "Administrative context uses approved boundary datasets.",
            "Regional boundaries are not legal land ownership records.",
        ],
    )

    country_code = (
        administrative.region.country_code
        if administrative.region is not None
        else None
    )

    if country_code == "IN":

        hydrology_data = analyze_registered_field(
            session,
            from_wkb(geometry_bytes),
            region="asia",
        )

        hydrology_references = [
            ProfileContextReference(
                reference_type="hydrological_dataset",
                reference_id=dataset["dataset_id"],
                source_code="hydrobasins_global",
                dataset_version=dataset["dataset_version"],
                checksum_sha256=dataset["archive_sha256"],
                attribution=dataset["attribution"],
                license_identifier=dataset["license_name"],
            )
            for dataset in hydrology_data.get(
                "dataset_provenance",
                [],
            )
        ]

        hydrology_status = {
            "complete": "available",
            "not_configured": "not_configured",
            "no_data": "no_data",
            "outside_coverage": "no_data",
        }.get(
            hydrology_data["status"],
            "partial",
        )

    else:

        hydrology_data = {}
        hydrology_references = []
        hydrology_status = "not_configured"

    hydrology = ProfileSection(
        name="hydrology",
        status=hydrology_status,
        data=json_data(hydrology_data),
        context_references=hydrology_references,
        limitations=[
            "Watershed context does not measure irrigation water availability.",
            "HydroBASINS does not establish groundwater or flood risk.",
            "Current profile integration is configured for India.",
        ],
    )

    evidence = FarmProfileEvidenceRepository(
        session
    ).collect(
        boundary_id=boundary.id,
        as_of=as_of,
    )

    sections = defaultdict(list)

    for item in evidence:

        sections[item.section].append(item)

    draft = UnifiedFarmProfileDraft(
        identity=identity,
        as_of=as_of,
        sections=[
            location,
            merge_agricultural_context(
                agricultural_context(
                    session,
                    field_id,
                    as_of,
                ),
                sections["agricultural"],
                identity,
            ),
            summarize_static(
                "soil",
                sections["soil"],
            ),
            summarize_static(
                "terrain",
                sections["terrain"],
            ),
            summarize_weather(
                sections["weather"],
                as_of,
            ),
            summarize_climate(
                sections["climate"],
                identity,
            ),
            summarize_vegetation(
                sections["vegetation"],
            ),
            hydrology,
        ],
    )

    require(
        {
            item.observation_id
            for item in draft.observation_evidence()
        } == {
            item.reference.observation_id
            for item in evidence
        },
        "Evidence was lost during profile fusion.",
    )

    return draft
