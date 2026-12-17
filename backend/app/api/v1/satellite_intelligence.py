"""
GeoFarmX authenticated Satellite Intelligence REST API.

Satellite acquisitions and observations are restricted
to authorized field boundaries.
"""

from datetime import datetime
from pathlib import Path
from uuid import UUID

import httpx

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)

from pydantic import (
    BaseModel,
    ConfigDict,
    StrictBool,
    model_validator,
)

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.authorization import require_farmer

from app.api.v1.auth import get_auth_db

from app.schemas.auth import UserRegistrationResponse

from app.models.data_acquisition import (
    DataAcquisition,
)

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

from app.services.satellite.satellite_asset_store import (
    SatelliteAssetStore,
)

from app.services.satellite.sentinel2_adapter import (
    Sentinel2Adapter,
)

from app.services.satellite.satellite_persistence import (
    SatellitePersistenceService,
    SatellitePersistenceError,
    SOURCE_CODE,
    validate_requested_dates,
)


router = APIRouter(
    prefix="/intelligence/satellite",
    tags=["Satellite Intelligence"],
)


ASSET_ROOT = (
    Path(__file__).resolve().parents[4]
    / "data"
    / "acquisitions"
    / "satellite"
)


class SatelliteAcquisitionRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    start_date: str

    end_date: str

    provider_coordinate_sharing_confirmed: StrictBool

    @model_validator(mode="after")
    def validate_request(self):

        if self.provider_coordinate_sharing_confirmed is not True:

            raise ValueError(
                "Satellite location sharing consent is required."
            )

        try:

            validate_requested_dates(
                self.start_date,
                self.end_date,
            )

        except SatellitePersistenceError as exc:

            raise ValueError(
                str(exc)
            ) from exc

        return self


class SatelliteAcquisitionResponse(BaseModel):

    id: UUID

    field_boundary_id: UUID

    source_code_snapshot: str

    provider_snapshot: str

    dataset_version_snapshot: str | None

    license_identifier_snapshot: str | None

    attribution_snapshot: str | None

    status: str

    start_date: str | None

    end_date: str | None

    started_at: datetime | None

    finished_at: datetime | None

    payload_sha256: str | None

    error_code: str | None


class NDVISummary(BaseModel):

    minimum: float

    maximum: float

    mean: float

    median: float

    standard_deviation: float

    p10: float

    p90: float


class SatelliteObservationResponse(BaseModel):

    id: UUID

    variable_code_snapshot: str

    numeric_value: float | None

    unit: str | None

    value_status: str

    missing_reason: str | None

    evidence_type: str

    temporal_kind: str

    spatial_support: str

    spatial_resolution_m: float | None

    valid_from: datetime | None

    valid_to: datetime | None

    valid_pixel_fraction: float | None

    quality_status: str

    quality_flags: list[str]

    uncertainty_note: str | None

    processing_version: str

    scene_id: str | None

    collection: str | None

    acquisition_time: datetime | None

    scene_cloud_cover: float | None

    selected_pixel_count: int | None

    valid_pixel_count: int | None

    excluded_pixel_count: int | None

    minimum_valid_fraction: float | None

    minimum_valid_pixels: int | None

    classification_resolution_m: float | None

    scl_resampling: str | None

    pixel_selection: str | None

    search_truncated: bool | None

    adapter_version: str | None

    analysis_status: str | None

    publishable: bool

    summary: NDVISummary | None

    ndvi_map_available: bool

    attribution: str | None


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
    session: Session = Depends(
        get_auth_db
    ),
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


def serialize_acquisition(
    acquisition: DataAcquisition,
) -> SatelliteAcquisitionResponse:

    parameters = (
        acquisition.request_parameters
        or {}
    )

    return SatelliteAcquisitionResponse(
        id=acquisition.id,
        field_boundary_id=acquisition.field_boundary_id,
        source_code_snapshot=acquisition.source_code_snapshot,
        provider_snapshot=acquisition.provider_snapshot,
        dataset_version_snapshot=acquisition.dataset_version_snapshot,
        license_identifier_snapshot=acquisition.license_identifier_snapshot,
        attribution_snapshot=acquisition.attribution_snapshot,
        status=acquisition.status,
        start_date=parameters.get("start_date"),
        end_date=parameters.get("end_date"),
        started_at=acquisition.started_at,
        finished_at=acquisition.finished_at,
        payload_sha256=acquisition.payload_sha256,
        error_code=acquisition.error_code,
    )


def serialize_observation(
    observation: EnvironmentalObservation,
    acquisition: DataAcquisition,
) -> SatelliteObservationResponse:

    metadata = (
        observation.processing_metadata
        or {}
    )

    publishable = (
        acquisition.status == "succeeded"
        and observation.value_status == "present"
        and metadata.get("publishable") is True
        and observation.quality_status != "poor"
        and observation.numeric_value is not None
    )

    attribution = acquisition.attribution_snapshot

    if attribution and observation.valid_from:

        attribution = attribution.replace(
            "[Year]",
            str(observation.valid_from.year),
        )

    summary = (
        metadata.get("summary")
        if publishable
        else None
    )

    missing_reason = (
        observation.missing_reason
        if not publishable
        else None
    )

    if not publishable and not missing_reason:

        missing_reason = (
            "NDVI observation is not publishable."
        )

    return SatelliteObservationResponse(
        id=observation.id,
        variable_code_snapshot=observation.variable_code_snapshot,
        numeric_value=(
            observation.numeric_value
            if publishable
            else None
        ),
        unit=observation.unit,
        value_status=(
            observation.value_status
            if publishable
            else "missing"
        ),
        missing_reason=missing_reason,
        evidence_type=observation.evidence_type,
        temporal_kind=observation.temporal_kind,
        spatial_support=observation.spatial_support,
        spatial_resolution_m=observation.spatial_resolution_m,
        valid_from=observation.valid_from,
        valid_to=observation.valid_to,
        valid_pixel_fraction=observation.valid_pixel_fraction,
        quality_status=observation.quality_status,
        quality_flags=observation.quality_flags,
        uncertainty_note=observation.uncertainty_note,
        processing_version=observation.processing_version,
        scene_id=metadata.get("scene_id"),
        collection=metadata.get("collection"),
        acquisition_time=observation.valid_from,
        scene_cloud_cover=metadata.get("scene_cloud_cover"),
        selected_pixel_count=metadata.get(
            "selected_pixel_count"
        ),
        valid_pixel_count=metadata.get(
            "valid_pixel_count"
        ),
        excluded_pixel_count=metadata.get(
            "excluded_pixel_count"
        ),
        minimum_valid_fraction=metadata.get(
            "minimum_valid_fraction"
        ),
        minimum_valid_pixels=metadata.get(
            "minimum_valid_pixels"
        ),
        classification_resolution_m=metadata.get(
            "classification_resolution_m"
        ),
        scl_resampling=metadata.get("scl_resampling"),
        pixel_selection=metadata.get("pixel_selection"),
        search_truncated=metadata.get("search_truncated"),
        adapter_version=metadata.get("adapter_version"),
        analysis_status=metadata.get("analysis_status"),
        publishable=publishable,
        summary=summary,
        ndvi_map_available=(
            publishable
            and metadata.get("ndvi_asset") is not None
        ),
        attribution=attribution,
    )


@router.post(
    "/acquisitions",
    response_model=SatelliteAcquisitionResponse,
    status_code=201,
)
def create_satellite_acquisition(
    request: SatelliteAcquisitionRequest,
    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
):

    try:

        with httpx.Client(
            timeout=180.0,
            follow_redirects=False,
        ) as client:

            service = SatellitePersistenceService(
                session=session,
                adapter=Sentinel2Adapter(client),
                asset_store=AcquisitionAssetStore(
                    ASSET_ROOT
                ),
                satellite_store=SatelliteAssetStore(
                    ASSET_ROOT
                ),
            )

            acquisition = service.acquire(
                boundary_id=boundary_id,
                start_date=request.start_date,
                end_date=request.end_date,
                coordinate_sharing_confirmed=(
                    request.provider_coordinate_sharing_confirmed
                ),
            )

        response = serialize_acquisition(
            acquisition
        )

        session.commit()

        return response

    except SatellitePersistenceError:

        session.rollback()

        raise HTTPException(
            status_code=409,
            detail=(
                "Satellite acquisition is not "
                "permitted or configured."
            ),
        ) from None

    except Exception:

        session.rollback()

        raise


@router.get(
    "/acquisitions",
    response_model=list[SatelliteAcquisitionResponse],
)
def list_satellite_acquisitions(
    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
    limit: int = Query(
        default=50,
        ge=1,
        le=100,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
):

    acquisitions = session.scalars(
        select(DataAcquisition)
        .where(
            DataAcquisition.field_boundary_id
            == boundary_id,

            DataAcquisition.source_code_snapshot
            == SOURCE_CODE,
        )
        .order_by(
            DataAcquisition.started_at.desc().nulls_last(),
            DataAcquisition.id.desc(),
        )
        .offset(offset)
        .limit(limit)
    ).all()

    return [
        serialize_acquisition(item)
        for item in acquisitions
    ]


@router.get(
    "/acquisitions/{acquisition_id}/observations",
    response_model=list[SatelliteObservationResponse],
)
def list_satellite_observations(
    acquisition_id: UUID,
    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
):

    acquisition = session.scalar(
        select(DataAcquisition)
        .where(
            DataAcquisition.id == acquisition_id,

            DataAcquisition.field_boundary_id
            == boundary_id,

            DataAcquisition.source_code_snapshot
            == SOURCE_CODE,
        )
    )

    if acquisition is None:

        raise HTTPException(
            status_code=404,
            detail="Satellite acquisition not found.",
        )

    observations = session.scalars(
        select(EnvironmentalObservation)
        .where(
            EnvironmentalObservation.acquisition_id
            == acquisition.id,

            EnvironmentalObservation.field_boundary_id
            == boundary_id,

            EnvironmentalObservation.source_id
            == acquisition.source_id,

            EnvironmentalObservation.variable_code_snapshot
            == "ndvi",
        )
    ).all()

    return [
        serialize_observation(
            item,
            acquisition,
        )
        for item in observations
    ]

# Protected NDVI raster visualization endpoint

from app.services.satellite.ndvi_map import (
    build_ndvi_map,
    NDVIMapError,
)


@router.get(
    "/acquisitions/{acquisition_id}/ndvi-map",
)
def get_satellite_ndvi_map(
    acquisition_id: UUID,
    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
):

    acquisition = session.scalar(
        select(DataAcquisition)
        .where(
            DataAcquisition.id == acquisition_id,

            DataAcquisition.field_boundary_id
            == boundary_id,

            DataAcquisition.source_code_snapshot
            == SOURCE_CODE,
        )
    )

    if acquisition is None:

        raise HTTPException(
            status_code=404,
            detail="Satellite acquisition not found.",
        )

    observation = session.scalar(
        select(EnvironmentalObservation)
        .where(
            EnvironmentalObservation.acquisition_id
            == acquisition.id,

            EnvironmentalObservation.field_boundary_id
            == boundary_id,

            EnvironmentalObservation.source_id
            == acquisition.source_id,

            EnvironmentalObservation.variable_code_snapshot
            == "ndvi",
        )
    )

    if observation is None:

        raise HTTPException(
            status_code=404,
            detail="NDVI observation not found.",
        )

    if (
        acquisition.status != "succeeded"
        or observation.value_status != "present"
        or observation.quality_status == "poor"
        or (observation.processing_metadata or {}).get(
            "publishable"
        ) is not True
    ):

        raise HTTPException(
            status_code=409,
            detail="A publishable NDVI map is unavailable.",
        )

    try:

        return build_ndvi_map(
            ASSET_ROOT,
            acquisition,
            observation,
        )

    except NDVIMapError:

        raise HTTPException(
            status_code=503,
            detail=(
                "NDVI map is unavailable or "
                "failed asset integrity validation."
            ),
        ) from None

# Historical NDVI monitoring endpoint

from datetime import date, time, timezone

from sqlalchemy import and_

from app.services.satellite.satellite_timeseries import (
    NDVITimeSeriesResponse,
    build_ndvi_timeseries,
)


@router.get(
    "/ndvi-timeseries",
    response_model=NDVITimeSeriesResponse,
)
def get_satellite_ndvi_timeseries(
    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
    start_date: date | None = Query(
        default=None
    ),
    end_date: date | None = Query(
        default=None
    ),
    limit: int = Query(
        default=200,
        ge=1,
        le=1000,
    ),
):

    if (
        start_date is not None
        and end_date is not None
        and end_date < start_date
    ):

        raise HTTPException(
            status_code=422,
            detail="Historical date range is reversed.",
        )

    statement = (
        select(
            DataAcquisition,
            EnvironmentalObservation,
        )
        .join(
            EnvironmentalObservation,
            and_(
                EnvironmentalObservation.acquisition_id
                == DataAcquisition.id,

                EnvironmentalObservation.source_id
                == DataAcquisition.source_id,

                EnvironmentalObservation.field_boundary_id
                == DataAcquisition.field_boundary_id,
            )
        )
        .where(
            DataAcquisition.field_boundary_id
            == boundary_id,

            DataAcquisition.source_code_snapshot
            == SOURCE_CODE,

            DataAcquisition.status.in_(
                ["succeeded", "no_data"]
            ),

            EnvironmentalObservation.variable_code_snapshot
            == "ndvi",

            EnvironmentalObservation.temporal_kind
            == "observation",

            EnvironmentalObservation.valid_from.is_not(
                None
            ),
        )
    )

    if start_date is not None:

        start = datetime.combine(
            start_date,
            time.min,
            tzinfo=timezone.utc,
        )

        statement = statement.where(
            EnvironmentalObservation.valid_from >= start
        )

    if end_date is not None:

        end = datetime.combine(
            end_date,
            time.max,
            tzinfo=timezone.utc,
        )

        statement = statement.where(
            EnvironmentalObservation.valid_from <= end
        )

    statement = (
        statement.order_by(
            EnvironmentalObservation.valid_from.desc(),

            DataAcquisition.finished_at.desc().nulls_last(),

            DataAcquisition.id.desc(),
        )
        .limit(limit + 1)
    )

    rows = session.execute(
        statement
    ).all()

    history_truncated = len(rows) > limit

    return build_ndvi_timeseries(
        boundary_id,
        rows[:limit],
        history_truncated=history_truncated,
    )
