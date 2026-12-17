"""
Authenticated GeoFarmX Terrain Intelligence API.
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

from pydantic import BaseModel, ConfigDict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_auth_db

from app.api.v1.soil_intelligence import (
    get_authorized_boundary,
)

from app.models.data_acquisition import (
    DataAcquisition,
)

from app.models.environmental_observation import (
    EnvironmentalObservation,
)

from app.services.acquisition.asset_store import (
    AcquisitionAssetStore,
)

from app.services.terrain.copernicus_dem_adapter import (
    SOURCE_CODE,
    TerrainAcquisitionError,
)

from app.services.terrain.terrain_asset_store import (
    TerrainTileStore,
    CachedCopernicusDEMAdapter,
)

from app.services.terrain.terrain_persistence import (
    TerrainPersistenceService,
)


router = APIRouter(
    prefix="/intelligence/terrain",
    tags=["Terrain Intelligence"],
)


ASSET_ROOT = (
    Path(__file__).resolve().parents[4]
    / "data"
    / "acquisitions"
    / "terrain"
)


class TerrainAcquisitionRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    provider_coordinate_sharing_confirmed: Literal[True]


class TerrainAcquisitionResponse(BaseModel):

    id: UUID

    field_boundary_id: UUID

    source_code_snapshot: str

    provider_snapshot: str

    dataset_version_snapshot: str | None

    license_identifier_snapshot: str | None

    attribution_snapshot: str | None

    status: str

    started_at: datetime | None

    finished_at: datetime | None

    payload_sha256: str | None

    error_code: str | None


class TerrainObservationResponse(BaseModel):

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

    valid_pixel_fraction: float | None

    quality_status: str

    quality_flags: list[str]

    uncertainty_note: str | None

    processing_version: str

    summary: dict[str, float | int | None]

    selected_pixel_count: int | None

    vertical_reference: str | None

    pixel_selection: str | None


def serialize_acquisition(acquisition):

    return TerrainAcquisitionResponse(
        id=acquisition.id,
        field_boundary_id=acquisition.field_boundary_id,
        source_code_snapshot=acquisition.source_code_snapshot,
        provider_snapshot=acquisition.provider_snapshot,
        dataset_version_snapshot=acquisition.dataset_version_snapshot,
        license_identifier_snapshot=acquisition.license_identifier_snapshot,
        attribution_snapshot=acquisition.attribution_snapshot,
        status=acquisition.status,
        started_at=acquisition.started_at,
        finished_at=acquisition.finished_at,
        payload_sha256=acquisition.payload_sha256,
        error_code=acquisition.error_code,
    )


def serialize_observation(observation):

    metadata = observation.processing_metadata or {}

    return TerrainObservationResponse(
        id=observation.id,
        variable_code_snapshot=observation.variable_code_snapshot,
        numeric_value=observation.numeric_value,
        unit=observation.unit,
        value_status=observation.value_status,
        missing_reason=observation.missing_reason,
        evidence_type=observation.evidence_type,
        temporal_kind=observation.temporal_kind,
        spatial_support=observation.spatial_support,
        spatial_resolution_m=observation.spatial_resolution_m,
        valid_pixel_fraction=observation.valid_pixel_fraction,
        quality_status=observation.quality_status,
        quality_flags=observation.quality_flags,
        uncertainty_note=observation.uncertainty_note,
        processing_version=observation.processing_version,
        summary=metadata.get("summary", {}),
        selected_pixel_count=metadata.get("selected_pixel_count"),
        vertical_reference=metadata.get("vertical_reference"),
        pixel_selection=metadata.get("pixel_selection"),
    )


@router.post(
    "/acquisitions",
    response_model=TerrainAcquisitionResponse,
    status_code=201,
)
def create_terrain_acquisition(
    request: TerrainAcquisitionRequest,
    boundary_id: UUID = Depends(
        get_authorized_boundary
    ),
    session: Session = Depends(
        get_auth_db
    ),
):

    try:

        tile_store = TerrainTileStore(
            ASSET_ROOT
        )

        with httpx.Client(
            timeout=120.0,
            follow_redirects=False,
        ) as client:

            adapter = CachedCopernicusDEMAdapter(
                client,
                tile_store,
            )

            service = TerrainPersistenceService(
                session=session,
                adapter=adapter,
                asset_store=AcquisitionAssetStore(
                    ASSET_ROOT
                ),
                tile_store=tile_store,
            )

            acquisition = service.acquire(
                boundary_id=boundary_id,
                coordinate_sharing_confirmed=(
                    request.provider_coordinate_sharing_confirmed
                ),
            )

        response = serialize_acquisition(
            acquisition
        )

        session.commit()

        return response

    except TerrainAcquisitionError:

        session.rollback()

        raise HTTPException(
            status_code=409,
            detail=(
                "Terrain acquisition is unavailable "
                "or not permitted."
            ),
        ) from None

    except Exception:

        session.rollback()

        raise


@router.get(
    "/acquisitions",
    response_model=list[TerrainAcquisitionResponse],
)
def list_terrain_acquisitions(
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
            DataAcquisition.source_code_snapshot == SOURCE_CODE,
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
    response_model=list[TerrainObservationResponse],
)
def list_terrain_observations(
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
            DataAcquisition.source_code_snapshot == SOURCE_CODE,
        )
    )

    if acquisition is None:

        raise HTTPException(
            status_code=404,
            detail="Terrain acquisition not found.",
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
            EnvironmentalObservation.variable_code_snapshot
        )
    ).all()

    return [
        serialize_observation(item)
        for item in observations
    ]
