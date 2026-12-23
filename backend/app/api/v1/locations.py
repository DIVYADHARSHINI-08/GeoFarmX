"""
GeoFarmX location intelligence REST API.
"""

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)

from sqlalchemy.orm import Session

from app.api.authorization import require_farmer

from app.api.v1.auth import get_auth_db

from app.schemas.auth import (
    UserRegistrationResponse,
)

from app.schemas.location import LocationResponse

from app.services.location_service import (
    LocationService,
    LocationNotFoundError,
)

from app.services.administrative_region_service import (
    LocationDatasetError,
)


router = APIRouter(
    prefix="/farms/{farm_id}/fields/{field_id}/location",
    tags=["Location Intelligence"],
)


def get_location_service(
    session: Session = Depends(get_auth_db),
) -> LocationService:

    return LocationService(session)


@router.get(
    "",
    response_model=LocationResponse,
)
def get_field_location(
    farm_id: UUID,
    field_id: UUID,
    boundary_version: int | None = Query(
        default=None,
        ge=1,
    ),
    current_user: UserRegistrationResponse
    = Depends(require_farmer),
    service: LocationService
    = Depends(get_location_service),
) -> LocationResponse:
    """Retrieve geographical context for a field."""

    try:

        return service.get_location(
            owner_id=current_user.id,
            farm_id=farm_id,
            field_id=field_id,
            boundary_version=boundary_version,
        )

    except LocationNotFoundError:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Farm, field or location not found.",
        ) from None

    except LocationDatasetError:

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Administrative data is temporarily unavailable.",
        ) from None


from app.api.v1.source_intelligence import (
    router as source_intelligence_router,
)

router.include_router(
    source_intelligence_router
)

from app.api.v1.soil_intelligence import router as soil_intelligence_router

router.include_router(soil_intelligence_router)


from app.api.v1.terrain_intelligence import router as terrain_intelligence_router

router.include_router(terrain_intelligence_router)

# Satellite Intelligence API registration

from app.api.v1.satellite_intelligence import (
    router as satellite_intelligence_router,
)

router.include_router(
    satellite_intelligence_router
)

# Hydrological Intelligence API registration

from app.api.v1.hydrology_intelligence import (
    router as hydrology_intelligence_router,
)

router.include_router(
    hydrology_intelligence_router
)


# Historical Climate Intelligence API registration

from app.api.v1.climate_intelligence import (
    router as climate_intelligence_router,
)

router.include_router(
    climate_intelligence_router
)

# Unified Farm Profile API registration

from app.api.v1.profile_intelligence import (
    router as profile_intelligence_router,
)

router.include_router(
    profile_intelligence_router
)

# Unified Farm Profile generation API registration

from app.api.v1.profile_generation import (
    router as profile_generation_router,
)

router.include_router(
    profile_generation_router
)

# Agricultural Intelligence API registration

from app.api.v1.agriculture_intelligence import (
    router as agriculture_intelligence_router,
)

router.include_router(
    agriculture_intelligence_router
)

# GeoDecision readiness API registration

from app.api.v1.decision_readiness import (
    router as decision_readiness_router,
)

router.include_router(
    decision_readiness_router
)

# GeoDecision assessment generation API registration

from app.api.v1.decision_generation import (
    router as decision_generation_router,
)

router.include_router(
    decision_generation_router
)

# Crop analytical intelligence API registration

from app.api.v1.crop_analysis_intelligence import (
    router as crop_analysis_router,
)

router.include_router(crop_analysis_router)

# Crop analytical report generation API registration

from app.api.v1.crop_analysis_generation import (
    router as crop_analysis_generation_router,
)

router.include_router(crop_analysis_generation_router)

# Climate analytical intelligence API registration

from app.api.v1.climate_analysis_intelligence import (
    router as climate_analysis_router,
)

router.include_router(climate_analysis_router)

# Climate analytical report generation API registration

from app.api.v1.climate_analysis_generation import (
    router as climate_analysis_generation_router,
)

router.include_router(climate_analysis_generation_router)

# Water analytical intelligence API registration

from app.api.v1.water_analysis_intelligence import (
    router as water_analysis_router,
)

router.include_router(water_analysis_router)
