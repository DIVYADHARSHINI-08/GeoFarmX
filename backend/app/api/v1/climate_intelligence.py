"""Authenticated historical climate intelligence API."""

import math
import re

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
)

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictBool,
    model_validator,
)

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.authorization import require_farmer
from app.api.v1.auth import get_auth_db

from app.schemas.auth import UserRegistrationResponse

from app.models.field_boundary import FieldBoundary
from app.models.data_acquisition import DataAcquisition
from app.models.environmental_observation import (
    EnvironmentalObservation,
)

from app.services.location_service import (
    LocationService,
    LocationNotFoundError,
)

from app.services.administrative_region_service import (
    LocationDatasetError,
)

from app.services.acquisition.asset_store import (
    AcquisitionAssetStore,
)

from app.services.climate.historical_climate_adapter import (
    MODEL_CONFIGURATIONS,
    ClimateAdapterError,
    validate_request,
)

from app.services.climate.climate_persistence import (
    HistoricalClimatePersistenceService,
    ClimatePersistenceError,
    MODEL_SOURCES,
    CANONICAL_UNITS,
    daily_interval,
)

from app.services.climate.climate_processing import (
    aggregate_historical_climate,
)


router = APIRouter(
    prefix="/intelligence/climate",
    tags=["Historical Climate Intelligence"],
)


ASSET_ROOT = (
    Path(__file__).resolve().parents[4]
    / "data"
    / "acquisitions"
    / "climate"
)

SOURCE_CODES = tuple(MODEL_SOURCES.values())

SOURCE_MODELS = {
    code: model
    for model, code in MODEL_SOURCES.items()
}

LIMITATIONS = [
    "Historical climate reanalysis estimates.",
    "Not direct farm weather station measurements.",
    "Grid-cell estimates are not whole-field measurements.",
    "The source models have different native spatial resolutions.",
    "Incomplete calendar-period statistics are withheld.",
    "Meteorological seasons are not crop calendars.",
    "A single year does not establish a long-term climate normal.",
]


class ClimateAcquisitionRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    start_date: str

    end_date: str

    timezone: Literal[
        "Asia/Kolkata",
        "UTC",
    ] = "Asia/Kolkata"

    provider_coordinate_sharing_confirmed: StrictBool

    refresh: StrictBool = False

    @model_validator(mode="after")
    def validate_dates_and_consent(self):

        try:

            start = date.fromisoformat(self.start_date)

            end = date.fromisoformat(self.end_date)

            if (
                start.isoformat() != self.start_date
                or end.isoformat() != self.end_date
            ):

                raise ValueError(
                    "Use YYYY-MM-DD dates."
                )

            validate_request(
                0.0,
                0.0,
                start,
                end,
                self.timezone,
                self.provider_coordinate_sharing_confirmed,
            )

        except (ValueError, ClimateAdapterError) as exc:

            raise ValueError(str(exc)) from exc

        return self


class ClimateSourceResponse(BaseModel):

    acquisition_id: UUID

    source_code: str

    model: str

    provider: str

    dataset_version: str | None

    license_identifier: str | None

    attribution: str | None

    nominal_resolution_degrees: float

    evidence_type: str = "reanalysis"

    spatial_support: str = "grid_cell"

    status: str

    started_at: datetime | None

    finished_at: datetime | None

    asset_sha256: str | None

    error_code: str | None


class ClimateBatchResponse(BaseModel):

    batch_id: UUID

    field_boundary_id: UUID

    boundary_version: int

    start_date: str

    end_date: str

    timezone: str

    status: str

    sources: list[ClimateSourceResponse]

    limitations: list[str]


class ClimateDataError(RuntimeError):

    """Stored climate data failed integrity validation."""


def require(condition, message):

    if not condition:

        raise ClimateDataError(message)


def valid_checksum(value):

    return (
        isinstance(value, str)
        and re.fullmatch(r"[0-9a-f]{64}", value)
        is not None
    )


def get_authorized_boundary(
    farm_id: UUID,
    field_id: UUID,
    boundary_version: int | None = Query(
        default=None,
        ge=1,
    ),
    current_user: UserRegistrationResponse = Depends(
        require_farmer
    ),
    session: Session = Depends(get_auth_db),
) -> UUID:

    try:

        location = LocationService(
            session
        ).get_location(
            owner_id=current_user.id,
            farm_id=farm_id,
            field_id=field_id,
            boundary_version=boundary_version,
        )

        return location.boundary_id

    except LocationNotFoundError:

        raise HTTPException(
            status_code=404,
            detail="Farm, field or boundary not found.",
        ) from None

    except LocationDatasetError:

        raise HTTPException(
            status_code=503,
            detail="Location intelligence is unavailable.",
        ) from None


def batch_expression():

    return DataAcquisition.request_parameters[
        "climate_batch_id"
    ].as_string()


def acquisition_scope(boundary_id):

    return (
        DataAcquisition.field_boundary_id == boundary_id,
        DataAcquisition.source_code_snapshot.in_(
            SOURCE_CODES
        ),
    )


def group_acquisitions(acquisitions):

    groups = {}

    for acquisition in acquisitions:

        parameters = acquisition.request_parameters or {}

        batch_id = parameters.get(
            "climate_batch_id"
        )

        require(
            bool(batch_id),
            "Climate batch identifier is missing.",
        )

        groups.setdefault(
            str(UUID(str(batch_id))),
            [],
        ).append(acquisition)

    return groups


def serialize_batch(acquisitions):

    require(
        len(acquisitions) == 2,
        "Expected exactly two climate acquisitions.",
    )

    by_model = {}

    first = acquisitions[0]

    parameters = first.request_parameters

    batch_id = UUID(parameters["climate_batch_id"])

    start = date.fromisoformat(
        parameters["start_date"]
    )

    end = date.fromisoformat(
        parameters["end_date"]
    )

    days = (end - start).days + 1

    require(
        1 <= days <= 366,
        "Invalid stored climate date range.",
    )

    require(
        parameters["timezone"] in (
            "Asia/Kolkata",
            "UTC",
        ),
        "Unsupported stored climate timezone.",
    )

    require(
        valid_checksum(
            parameters.get("geometry_sha256")
        ),
        "Invalid boundary provenance checksum.",
    )

    for acquisition in acquisitions:

        model = SOURCE_MODELS.get(
            acquisition.source_code_snapshot
        )

        require(
            model in MODEL_CONFIGURATIONS
            and model not in by_model,
            "Unexpected or duplicate climate source.",
        )

        current = acquisition.request_parameters

        require(
            acquisition.field_boundary_id
            == first.field_boundary_id,
            "Climate boundary mismatch.",
        )

        require(
            current["model"] == model,
            "Climate model provenance mismatch.",
        )

        for key in (
            "climate_batch_id",
            "start_date",
            "end_date",
            "timezone",
            "boundary_version",
            "geometry_sha256",
        ):

            require(
                current.get(key)
                == parameters.get(key),
                "Climate batch metadata mismatch.",
            )

        if acquisition.status in (
            "succeeded",
            "no_data",
        ):

            require(
                valid_checksum(
                    acquisition.payload_sha256
                ),
                "Climate asset checksum unavailable.",
            )

        by_model[model] = acquisition

    statuses = {
        acquisition.status
        for acquisition in acquisitions
    }

    if "failed" in statuses:

        batch_status = "failed"

    elif statuses == {"no_data"}:

        batch_status = "no_data"

    elif statuses <= {
        "succeeded",
        "no_data",
    }:

        batch_status = "available"

    else:

        batch_status = "pending"

    sources = []

    for model in MODEL_SOURCES:

        acquisition = by_model[model]

        sources.append(
            ClimateSourceResponse(
                acquisition_id=acquisition.id,
                source_code=acquisition.source_code_snapshot,
                model=model,
                provider=acquisition.provider_snapshot,
                dataset_version=acquisition.dataset_version_snapshot,
                license_identifier=acquisition.license_identifier_snapshot,
                attribution=acquisition.attribution_snapshot,
                nominal_resolution_degrees=(
                    MODEL_CONFIGURATIONS[model][
                        "resolution_degrees"
                    ]
                ),
                status=acquisition.status,
                started_at=acquisition.started_at,
                finished_at=acquisition.finished_at,
                asset_sha256=acquisition.payload_sha256,
                error_code=acquisition.error_code,
            )
        )

    return ClimateBatchResponse(
        batch_id=batch_id,
        field_boundary_id=first.field_boundary_id,
        boundary_version=parameters["boundary_version"],
        start_date=start.isoformat(),
        end_date=end.isoformat(),
        timezone=parameters["timezone"],
        status=batch_status,
        sources=sources,
        limitations=LIMITATIONS,
    )


def load_batch(
    session,
    boundary_id,
    batch_id,
):

    acquisitions = session.scalars(
        select(DataAcquisition)
        .where(
            *acquisition_scope(boundary_id),
            batch_expression() == str(batch_id),
        )
    ).all()

    if not acquisitions:

        raise HTTPException(
            status_code=404,
            detail="Climate acquisition batch not found.",
        )

    return acquisitions


def find_reusable_batch(
    session,
    boundary_id,
    request,
):

    parameters = DataAcquisition.request_parameters

    acquisitions = session.scalars(
        select(DataAcquisition)
        .where(
            *acquisition_scope(boundary_id),

            parameters["start_date"].as_string()
            == request.start_date,

            parameters["end_date"].as_string()
            == request.end_date,

            parameters["timezone"].as_string()
            == request.timezone,

            DataAcquisition.status.in_(
                ("succeeded", "no_data")
            ),
        )
        .order_by(
            DataAcquisition.created_at.desc(),
            DataAcquisition.id.desc(),
        )
    ).all()

    for group in group_acquisitions(
        acquisitions
    ).values():

        if len(group) != 2:

            continue

        batch = serialize_batch(group)

        if batch.status in (
            "available",
            "no_data",
        ):

            return batch

    return None


def read_batch_data(
    session,
    acquisitions,
):

    batch = serialize_batch(acquisitions)

    if batch.status not in (
        "available",
        "no_data",
    ):

        raise HTTPException(
            status_code=409,
            detail="Climate observations are unavailable.",
        )

    start = date.fromisoformat(
        batch.start_date
    )

    end = date.fromisoformat(
        batch.end_date
    )

    dates = [
        (start + timedelta(days=index)).isoformat()
        for index in range(
            (end - start).days + 1
        )
    ]

    date_indices = {
        day: index
        for index, day in enumerate(dates)
    }

    acquisition_map = {
        item.id: item
        for item in acquisitions
    }

    models = {}

    variable_metadata = {}

    for model, configuration in (
        MODEL_CONFIGURATIONS.items()
    ):

        models[model] = {
            "daily": {
                "time": list(dates),
                **{
                    variable: [None] * len(dates)
                    for variable
                    in configuration["variables"]
                },
            },
            "provenance": {
                "nominal_resolution_degrees": (
                    configuration["resolution_degrees"]
                ),
                "payload_sha256": None,
            },
        }

        for variable, native_unit in (
            configuration["variables"].items()
        ):

            variable_metadata[variable] = {
                "model": model,
                "source_code": MODEL_SOURCES[model],
                "native_unit": native_unit,
                "unit": CANONICAL_UNITS[native_unit],
                "evidence_type": "reanalysis",
                "spatial_support": "grid_cell",
                "nominal_resolution_degrees": (
                    configuration["resolution_degrees"]
                ),
            }

    observations = session.scalars(
        select(EnvironmentalObservation)
        .where(
            EnvironmentalObservation.acquisition_id.in_(
                list(acquisition_map)
            ),
            EnvironmentalObservation.field_boundary_id
            == batch.field_boundary_id,
        )
    ).all()

    expected_count = (
        len(dates)
        * len(variable_metadata)
    )

    require(
        len(observations) == expected_count,
        "Stored daily observation count mismatch.",
    )

    seen = set()

    valid_count = 0

    for observation in observations:

        acquisition = acquisition_map.get(
            observation.acquisition_id
        )

        require(
            acquisition is not None,
            "Unexpected observation acquisition.",
        )

        require(
            observation.field_boundary_id
            == batch.field_boundary_id
            and observation.source_id
            == acquisition.source_id,
            "Observation source or boundary mismatch.",
        )

        model = SOURCE_MODELS[
            acquisition.source_code_snapshot
        ]

        variable = observation.variable_code_snapshot

        configuration = MODEL_CONFIGURATIONS[
            model
        ]

        require(
            variable in configuration["variables"],
            "Unexpected climate variable.",
        )

        metadata = observation.processing_metadata

        day = metadata.get("local_date")

        require(
            day in date_indices,
            "Unexpected historical observation date.",
        )

        require(
            metadata.get("model") == model
            and str(metadata.get("climate_batch_id"))
            == str(batch.batch_id)
            and metadata.get("timezone")
            == batch.timezone
            and metadata.get("boundary_version")
            == batch.boundary_version
            and metadata.get("geometry_sha256")
            == acquisition.request_parameters[
                "geometry_sha256"
            ]
            and metadata.get("asset_sha256")
            == acquisition.payload_sha256,
            "Observation provenance mismatch.",
        )

        require(
            metadata.get("nominal_resolution_degrees")
            == configuration["resolution_degrees"],
            "Unexpected climate spatial resolution.",
        )

        expected_start, expected_end = daily_interval(
            day,
            batch.timezone,
        )

        require(
            observation.valid_from == expected_start
            and observation.valid_to == expected_end,
            "Invalid historical observation interval.",
        )

        native_unit = configuration[
            "variables"
        ][variable]

        require(
            observation.native_unit == native_unit
            and observation.unit
            == CANONICAL_UNITS[native_unit],
            "Stored climate unit mismatch.",
        )

        require(
            observation.evidence_type == "reanalysis"
            and observation.spatial_support == "grid_cell"
            and observation.temporal_kind == "observation"
            and observation.data_kind == "numeric",
            "Invalid climate evidence metadata.",
        )

        key = (model, variable, day)

        require(
            key not in seen,
            "Duplicate historical observation.",
        )

        seen.add(key)

        value = observation.numeric_value

        if observation.value_status == "present":

            require(
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and math.isfinite(value),
                "Invalid historical numeric value.",
            )

            require(
                variable.startswith("temperature_")
                or value >= 0,
                "Negative historical quantity.",
            )

            valid_count += 1

        else:

            require(
                value is None
                and observation.value_status == "missing",
                "Invalid historical missing-value record.",
            )

        models[model]["daily"][
            variable
        ][date_indices[day]] = value

        checksum = metadata.get(
            "original_payload_sha256"
        )

        require(
            valid_checksum(checksum),
            "Original climate checksum unavailable.",
        )

        provenance = models[model]["provenance"]

        previous = provenance["payload_sha256"]

        require(
            previous is None
            or previous == checksum,
            "Inconsistent original climate checksum.",
        )

        provenance["payload_sha256"] = checksum

    require(
        len(seen) == expected_count,
        "Incomplete historical variable-date combinations.",
    )

    daily_records = []

    for index, day in enumerate(dates):

        record = {
            "date": day,
            "values": {},
        }

        for variable, metadata in (
            variable_metadata.items()
        ):

            record["values"][variable] = (
                models[metadata["model"]]["daily"][
                    variable
                ][index]
            )

        daily_records.append(record)

    if valid_count == expected_count:

        data_status = "complete"

    elif valid_count == 0:

        data_status = "no_data"

    else:

        data_status = "partial"

    public_data = {
        "batch": batch.model_dump(mode="json"),
        "status": data_status,
        "daily_record_count": len(dates),
        "observation_count": expected_count,
        "valid_observation_count": valid_count,
        "missing_observation_count": (
            expected_count - valid_count
        ),
        "variable_metadata": variable_metadata,
        "daily_records": daily_records,
    }

    aggregation_input = {
        "start_date": batch.start_date,
        "end_date": batch.end_date,
        "timezone": batch.timezone,
        "models": models,
    }

    return public_data, aggregation_input


@router.post(
    "/acquisitions",
    response_model=ClimateBatchResponse,
    status_code=201,
)
def create_climate_acquisition(
    request: ClimateAcquisitionRequest,
    response: Response,
    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
):

    try:

        # Serialize competing climate requests for this boundary.
        locked_boundary = session.scalar(
            select(FieldBoundary.id)
            .where(
                FieldBoundary.id == boundary_id
            )
            .with_for_update()
        )

        if locked_boundary is None:

            raise HTTPException(
                status_code=404,
                detail="Field boundary not found.",
            )

        if not request.refresh:

            existing = find_reusable_batch(
                session,
                boundary_id,
                request,
            )

            if existing is not None:

                session.rollback()

                response.status_code = 200

                return existing

        service = HistoricalClimatePersistenceService(
            session=session,
            asset_store=AcquisitionAssetStore(
                ASSET_ROOT
            ),
        )

        result = service.acquire(
            boundary_id=boundary_id,
            start_date=date.fromisoformat(
                request.start_date
            ),
            end_date=date.fromisoformat(
                request.end_date
            ),
            timezone_name=request.timezone,
            coordinate_sharing_confirmed=(
                request.provider_coordinate_sharing_confirmed
            ),
        )

        batch = serialize_batch(
            list(
                result["acquisitions"].values()
            )
        )

        session.commit()

        if batch.status == "failed":

            response.status_code = 502

        return batch

    except HTTPException:

        session.rollback()

        raise

    except (
        ClimatePersistenceError,
        ClimateAdapterError,
    ):

        session.rollback()

        raise HTTPException(
            status_code=409,
            detail=(
                "Climate acquisition is not permitted "
                "or correctly configured."
            ),
        ) from None

    except (
        ClimateDataError,
        KeyError,
        TypeError,
        ValueError,
    ):

        session.rollback()

        raise HTTPException(
            status_code=503,
            detail="Climate acquisition integrity verification failed.",
        ) from None

    except Exception:

        session.rollback()

        raise


@router.get(
    "/acquisitions",
    response_model=list[ClimateBatchResponse],
)
def list_climate_acquisitions(
    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
    limit: int = Query(
        default=20,
        ge=1,
        le=50,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
):

    try:

        batch_key = batch_expression()

        batch_ids = session.scalars(
            select(batch_key)
            .where(
                *acquisition_scope(boundary_id),
                batch_key.is_not(None),
            )
            .group_by(batch_key)
            .order_by(
                func.max(
                    DataAcquisition.created_at
                ).desc(),
                batch_key.desc(),
            )
            .offset(offset)
            .limit(limit)
        ).all()

        if not batch_ids:

            return []

        acquisitions = session.scalars(
            select(DataAcquisition)
            .where(
                *acquisition_scope(boundary_id),

                batch_expression().in_(
                    batch_ids
                ),
            )
        ).all()

        groups = group_acquisitions(
            acquisitions
        )

        return [
            serialize_batch(
                groups[batch_id]
            )
            for batch_id in batch_ids
        ]

    except (
        ClimateDataError,
        KeyError,
        TypeError,
        ValueError,
    ):

        raise HTTPException(
            status_code=503,
            detail="Stored climate history is inconsistent.",
        ) from None


@router.get(
    "/acquisitions/{batch_id}/observations"
)
def get_climate_observations(
    batch_id: UUID,
    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
):

    try:

        acquisitions = load_batch(
            session,
            boundary_id,
            batch_id,
        )

        public_data, _ = read_batch_data(
            session,
            acquisitions,
        )

        return public_data

    except (
        ClimateDataError,
        KeyError,
        TypeError,
        ValueError,
    ):

        raise HTTPException(
            status_code=503,
            detail="Stored climate observations failed integrity verification.",
        ) from None


@router.get(
    "/acquisitions/{batch_id}/summary"
)
def get_climate_summary(
    batch_id: UUID,
    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
):

    try:

        acquisitions = load_batch(
            session,
            boundary_id,
            batch_id,
        )

        public_data, aggregation_input = (
            read_batch_data(
                session,
                acquisitions,
            )
        )

        summary = aggregate_historical_climate(
            aggregation_input
        )

        return {
            "batch": public_data["batch"],
            "status": public_data["status"],
            "observation_count": (
                public_data["observation_count"]
            ),
            "valid_observation_count": (
                public_data["valid_observation_count"]
            ),
            "missing_observation_count": (
                public_data["missing_observation_count"]
            ),
            **summary,
            "limitations": LIMITATIONS,
        }

    except (
        ClimateDataError,
        KeyError,
        TypeError,
        ValueError,
    ):

        raise HTTPException(
            status_code=503,
            detail="Climate summary could not be safely calculated.",
        ) from None
