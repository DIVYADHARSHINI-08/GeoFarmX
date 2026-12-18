"""Governed persistence of historical climate acquisitions."""

import hashlib
import logging

from datetime import (
    date,
    datetime,
    time,
    timedelta,
    timezone,
)

from uuid import uuid4

from pydantic import BaseModel

from sqlalchemy import func, select, text

from app.models.data_acquisition import DataAcquisition

from app.models.environmental_observation import (
    EnvironmentalObservation,
)

from app.repositories.source_registry_repository import (
    SourceRegistryRepository,
)

from app.services.acquisition.asset_store import (
    AcquisitionAssetStore,
)

from app.services.climate.historical_climate_adapter import (
    ADAPTER_VERSION,
    MODEL_CONFIGURATIONS,
    TIMEZONE_OFFSETS,
    acquire_historical_climate,
    validate_climate_response,
    validate_request,
)

from app.services.source_registry.climate_catalogue import (
    ERA5_SOURCE_CODE,
    ERA5_LAND_SOURCE_CODE,
    HISTORICAL_ENDPOINT,
)


logger = logging.getLogger(__name__)

PROCESSING_VERSION = "climate_persistence_v1"

MODEL_SOURCES = {

    "era5_land": ERA5_LAND_SOURCE_CODE,

    "era5": ERA5_SOURCE_CODE,

}

CANONICAL_UNITS = {

    "\u00b0C": "degC",

    "MJ/m\u00b2": "MJ/m2",

    "mm": "mm",

    "km/h": "km/h",

}

AGGREGATION_METHODS = {

    "temperature_2m_min": "daily_minimum",

    "temperature_2m_mean": "daily_mean",

    "temperature_2m_max": "daily_maximum",

    "rain_sum": "daily_sum",

    "precipitation_sum": "daily_sum",

    "shortwave_radiation_sum": "daily_sum",

    "wind_speed_10m_max": "daily_maximum",

}


class ClimatePersistenceError(RuntimeError):

    """Climate persistence validation failure."""


class ClimateAssetDocument(BaseModel):

    schema_version: str = "climate-acquisition-v1"

    data: dict


def require(condition, message):

    if not condition:

        raise ClimatePersistenceError(message)


def daily_interval(day, timezone_name):

    require(

        timezone_name in TIMEZONE_OFFSETS,

        "Unsupported historical timezone.",

    )

    if isinstance(day, str):

        day = date.fromisoformat(day)

    local_timezone = timezone(

        timedelta(

            seconds=TIMEZONE_OFFSETS[timezone_name]

        )

    )

    start = datetime.combine(

        day,

        time.min,

        tzinfo=local_timezone,

    )

    end = start + timedelta(days=1)

    return (

        start.astimezone(timezone.utc),

        end.astimezone(timezone.utc),

    )


class HistoricalClimatePersistenceService:

    # Caller must authorize access to the selected field.
    # Caller owns transaction commit and rollback.
    # Asset storage is internal and must not be publicly exposed.

    def __init__(

        self,

        session,

        asset_store: AcquisitionAssetStore,

        adapter=None,

    ):

        self.session = session

        self.asset_store = asset_store

        self.adapter = (

            adapter

            if adapter is not None

            else acquire_historical_climate

        )

        self.repository = SourceRegistryRepository(

            session

        )

    def _now(self):

        return self.session.scalar(

            select(func.clock_timestamp())

        )

    def _resolve_boundary(self, boundary_id):

        row = self.session.execute(

            text("""

                SELECT

                    ST_Y(
                        ST_PointOnSurface(geometry)
                    ) AS latitude,

                    ST_X(
                        ST_PointOnSurface(geometry)
                    ) AS longitude,

                    ST_AsEWKB(geometry) AS geometry_bytes,

                    version

                FROM field_boundaries

                WHERE id = :boundary_id

                  AND ST_SRID(geometry) = 4326

                  AND ST_IsValid(geometry)

                  AND NOT ST_IsEmpty(geometry)

                FOR SHARE

            """),

            {

                "boundary_id": boundary_id,

            },

        ).mappings().one_or_none()

        require(

            row is not None,

            "Valid field boundary not found.",

        )

        return {

            "latitude": float(row["latitude"]),

            "longitude": float(row["longitude"]),

            "version": row["version"],

            "geometry_sha256": hashlib.sha256(

                bytes(row["geometry_bytes"])

            ).hexdigest(),

        }

    def _eligible_sources(self):

        sources = {}

        variables = {}

        for model, code in sorted(

            MODEL_SOURCES.items(),

            key=lambda item: item[1],

        ):

            source = self.repository.get_by_code(

                code,

                for_update=True,

            )

            configuration = MODEL_CONFIGURATIONS[model]

            resolution = configuration[

                "resolution_degrees"

            ]

            require(

                source is not None

                and source.is_enabled

                and source.access_status == "available"

                and source.license_status == "permitted"

                and source.license_identifier == "CC BY 4.0"

                and source.license_checked_at is not None

                and bool(source.attribution)

                and source.category == "climate"

                and source.coverage_scope == "global"

                and source.access_method == "api"

                and source.endpoint_url == HISTORICAL_ENDPOINT

                and source.temporal_resolution == "daily"

                and source.native_spatial_resolution

                == f"{resolution:g} degree",

                f"Climate source is not eligible: {code}",

            )

            registered = {

                variable.code: variable

                for variable in self.repository.list_variables(

                    source.id

                )

            }

            model_variables = {}

            for name, native_unit in configuration[

                "variables"

            ].items():

                variable = registered.get(name)

                require(

                    variable is not None

                    and variable.is_enabled

                    and variable.data_kind == "numeric"

                    and variable.evidence_type == "reanalysis"

                    and variable.native_unit == native_unit

                    and variable.canonical_unit

                    == CANONICAL_UNITS[native_unit],

                    f"Climate variable is not eligible: {name}",

                )

                model_variables[name] = variable

            sources[model] = source

            variables[model] = model_variables

        return sources, variables

    def _validate_result(

        self,

        result,

        expected_dates,

        boundary,

        timezone_name,

    ):

        require(

            isinstance(result, dict),

            "Invalid climate adapter result.",

        )

        require(

            result.get("adapter_version") == ADAPTER_VERSION

            and result.get("start_date") == expected_dates[0]

            and result.get("end_date") == expected_dates[-1]

            and result.get("timezone") == timezone_name

            and result.get("expected_days") == len(expected_dates)

            and result.get("requested_latitude") == boundary["latitude"]

            and result.get("requested_longitude") == boundary["longitude"],

            "Climate acquisition request provenance mismatch.",

        )

        models = result.get("models")

        require(

            isinstance(models, dict)

            and set(models) == set(MODEL_SOURCES),

            "Expected both climate models.",

        )

        validated = {}

        for model in MODEL_SOURCES:

            original = models[model]

            require(

                isinstance(original.get("raw_json"), str),

                "Original climate payload unavailable.",

            )

            raw = original["raw_json"].encode("utf-8")

            checksum = hashlib.sha256(raw).hexdigest()

            require(

                checksum == original["provenance"]["payload_sha256"],

                "Climate payload checksum mismatch.",

            )

            verified = validate_climate_response(

                raw,

                model,

                expected_dates,

                timezone_name,

            )

            require(

                original["daily"] == verified["daily"]

                and original["status"] == verified["status"]

                and original["units"] == verified["units"],

                "Climate normalized values differ from original payload.",

            )

            verified["provenance"]["adapter_retrieved_at"] = (

                original["provenance"].get("retrieved_at")

            )

            validated[model] = verified

        return validated

    def _fail_group(

        self,

        acquisitions,

        error_code,

        message,

    ):

        finished = self._now()

        for acquisition in acquisitions.values():

            acquisition.status = "failed"

            acquisition.error_code = error_code

            acquisition.error_message = message

            acquisition.finished_at = finished

        self.session.flush()

    def acquire(

        self,

        *,

        boundary_id,

        start_date,

        end_date,

        timezone_name="Asia/Kolkata",

        coordinate_sharing_confirmed=False,

    ):

        require(

            self.session.in_transaction(),

            "Explicit database transaction required.",

        )

        require(

            coordinate_sharing_confirmed is True,

            "Coordinate sharing confirmation required.",

        )

        if isinstance(start_date, str):

            start_date = date.fromisoformat(start_date)

        if isinstance(end_date, str):

            end_date = date.fromisoformat(end_date)

        boundary = self._resolve_boundary(

            boundary_id

        )

        expected_dates = validate_request(

            boundary["latitude"],

            boundary["longitude"],

            start_date,

            end_date,

            timezone_name,

            coordinate_sharing_confirmed,

        )

        sources, variables = self._eligible_sources()

        batch_id = str(uuid4())

        requested_start, _ = daily_interval(

            start_date,

            timezone_name,

        )

        _, requested_end = daily_interval(

            end_date,

            timezone_name,

        )

        acquisitions = {}

        for model in MODEL_SOURCES:

            source = sources[model]

            acquisition = DataAcquisition(

                source_id=source.id,

                field_boundary_id=boundary_id,

                status="queued",

                requested_start_at=requested_start,

                requested_end_at=requested_end,

                source_code_snapshot=source.code,

                provider_snapshot=source.provider,

                dataset_version_snapshot=source.dataset_version,

                license_identifier_snapshot=source.license_identifier,

                attribution_snapshot=source.attribution,

                request_parameters={

                    "climate_batch_id": batch_id,

                    "model": model,

                    "start_date": start_date.isoformat(),

                    "end_date": end_date.isoformat(),

                    "timezone": timezone_name,

                    "boundary_id": str(boundary_id),

                    "boundary_version": boundary["version"],

                    "geometry_sha256": boundary["geometry_sha256"],

                    "coordinate_sharing_confirmed": True,

                    "latitude": boundary["latitude"],

                    "longitude": boundary["longitude"],

                    "date_interval_semantics": "start_inclusive_end_exclusive",

                    "variables": list(variables[model]),

                    "adapter_version": ADAPTER_VERSION,

                },

            )

            self.session.add(acquisition)

            acquisitions[model] = acquisition

        self.session.flush()

        started = self._now()

        for acquisition in acquisitions.values():

            acquisition.status = "running"

            acquisition.started_at = started

        self.session.flush()

        try:

            result = self.adapter(

                latitude=boundary["latitude"],

                longitude=boundary["longitude"],

                start_date=start_date,

                end_date=end_date,

                timezone_name=timezone_name,

                coordinate_sharing_confirmed=True,

            )

            validated = self._validate_result(

                result,

                expected_dates,

                boundary,

                timezone_name,

            )

            assets = {}

            for model, item in validated.items():

                document = ClimateAssetDocument(

                    data={

                        "climate_batch_id": batch_id,

                        "source_code": sources[model].code,

                        "source_license": (

                            sources[model].license_identifier

                        ),

                        "source_attribution": sources[model].attribution,

                        "model": model,

                        "boundary_id": str(boundary_id),

                        "boundary_version": boundary["version"],

                        "geometry_sha256": boundary["geometry_sha256"],

                        "start_date": expected_dates[0],

                        "end_date": expected_dates[-1],

                        "provenance": item["provenance"],

                        "original_payload_json": item["raw_json"],

                    }

                )

                assets[model] = self.asset_store.save(

                    document

                )

        except Exception as exc:

            logger.error(

                "Historical climate acquisition failed: %s",

                type(exc).__name__,

            )

            self._fail_group(

                acquisitions,

                "historical_climate_acquisition_failure",

                "Historical climate retrieval, validation or storage failed.",

            )

            return {

                "batch_id": batch_id,

                "status": "failed",

                "acquisitions": acquisitions,

                "observation_count": 0,

            }

        observations = []

        valid_count = 0

        for model, item in validated.items():

            source = sources[model]

            acquisition = acquisitions[model]

            asset = assets[model]

            acquisition.asset_reference = asset.reference

            acquisition.payload_sha256 = asset.sha256

            for variable_code, variable in variables[model].items():

                values = item["daily"][variable_code]

                for index, day in enumerate(expected_dates):

                    value = values[index]

                    present = value is not None

                    if present:

                        valid_count += 1

                    valid_from, valid_to = daily_interval(

                        day,

                        timezone_name,

                    )

                    observation = EnvironmentalObservation(

                        field_boundary_id=boundary_id,

                        source_id=source.id,

                        source_variable_id=variable.id,

                        acquisition_id=acquisition.id,

                        variable_code_snapshot=variable_code,

                        data_kind="numeric",

                        numeric_value=value,

                        text_value=None,

                        native_unit=variable.native_unit,

                        unit=variable.canonical_unit,

                        value_status=(

                            "present" if present else "missing"

                        ),

                        missing_reason=(

                            None if present else

                            "Historical climate provider returned no value."

                        ),

                        evidence_type="reanalysis",

                        temporal_kind="observation",

                        valid_from=valid_from,

                        valid_to=valid_to,

                        issued_at=None,

                        native_spatial_resolution=(

                            source.native_spatial_resolution

                        ),

                        spatial_resolution_m=None,

                        source_crs="EPSG:4326",

                        spatial_support="grid_cell",

                        aggregation_method=(

                            AGGREGATION_METHODS[variable_code]

                        ),

                        quality_status=(

                            "warning" if present else "poor"

                        ),

                        quality_flags=[

                            "historical_reanalysis",

                            "not_direct_field_measurement",

                            "grid_cell_estimate",

                        ],

                        uncertainty_note=(

                            "Daily historical grid-cell estimate. "

                            "Not a directly measured farm observation."

                        ),

                        processing_version=PROCESSING_VERSION,

                        processing_metadata={

                            "climate_batch_id": batch_id,

                            "model": model,

                            "local_date": day,

                            "timezone": timezone_name,

                            "interval_semantics": (

                                "start_inclusive_end_exclusive"

                            ),

                            "boundary_version": boundary["version"],

                            "geometry_sha256": boundary["geometry_sha256"],

                            "returned_latitude": item["provenance"][

                                "returned_latitude"

                            ],

                            "returned_longitude": item["provenance"][

                                "returned_longitude"

                            ],

                            "nominal_resolution_degrees": (

                                item["provenance"][

                                    "nominal_resolution_degrees"

                                ]

                            ),

                            "original_payload_sha256": (

                                item["provenance"]["payload_sha256"]

                            ),

                            "asset_sha256": asset.sha256,

                            "adapter_version": ADAPTER_VERSION,

                        },

                    )

                    observations.append(observation)

            acquisition.status = (

                "no_data"

                if item["status"] == "no_data"

                else "succeeded"

            )

        finished = self._now()

        for acquisition in acquisitions.values():

            acquisition.finished_at = finished

        self.session.add_all(observations)

        self.session.flush()

        if valid_count == 0:

            status = "no_data"

        elif valid_count < len(observations):

            status = "partial"

        else:

            status = "complete"

        return {

            "batch_id": batch_id,

            "status": status,

            "acquisitions": acquisitions,

            "observation_count": len(observations),

            "valid_observation_count": valid_count,

            "missing_observation_count": (

                len(observations) - valid_count

            ),

        }
