import os

from pathlib import Path
from uuid import UUID

import httpx

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)

from sqlalchemy import select

from sqlalchemy.orm import Session

from app.api.authorization import require_farmer

from app.api.v1.auth import get_auth_db

from app.schemas.auth import UserRegistrationResponse

from app.schemas.location import LocationResponse

from app.schemas.source_discovery import (
    SourceDiscoveryRequest,
    SourceDiscoveryResponse,
)

from app.schemas.source_ranking import (
    SourceRankingResponse,
)

from app.schemas.source_intelligence import (
    RankedDiscoveryRequest,
    CatalogueSourceResponse,
    WeatherAcquisitionRequest,
    AcquisitionResponse,
    EnvironmentalObservationResponse,
)

from app.models.data_acquisition import DataAcquisition

from app.models.environmental_observation import (
    EnvironmentalObservation,
)

from app.repositories.source_registry_repository import (
    SourceRegistryRepository,
)

from app.services.location_service import (
    LocationService,
    LocationNotFoundError,
)

from app.services.administrative_region_service import (
    LocationDatasetError,
)

from app.services.source_registry.discovery_service import (
    SourceDiscoveryService,
)

from app.services.source_registry.ranking_service import (
    SourceRankingService,
)

from app.services.acquisition.open_meteo import (
    OpenMeteoAdapter,
    WeatherAcquisitionError,
)

from app.services.acquisition.asset_store import (
    AcquisitionAssetStore,
)

from app.services.acquisition.weather_persistence import (
    WeatherPersistenceService,
)


router = APIRouter(
    prefix="/intelligence",
    tags=["Source Intelligence"],
)


def get_authorized_location(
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
) -> LocationResponse:

    try:

        return LocationService(session).get_location(
            owner_id=current_user.id,
            farm_id=farm_id,
            field_id=field_id,
            boundary_version=boundary_version,
        )

    except LocationNotFoundError:

        raise HTTPException(
            status_code=404,
            detail="Farm, field or location not found.",
        ) from None

    except LocationDatasetError:

        raise HTTPException(
            status_code=503,
            detail="Location intelligence unavailable.",
        ) from None


@router.get(
    "/catalogue",
    response_model=list[CatalogueSourceResponse],
)
def get_catalogue(
    location: LocationResponse = Depends(
        get_authorized_location
    ),
    session: Session = Depends(get_auth_db),
):

    repository = SourceRegistryRepository(session)

    results = []

    for source in repository.list_sources_with_variables():

        if (
            not source.is_enabled
            or source.access_status != "available"
            or source.license_status != "permitted"
            or not source.license_identifier
            or not source.license_identifier.strip()
            or source.license_checked_at is None
        ):

            continue

        results.append(
            CatalogueSourceResponse(
                source_id=source.id,
                source_code=source.code,
                provider=source.provider,
                dataset_name=source.dataset_name,
                category=source.category,
                coverage_scope=source.coverage_scope,
                variable_codes=sorted(
                    variable.code
                    for variable in source.variables
                    if variable.is_enabled
                ),
            )
        )

    return results


@router.post(
    "/discover",
    response_model=SourceDiscoveryResponse,
)
def discover_sources(
    request: SourceDiscoveryRequest,
    location: LocationResponse = Depends(
        get_authorized_location
    ),
    session: Session = Depends(get_auth_db),
):

    repository = SourceRegistryRepository(session)

    return SourceDiscoveryService(
        repository
    ).discover(
        location=location,
        request=request,
    )


@router.post(
    "/rank",
    response_model=SourceRankingResponse,
)
def rank_sources(
    request: RankedDiscoveryRequest,
    location: LocationResponse = Depends(
        get_authorized_location
    ),
    session: Session = Depends(get_auth_db),
):

    discovery = SourceDiscoveryService(
        SourceRegistryRepository(session)
    ).discover(
        location=location,
        request=request.discovery,
    )

    return SourceRankingService().rank(
        discovery=discovery,
        request=request.ranking,
    )


@router.post(
    "/weather/acquisitions",
    response_model=AcquisitionResponse,
    status_code=201,
)
def acquire_weather(
    request: WeatherAcquisitionRequest,
    location: LocationResponse = Depends(
        get_authorized_location
    ),
    session: Session = Depends(get_auth_db),
):

    confirmed = (
        os.getenv(
            "GEOFARMX_OPEN_METEO_NONCOMMERCIAL"
        ) == "1"
    )

    if not confirmed:

        raise HTTPException(
            status_code=503,
            detail="Weather acquisition is not enabled.",
        )

    asset_directory = (
        Path(__file__).resolve().parents[4]
        / "data"
        / "acquisitions"
    )

    try:

        with httpx.Client() as client:

            adapter = OpenMeteoAdapter(
                client,
                noncommercial_access_confirmed=confirmed,
            )

            with session.begin():

                acquisition = WeatherPersistenceService(
                    session=session,
                    adapter=adapter,
                    asset_store=AcquisitionAssetStore(
                        asset_directory
                    ),
                ).acquire(
                    boundary_id=location.boundary_id,
                    forecast_days=request.forecast_days,
                    variables=request.variables,
                )

                result = AcquisitionResponse.model_validate(
                    acquisition
                )

        return result

    except WeatherAcquisitionError:

        raise HTTPException(
            status_code=409,
            detail=(
                "Weather acquisition requirements "
                "are not satisfied."
            ),
        ) from None


@router.get(
    "/weather/acquisitions",
    response_model=list[AcquisitionResponse],
)
def get_weather_history(
    location: LocationResponse = Depends(
        get_authorized_location
    ),
    session: Session = Depends(get_auth_db),
    limit: int = Query(
        default=20,
        ge=1,
        le=100,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
):

    statement = (
        select(DataAcquisition)

        .where(
            DataAcquisition.field_boundary_id
            == location.boundary_id,

            DataAcquisition.source_code_snapshot
            == "open_meteo_forecast",
        )

        .order_by(
            DataAcquisition.created_at.desc(),
            DataAcquisition.id.desc(),
        )

        .offset(offset)

        .limit(limit)
    )

    return [
        AcquisitionResponse.model_validate(item)
        for item in session.scalars(statement).all()
    ]


@router.get(
    "/weather/acquisitions/{acquisition_id}/observations",
    response_model=list[EnvironmentalObservationResponse],
)
def get_weather_observations(
    acquisition_id: UUID,
    location: LocationResponse = Depends(
        get_authorized_location
    ),
    session: Session = Depends(get_auth_db),
    limit: int = Query(
        default=500,
        ge=1,
        le=1000,
    ),
    offset: int = Query(
        default=0,
        ge=0,
    ),
):

    acquisition = session.scalar(
        select(DataAcquisition).where(
            DataAcquisition.id == acquisition_id,

            DataAcquisition.field_boundary_id
            == location.boundary_id,

            DataAcquisition.source_code_snapshot
            == "open_meteo_forecast",
        )
    )

    if acquisition is None:

        raise HTTPException(
            status_code=404,
            detail="Weather acquisition not found.",
        )

    statement = (
        select(EnvironmentalObservation)

        .where(
            EnvironmentalObservation.acquisition_id
            == acquisition_id,

            EnvironmentalObservation.field_boundary_id
            == location.boundary_id,
        )

        .order_by(
            EnvironmentalObservation.valid_from.asc(),
            EnvironmentalObservation.variable_code_snapshot.asc(),
            EnvironmentalObservation.id.asc(),
        )

        .offset(offset)

        .limit(limit)
    )

    return [
        EnvironmentalObservationResponse.model_validate(item)
        for item in session.scalars(statement).all()
    ]
