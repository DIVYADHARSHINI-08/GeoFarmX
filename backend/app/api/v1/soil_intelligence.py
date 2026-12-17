"""
GeoFarmX authenticated Soil Intelligence API.

All acquisitions and stored observations are scoped
to an authorized field boundary.
"""

from datetime import datetime
from pathlib import Path
from typing import Literal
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
)

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.authorization import require_farmer

from app.api.v1.auth import get_auth_db

from app.schemas.auth import UserRegistrationResponse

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

from app.services.soil.soilgrids_adapter import (
    SoilGridsAdapter,
    SoilGridsError,
)

from app.services.soil.soil_persistence import (
    SoilPersistenceService,
)


router = APIRouter(
    prefix="/intelligence/soil",
    tags=["Soil Intelligence"],
)


ASSET_ROOT = (
    Path(__file__).resolve().parents[4]
    / "data"
    / "acquisitions"
    / "soilgrids"
)


class SoilAcquisitionRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    depth: Literal[
        "0-5cm",
        "5-15cm",
        "15-30cm",
        "30-60cm",
        "60-100cm",
        "100-200cm",
    ] = "0-5cm"

    provider_coordinate_sharing_confirmed: Literal[True]


class SoilAcquisitionResponse(BaseModel):

    id: UUID

    field_boundary_id: UUID

    source_code_snapshot: str

    provider_snapshot: str

    status: str

    depth: str

    started_at: datetime | None

    finished_at: datetime | None

    payload_sha256: str | None

    error_code: str | None


class SoilObservationResponse(BaseModel):

    id: UUID

    variable_code_snapshot: str

    numeric_value: float | None

    unit: str | None

    native_unit: str | None

    value_status: str

    missing_reason: str | None

    evidence_type: str

    temporal_kind: str

    spatial_support: str

    spatial_resolution_m: float | None

    quality_status: str

    quality_flags: list[str]

    uncertainty_note: str | None

    depth: str | None

    depth_top_cm: int | None

    depth_bottom_cm: int | None

    primary_statistic: str | None

    median: float | None

    mean: float | None

    lower_quantile: float | None

    upper_quantile: float | None

    interval_valid: bool | None

    texture_total: float | None

    texture_composition_valid: bool | None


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
) -> SoilAcquisitionResponse:

    return SoilAcquisitionResponse(
        id=acquisition.id,
        field_boundary_id=acquisition.field_boundary_id,
        source_code_snapshot=acquisition.source_code_snapshot,
        provider_snapshot=acquisition.provider_snapshot,
        status=acquisition.status,
        depth=acquisition.request_parameters.get(
            "depth",
            "unknown",
        ),
        started_at=acquisition.started_at,
        finished_at=acquisition.finished_at,
        payload_sha256=acquisition.payload_sha256,
        error_code=acquisition.error_code,
    )


def serialize_observation(
    observation: EnvironmentalObservation,
) -> SoilObservationResponse:

    metadata = (
        observation.processing_metadata
        or {}
    )

    return SoilObservationResponse(
        id=observation.id,
        variable_code_snapshot=observation.variable_code_snapshot,
        numeric_value=observation.numeric_value,
        unit=observation.unit,
        native_unit=observation.native_unit,
        value_status=observation.value_status,
        missing_reason=observation.missing_reason,
        evidence_type=observation.evidence_type,
        temporal_kind=observation.temporal_kind,
        spatial_support=observation.spatial_support,
        spatial_resolution_m=observation.spatial_resolution_m,
        quality_status=observation.quality_status,
        quality_flags=observation.quality_flags,
        uncertainty_note=observation.uncertainty_note,
        depth=metadata.get("depth"),
        depth_top_cm=metadata.get("depth_top_cm"),
        depth_bottom_cm=metadata.get("depth_bottom_cm"),
        primary_statistic=metadata.get("primary_statistic"),
        median=metadata.get("median"),
        mean=metadata.get("mean"),
        lower_quantile=metadata.get("lower_quantile"),
        upper_quantile=metadata.get("upper_quantile"),
        interval_valid=metadata.get("interval_valid"),
        texture_total=metadata.get("texture_total"),
        texture_composition_valid=metadata.get(
            "texture_composition_valid"
        ),
    )


@router.post(
    "/acquisitions",
    response_model=SoilAcquisitionResponse,
    status_code=201,
)
def create_soil_acquisition(
    request: SoilAcquisitionRequest,
    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
):

    try:

        with httpx.Client(
            timeout=45.0,
            follow_redirects=False,
        ) as client:

            service = SoilPersistenceService(
                session=session,
                adapter=SoilGridsAdapter(client),
                asset_store=AcquisitionAssetStore(
                    ASSET_ROOT
                ),
            )

            acquisition = service.acquire(
                boundary_id=boundary_id,
                depth=request.depth,
                coordinate_sharing_confirmed=(
                    request.provider_coordinate_sharing_confirmed
                ),
            )

        response = serialize_acquisition(
            acquisition
        )

        session.commit()

        return response

    except SoilGridsError:

        session.rollback()

        raise HTTPException(
            status_code=409,
            detail="Soil acquisition is not permitted or configured.",
        ) from None

    except Exception:

        session.rollback()

        raise


@router.get(
    "/acquisitions",
    response_model=list[SoilAcquisitionResponse],
)
def list_soil_acquisitions(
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
            DataAcquisition.field_boundary_id == boundary_id,

            DataAcquisition.source_code_snapshot
            == "soilgrids_global",
        )
        .order_by(
            DataAcquisition.started_at.desc(),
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
    response_model=list[SoilObservationResponse],
)
def list_soil_observations(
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

            DataAcquisition.field_boundary_id == boundary_id,

            DataAcquisition.source_code_snapshot
            == "soilgrids_global",
        )
    )

    if acquisition is None:

        raise HTTPException(
            status_code=404,
            detail="Soil acquisition not found.",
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
        )
        .order_by(
            EnvironmentalObservation.variable_code_snapshot,
        )
    ).all()

    return [
        serialize_observation(item)
        for item in observations
    ]
